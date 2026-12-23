"""Sliding-window rate limiting and brute-force protection for auth endpoints."""

from collections import defaultdict, deque
import math
from threading import Lock
import time

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record an attempt if allowed; return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_attempts:
                retry_after = max(1, math.ceil(bucket[0] + window_seconds - now))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def is_blocked(
        self,
        key: str,
        *,
        max_attempts: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Check whether key has exceeded max_attempts without recording a new hit."""
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_attempts:
                retry_after = max(1, math.ceil(bucket[0] + window_seconds - now))
                return True, retry_after
            return False, 0

    def record_failure(self, key: str, *, window_seconds: int) -> None:
        """Record a failed authentication attempt."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            bucket.append(now)

    def clear_key(self, key: str) -> None:
        """Clear failure history after a successful authentication."""
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        """Reset all tracked buckets (used in automated tests)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def get_client_ip(request: Request) -> str:
    """Extract best-effort client IP address for rate limiting and audit logs."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    max_attempts: int | None = None,
    window_seconds: int | None = None,
    subject_key: str | None = None,
) -> None:
    """Enforce sliding-window rate limit for an endpoint."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    limit = max_attempts or settings.login_max_attempts
    window = window_seconds or settings.auth_rate_limit_window_seconds
    ip = get_client_ip(request)
    key = f"{scope}:{ip}:{subject_key or ''}"

    allowed, retry_after = rate_limiter.check_and_record(
        key,
        max_attempts=limit,
        window_seconds=window,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )
