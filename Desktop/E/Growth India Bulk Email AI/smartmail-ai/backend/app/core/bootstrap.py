"""Controlled bootstrap process for the single global Platform Super Admin."""

from uuid import uuid4

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.audit import log_security_event
from app.core.config import get_settings
from app.core.database import close_mongo_connection, connect_to_mongo, get_database
from app.core.logging import configure_logging, logger
from app.core.security import (
    hash_password,
    normalize_email,
    validate_password_strength,
)
from app.models.collections import USERS_COLLECTION, WORKSPACES_COLLECTION
from app.models.enums import AccountStatus, AccountType
from app.utils.datetime import utc_now


def bootstrap_super_admin(db: Database) -> bool:
    """Create the single global Super Admin account if not already present.

    Returns True if a new Super Admin was created, False if one already exists
    or bootstrap credentials are not configured.
    """
    settings = get_settings()
    if not settings.super_admin_email or not settings.super_admin_password:
        return False

    existing_super_admin = db[USERS_COLLECTION].find_one(
        {"account_type": AccountType.SUPER_ADMIN}
    )
    if existing_super_admin is not None:
        return False

    email = normalize_email(settings.super_admin_email)
    if db[USERS_COLLECTION].find_one({"email": email}) is not None:
        logger.warning(
            "Super Admin bootstrap skipped because configured email already belongs to an existing account."
        )
        return False

    validate_password_strength(settings.super_admin_password)

    now = utc_now()
    user_id = str(uuid4())
    workspace_id = str(uuid4())

    workspace_doc = {
        "_id": workspace_id,
        "owner_user_id": user_id,
        "workspace_name": "Platform Administration Workspace",
        "status": AccountStatus.ACTIVE,
        "created_at": now,
        "updated_at": now,
    }
    user_doc = {
        "_id": user_id,
        "full_name": settings.super_admin_full_name or "Platform Super Admin",
        "email": email,
        "password_hash": hash_password(settings.super_admin_password),
        "account_type": AccountType.SUPER_ADMIN,
        "workspace_id": workspace_id,
        "company_name": "SmartMail AI Platform",
        "status": AccountStatus.ACTIVE,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }

    try:
        db[WORKSPACES_COLLECTION].insert_one(workspace_doc)
        db[USERS_COLLECTION].insert_one(user_doc)
    except DuplicateKeyError:
        db[WORKSPACES_COLLECTION].delete_one({"_id": workspace_id})
        return False
    except Exception:
        db[WORKSPACES_COLLECTION].delete_one({"_id": workspace_id})
        raise

    log_security_event(
        "platform.super_admin.bootstrapped",
        actor_user_id=user_id,
        target_id=user_id,
    )
    logger.info("Bootstrapped the global Platform Super Admin account.")
    return True


if __name__ == "__main__":
    configure_logging()
    if connect_to_mongo():
        database = get_database()
        if database is not None:
            created = bootstrap_super_admin(database)
            logger.info("Super Admin bootstrap completed (created=%s).", created)
        close_mongo_connection()
    else:
        logger.error("Cannot bootstrap Super Admin: MongoDB is unreachable.")
