"""MongoDB connection manager, collections, and index initialization."""

import logging
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from backend.config import Config

logger = logging.getLogger(__name__)

_client = None
_db = None
_indexes_ready = False


def get_client() -> MongoClient:
    """Return a cached MongoClient instance."""
    global _client
    if _client is None:
        _client = MongoClient(
            Config.MONGO_URI,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
        )
    return _client


def get_db():
    """Return the active MongoDB database instance and ensure indexes once."""
    global _db, _indexes_ready
    if _db is None:
        _db = get_client()[Config.MONGO_DB_NAME]

    if not _indexes_ready:
        ensure_indexes(_db)

    return _db


def ensure_indexes(db) -> None:
    """Create useful indexes if MongoDB is reachable."""
    global _indexes_ready
    try:
        db.users.create_index([("email", ASCENDING)], unique=True)
        db.medicines.create_index([("owner_id", ASCENDING), ("name", ASCENDING)])
        db.medicines.create_index([("owner_id", ASCENDING), ("batch_number", ASCENDING)])
        db.medicines.create_index([("owner_id", ASCENDING), ("expiry_date", ASCENDING)])
        db.suppliers.create_index([("owner_id", ASCENDING), ("name", ASCENDING)])
        db.transactions.create_index([("owner_id", ASCENDING), ("created_at", DESCENDING)])
        db.transactions.create_index([("owner_id", ASCENDING), ("medicine_id", ASCENDING)])
        _indexes_ready = True
    except PyMongoError as exc:
        logger.warning("Could not initialize MongoDB indexes yet: %s", exc)


def ping_db() -> tuple[bool, str]:
    """Verify MongoDB connectivity and return (is_ok, message)."""
    try:
        get_client().admin.command("ping")
        get_db()
        return True, "MongoDB connection is healthy."
    except PyMongoError as exc:
        return False, f"MongoDB is unreachable: {exc}"
