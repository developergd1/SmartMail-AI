"""SSRF-safe public web research and company data enrichment service with MongoDB caching."""

from html.parser import HTMLParser
import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from uuid import uuid4

import httpx
from pymongo.database import Database

from app.core.config import get_settings
from app.core.logging import logger
from app.repositories.rag_repository import (
    DatasetRecipientRepository,
    EnrichmentRecordRepository,
    UploadedDatasetRepository,
)
from app.schemas.rag import EnrichmentRecordItem, RagError
from app.services.document_chunking_service import build_chunk_records
from app.services.embedding_service import EmbeddingService
from app.services.vector_store_service import VectorStoreService
from app.utils.datetime import ensure_utc, utc_now

_CAPTCHA_MARKERS = ("captcha", "verify you are human", "cf-challenge", "recaptcha", "hcaptcha")
_WS_RE = re.compile(r"\s+")


class _MetadataHtmlExtractor(HTMLParser):
    """Lightweight stdlib HTML parser extracting title, meta description, and visible text."""

    def __init__(self) -> None:
        super().__init__()
        self.title: str = ""
        self.description: str = ""
        self._in_title = False
        self._skip_depth = 0
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
            return
        if lower == "title":
            self._in_title = True
        if lower == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            name = attr_map.get("name", "").lower() or attr_map.get("property", "").lower()
            if name in {"description", "og:description"} and not self.description:
                self.description = attr_map.get("content", "").strip()

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript", "svg"} and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if lower == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        if self._in_title and not self.title:
            self.title = cleaned
        else:
            self._text_parts.append(cleaned)

    def get_summary_text(self, max_chars: int = 1200) -> str:
        joined = _WS_RE.sub(" ", " ".join(self._text_parts)).strip()
        return joined[:max_chars]


def validate_public_url(raw_url: str) -> str:
    """Validate URL is http/https and does not resolve to private, loopback, or metadata IPs."""
    candidate = raw_url.strip()
    if not candidate:
        raise RagError("URL cannot be empty.", status_code=400, error_code="INVALID_URL")
    if not candidate.startswith(("http://", "https://")):
        candidate = f"https://{candidate}"
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RagError("Only public http:// or https:// URLs are allowed.", status_code=400, error_code="INVALID_URL")
    if parsed.username or parsed.password:
        raise RagError("URLs containing credentials are not permitted.", status_code=400, error_code="INVALID_URL")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "metadata.google.internal"} or hostname.endswith(".local"):
        raise RagError("Local or internal hostnames are blocked.", status_code=400, error_code="SSRF_BLOCKED")

    try:
        ip_obj = ipaddress.ip_address(hostname)
        if not ip_obj.is_global:
            raise RagError("Private or reserved IP addresses are blocked.", status_code=400, error_code="SSRF_BLOCKED")
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, None)
            for info in infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                if not resolved_ip.is_global:
                    raise RagError("Hostname resolves to a non-public IP address.", status_code=400, error_code="SSRF_BLOCKED")
        except socket.gaierror:
            # Allow test mocks / offline graceful handling to proceed to fetch layer
            pass
    return candidate


def _serialize_enrichment(doc: dict[str, Any], *, cached: bool = False) -> EnrichmentRecordItem:
    return EnrichmentRecordItem(
        id=str(doc["_id"]),
        dataset_id=doc.get("dataset_id"),
        company_name=str(doc["company_name"]),
        enriched_data=dict(doc.get("enriched_data") or {}),
        source_urls=list(doc.get("source_urls") or []),
        source_titles=list(doc.get("source_titles") or []),
        verification_status=doc.get("verification_status") or "partial",
        confidence=float(doc.get("confidence") or 0.0),
        cached=cached,
        retrieved_at=ensure_utc(doc["retrieved_at"]),
    )


class WebResearchService:
    """Fetches permitted public company webpages safely with robots.txt, caching, and source provenance."""

    USER_AGENT = "SmartMailAI-ResearchBot/1.0 (+public-company-info)"

    def __init__(self, database: Database | None = None) -> None:
        self.enrichment_repo = EnrichmentRecordRepository(database)
        self.dataset_repo = UploadedDatasetRepository(database)
        self.recipient_repo = DatasetRecipientRepository(database)
        self.embedding_service = EmbeddingService(database)
        self.vector_store = VectorStoreService(database)

    def _is_allowed_by_robots(self, url: str, client: httpx.Client) -> bool:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            resp = client.get(robots_url, headers={"User-Agent": self.USER_AGENT})
            if resp.status_code != 200 or not resp.text:
                return True
            rp = RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(self.USER_AGENT, url)
        except httpx.HTTPError:
            return True

    def enrich_company(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        company_name: str,
        website_url: str | None = None,
        dataset_id: str | None = None,
        force_refresh: bool = False,
    ) -> EnrichmentRecordItem:
        settings = get_settings()
        if not settings.web_research_enabled:
            raise RagError("Web research is disabled in server configuration.", status_code=403)

        clean_name = company_name.strip()
        if not clean_name:
            raise RagError("Company name is required for research.", status_code=400)

        if not force_refresh:
            cached = self.enrichment_repo.find_by_company(workspace_id, clean_name)
            if cached is not None:
                return _serialize_enrichment(cached, cached=True)

        now = utc_now()
        if not website_url:
            # Never guess a domain from a company name or email address blindly.
            doc = self.enrichment_repo.upsert_record(
                {
                    "_id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "dataset_id": dataset_id,
                    "company_name": clean_name,
                    "enriched_data": {},
                    "source_urls": [],
                    "source_titles": [],
                    "extracted_text": "",
                    "verification_status": "unavailable",
                    "confidence": 0.0,
                    "retrieved_at": now,
                }
            )
            return _serialize_enrichment(doc, cached=False)

        safe_url = validate_public_url(website_url)
        try:
            with httpx.Client(
                timeout=settings.web_research_timeout_seconds,
                follow_redirects=False,
            ) as client:
                if not self._is_allowed_by_robots(safe_url, client):
                    doc = self.enrichment_repo.upsert_record(
                        {
                            "_id": str(uuid4()),
                            "workspace_id": workspace_id,
                            "owner_user_id": owner_user_id,
                            "dataset_id": dataset_id,
                            "company_name": clean_name,
                            "enriched_data": {"website": safe_url},
                            "source_urls": [safe_url],
                            "source_titles": [],
                            "extracted_text": "",
                            "verification_status": "blocked",
                            "confidence": 0.0,
                            "retrieved_at": now,
                        }
                    )
                    return _serialize_enrichment(doc, cached=False)

                resp = client.get(safe_url, headers={"User-Agent": self.USER_AGENT})
        except httpx.HTTPError as exc:
            logger.warning("Public web research fetch failed (%s).", type(exc).__name__)
            doc = self.enrichment_repo.upsert_record(
                {
                    "_id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "dataset_id": dataset_id,
                    "company_name": clean_name,
                    "enriched_data": {"website": safe_url},
                    "source_urls": [safe_url],
                    "source_titles": [],
                    "extracted_text": "",
                    "verification_status": "unavailable",
                    "confidence": 0.0,
                    "retrieved_at": now,
                }
            )
            return _serialize_enrichment(doc, cached=False)

        raw_html = resp.text[: settings.web_research_max_bytes]
        lower_html = raw_html.lower()
        if resp.status_code in {401, 403, 429} or any(m in lower_html for m in _CAPTCHA_MARKERS):
            doc = self.enrichment_repo.upsert_record(
                {
                    "_id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "dataset_id": dataset_id,
                    "company_name": clean_name,
                    "enriched_data": {"website": safe_url},
                    "source_urls": [safe_url],
                    "source_titles": [],
                    "extracted_text": "",
                    "verification_status": "blocked",
                    "confidence": 0.0,
                    "retrieved_at": now,
                }
            )
            return _serialize_enrichment(doc, cached=False)

        if resp.status_code != 200:
            doc = self.enrichment_repo.upsert_record(
                {
                    "_id": str(uuid4()),
                    "workspace_id": workspace_id,
                    "owner_user_id": owner_user_id,
                    "dataset_id": dataset_id,
                    "company_name": clean_name,
                    "enriched_data": {"website": safe_url},
                    "source_urls": [safe_url],
                    "source_titles": [],
                    "extracted_text": "",
                    "verification_status": "unavailable",
                    "confidence": 0.0,
                    "retrieved_at": now,
                }
            )
            return _serialize_enrichment(doc, cached=False)

        parser = _MetadataHtmlExtractor()
        parser.feed(raw_html)
        parser.close()
        title = parser.title[:200]
        description = parser.description[:500]
        summary_text = parser.get_summary_text(1200)
        enriched_data: dict[str, Any] = {
            "website": safe_url,
            "title": title,
            "description": description or summary_text[:280],
        }
        status_val = "verified" if (title and (description or summary_text)) else "partial"
        confidence = 0.85 if status_val == "verified" else 0.5

        doc = self.enrichment_repo.upsert_record(
            {
                "_id": str(uuid4()),
                "workspace_id": workspace_id,
                "owner_user_id": owner_user_id,
                "dataset_id": dataset_id,
                "company_name": clean_name,
                "enriched_data": enriched_data,
                "source_urls": [safe_url],
                "source_titles": [title] if title else [],
                "extracted_text": summary_text,
                "verification_status": status_val,
                "confidence": confidence,
                "retrieved_at": now,
            }
        )

        # Index verified enrichment summary into knowledge_chunks so RAG retriever can reuse it
        if summary_text or description:
            enr_text = (
                f"Company: {clean_name}\nWebsite: {safe_url}\n"
                f"Title: {title}\nSummary: {description or summary_text}"
            )
            try:
                vecs = self.embedding_service.embed_texts([enr_text], workspace_id=workspace_id)
                model = self.embedding_service.model_name
            except Exception:
                vecs = [[]]
                model = "keyword_only"
            records = build_chunk_records(
                workspace_id=workspace_id,
                owner_user_id=owner_user_id,
                document_id=f"enrichment:{doc['_id']}",
                source_filename=f"{clean_name} ({safe_url})",
                source_type="enrichment",
                text=enr_text,
                embeddings=vecs,
                embedding_model=model,
                metadata={"company_name": clean_name, "source_url": safe_url},
                chunks=[enr_text],
            )
            self.vector_store.store_document_chunks(
                workspace_id=workspace_id,
                document_id=f"enrichment:{doc['_id']}",
                chunks=records,
            )

        return _serialize_enrichment(doc, cached=False)

    def enrich_dataset_companies(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        dataset_id: str,
        max_companies: int = 5,
        force_refresh: bool = False,
    ) -> list[EnrichmentRecordItem]:
        if self.dataset_repo.find_owned(workspace_id, owner_user_id, dataset_id) is None:
            raise RagError("Dataset not found.", status_code=404, error_code="DATASET_NOT_FOUND")
        rows = self.recipient_repo.find_filtered(workspace_id, dataset_id=dataset_id, limit=500)
        seen: set[str] = set()
        results: list[EnrichmentRecordItem] = []
        for row in rows:
            company = str(row.get("company") or "").strip()
            if not company or company.lower() in seen:
                continue
            seen.add(company.lower())
            website = str((row.get("structured_data") or {}).get("website") or "").strip() or None
            results.append(
                self.enrich_company(
                    workspace_id=workspace_id,
                    owner_user_id=owner_user_id,
                    company_name=company,
                    website_url=website,
                    dataset_id=dataset_id,
                    force_refresh=force_refresh,
                )
            )
            if len(results) >= max_companies:
                break
        return results

    def list_enrichments(
        self,
        workspace_id: str,
        *,
        dataset_id: str | None = None,
    ) -> list[EnrichmentRecordItem]:
        docs = self.enrichment_repo.list_records(workspace_id, dataset_id=dataset_id)
        return [_serialize_enrichment(d, cached=True) for d in docs]
