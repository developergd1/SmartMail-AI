"""Reusable MongoDB connection lifecycle powered by PyMongo."""

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError


class DatabaseUnavailableError(PyMongoError):
    """Raised when MongoDB is unavailable or uninitialized."""


def format_pymongo_error(exc: PyMongoError) -> str:
    """Return a non-sensitive diagnostic summary for PyMongo exceptions."""
    name = type(exc).__name__
    code = getattr(exc, "code", None)
    details = getattr(exc, "details", None)
    errmsg = details.get("errmsg") if isinstance(details, dict) else None
    parts = [name]
    if code is not None:
        parts.append(f"code={code}")
    if errmsg:
        parts.append(str(errmsg)[:160])
    return " | ".join(parts)

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None

from app.core.config import get_settings
from app.core.indexes import ensure_indexes
from app.core.logging import logger


class DatabaseManager:
    """Manages a single reusable PyMongo client for the application lifecycle."""

    def __init__(self) -> None:
        self._client: MongoClient | None = None
        self._database: Database | None = None
        self._initialized: bool = False

    def _ensure_initialized(self) -> None:
        if self._initialized or self._database is None:
            return
        ensure_indexes(self._database)
        from app.core.bootstrap import bootstrap_super_admin

        bootstrap_super_admin(self._database)
        self._initialized = True

    def connect(self) -> bool:
        """Initialize the MongoDB client, verify connectivity, ensure indexes, and bootstrap Super Admin."""
        settings = get_settings()
        try:
            if self._client is None:
                client_kwargs = {
                    "serverSelectionTimeoutMS": settings.mongodb_server_selection_timeout_ms,
                    "connectTimeoutMS": settings.mongodb_server_selection_timeout_ms,
                    "tz_aware": True,
                }
                if certifi is not None and settings.mongodb_url.startswith("mongodb+srv://"):
                    client_kwargs["tlsCAFile"] = certifi.where()

                self._client = MongoClient(settings.mongodb_url, **client_kwargs)
                self._database = self._client[settings.database_name]

            self._client.admin.command("ping")
            self._ensure_initialized()
            logger.info("Connected to MongoDB database '%s'.", settings.database_name)
            return True
        except PyMongoError as exc:
            logger.warning(
                "MongoDB unreachable during startup check (%s). Application will stay online in degraded state.",
                format_pymongo_error(exc),
            )
            return False

    def set_database_for_testing(self, database: Database) -> None:
        """Inject an explicit Database instance (e.g. mongomock) and ensure indexes."""
        self._database = database
        ensure_indexes(database)
        self._initialized = True

    def close(self) -> None:
        """Close the MongoDB client cleanly on application shutdown."""
        if self._client is not None:
            self._client.close()
        self._client = None
        self._database = None
        self._initialized = False
        logger.info("Closed MongoDB client connection.")

    def get_database(self) -> Database | None:
        """Return the active Database handle if initialized."""
        return self._database

    def ping(self) -> bool:
        """Check whether MongoDB responds to a ping command."""
        if self._client is None:
            return False
        try:
            self._client.admin.command("ping")
            self._ensure_initialized()
            return True
        except PyMongoError as exc:
            logger.warning("MongoDB ping failed (%s).", format_pymongo_error(exc))
            return False


db_manager = DatabaseManager()


def connect_to_mongo() -> bool:
    """Startup helper to initialize MongoDB connectivity."""
    return db_manager.connect()


def close_mongo_connection() -> None:
    """Shutdown helper to dispose of the MongoDB client."""
    db_manager.close()


def get_database() -> Database | None:
    """Return the shared MongoDB database instance."""
    return db_manager.get_database()


def require_database() -> Database:
    """Return the active Database handle, attempting lazy reconnect before raising 503-mapped error."""
    db = db_manager.get_database()
    if db is None:
        db_manager.connect()
        db = db_manager.get_database()
    if db is None:
        raise DatabaseUnavailableError("Database connection is not initialized.")
    if not db_manager._initialized and db_manager._client is not None:
        db_manager._ensure_initialized()
    return db
