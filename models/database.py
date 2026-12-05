"""
models/database.py
MongoDB persistence layer using PyMongo (supports local MongoDB and MongoDB Atlas).
Handles connection failures gracefully and enforces user consent before saving.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional

from pymongo import MongoClient, DESCENDING
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)


class DatabaseUnavailableError(Exception):
    """Raised when a persistence operation is requested while MongoDB is unreachable."""


class DatabaseManager:
    """Wrapper around PyMongo managing CareerLens collections safely."""

    def __init__(self, mongo_uri: str, db_name: str, timeout_ms: int = 3000, client: Any = None):
        self.mongo_uri = mongo_uri
        self.db_name = db_name
        self.timeout_ms = timeout_ms
        self._client = client
        self._db = None
        self._indexes_initialized = False

        if self._client is not None:
            self._db = self._client[self.db_name]
            self._ensure_indexes()

    def _connect(self) -> None:
        if self._client is None:
            self._client = MongoClient(
                self.mongo_uri,
                serverSelectionTimeoutMS=self.timeout_ms,
                connectTimeoutMS=self.timeout_ms,
            )
            self._db = self._client[self.db_name]

    def is_connected(self) -> bool:
        """Ping MongoDB quickly to determine live availability."""
        try:
            self._connect()
            self._client.admin.command("ping")
            if not self._indexes_initialized:
                self._ensure_indexes()
            return True
        except PyMongoError as exc:
            logger.warning("MongoDB ping failed: %s", exc)
            return False

    def _get_db(self):
        if not self.is_connected():
            raise DatabaseUnavailableError(
                "MongoDB is currently unavailable. Check MONGO_URI or start your MongoDB server."
            )
        return self._db

    def _ensure_indexes(self) -> None:
        """Create indexes on core collections without failing app startup."""
        if self._db is None:
            return
        try:
            self._db.users.create_index("user_id", unique=True)
            self._db.resume_analyses.create_index("report_id", unique=True)
            self._db.resume_analyses.create_index([("user_id", 1), ("generated_at", DESCENDING)])
            self._db.learning_progress.create_index("report_id", unique=True)
            self._indexes_initialized = True
        except PyMongoError as exc:
            logger.warning("Failed to initialize MongoDB indexes: %s", exc)

    # ------------------------------------------------------------------
    # Users Collection
    # ------------------------------------------------------------------

    def upsert_user(
        self,
        user_id: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        consent_given: bool = False,
    ) -> Dict[str, Any]:
        db = self._get_db()
        now = datetime.now(timezone.utc).isoformat()
        update_fields: Dict[str, Any] = {
            "consent_given": bool(consent_given),
            "updated_at": now,
        }
        if name is not None:
            update_fields["name"] = name
        if email is not None:
            update_fields["email"] = email

        db.users.update_one(
            {"user_id": user_id},
            {"$set": update_fields, "$setOnInsert": {"user_id": user_id, "created_at": now}},
            upsert=True,
        )
        doc = db.users.find_one({"user_id": user_id}, {"_id": 0})
        return doc or {}

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        db = self._get_db()
        return db.users.find_one({"user_id": user_id}, {"_id": 0})

    def delete_user_and_data(self, user_id: str) -> Dict[str, int]:
        """Delete user profile, all their saved analyses, and all roadmap progress."""
        db = self._get_db()
        user_res = db.users.delete_many({"user_id": user_id})
        analyses_res = db.resume_analyses.delete_many({"user_id": user_id})
        progress_res = db.learning_progress.delete_many({"user_id": user_id})
        return {
            "users_deleted": user_res.deleted_count,
            "analyses_deleted": analyses_res.deleted_count,
            "progress_deleted": progress_res.deleted_count,
        }

    # ------------------------------------------------------------------
    # Resume Analyses Collection
    # ------------------------------------------------------------------

    def save_analysis(
        self,
        report_data: Dict[str, Any],
        user_id: str,
        consent_given: bool,
    ) -> Dict[str, Any]:
        """Persist validated report only when explicit user consent is True."""
        if not consent_given:
            raise ValueError("User consent is required before saving analysis history.")

        db = self._get_db()
        metadata = report_data.get("report_metadata", {})
        overall = report_data.get("overall_analysis", {})
        report_id = metadata.get("report_id")

        self.upsert_user(user_id=user_id, consent_given=True)

        record = {
            "report_id": report_id,
            "user_id": user_id,
            "target_role": metadata.get("target_role", ""),
            "generated_at": metadata.get("generated_at", datetime.now(timezone.utc).isoformat()),
            "alignment_score": overall.get("alignment_score", 0),
            "matched_count": overall.get("matched_count", 0),
            "partial_count": overall.get("partial_count", 0),
            "missing_count": overall.get("missing_count", 0),
            "report_data": report_data,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        db.resume_analyses.update_one(
            {"report_id": report_id},
            {"$set": record},
            upsert=True,
        )

        # Ensure an empty learning_progress document exists for this report
        db.learning_progress.update_one(
            {"report_id": report_id},
            {
                "$setOnInsert": {
                    "report_id": report_id,
                    "user_id": user_id,
                    "completed_topics": {},
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            },
            upsert=True,
        )
        return {k: v for k, v in record.items() if k != "_id"}

    def list_analyses(self, user_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        db = self._get_db()
        query = {"user_id": user_id} if user_id else {}
        cursor = (
            db.resume_analyses.find(
                query,
                {
                    "_id": 0,
                    "report_id": 1,
                    "user_id": 1,
                    "target_role": 1,
                    "generated_at": 1,
                    "alignment_score": 1,
                    "matched_count": 1,
                    "partial_count": 1,
                    "missing_count": 1,
                },
            )
            .sort("generated_at", DESCENDING)
            .limit(limit)
        )
        return list(cursor)

    def get_analysis(self, report_id: str) -> Optional[Dict[str, Any]]:
        db = self._get_db()
        doc = db.resume_analyses.find_one({"report_id": report_id}, {"_id": 0})
        return doc

    def delete_analysis(self, report_id: str) -> bool:
        db = self._get_db()
        res = db.resume_analyses.delete_one({"report_id": report_id})
        db.learning_progress.delete_one({"report_id": report_id})
        return res.deleted_count > 0

    # ------------------------------------------------------------------
    # Learning Progress Collection
    # ------------------------------------------------------------------

    def get_learning_progress(self, report_id: str) -> Dict[str, bool]:
        db = self._get_db()
        doc = db.learning_progress.find_one({"report_id": report_id}, {"_id": 0})
        if not doc:
            return {}
        return dict(doc.get("completed_topics", {}))

    def update_learning_progress(
        self, report_id: str, user_id: str, topic_key: str, completed: bool
    ) -> Dict[str, bool]:
        db = self._get_db()
        now = datetime.now(timezone.utc).isoformat()
        existing = db.learning_progress.find_one({"report_id": report_id})
        completed_topics = dict(existing.get("completed_topics", {})) if existing else {}
        if completed:
            completed_topics[topic_key] = True
        else:
            completed_topics.pop(topic_key, None)

        db.learning_progress.update_one(
            {"report_id": report_id},
            {
                "$set": {
                    "user_id": user_id,
                    "completed_topics": completed_topics,
                    "updated_at": now,
                },
                "$setOnInsert": {"report_id": report_id},
            },
            upsert=True,
        )
        return completed_topics
