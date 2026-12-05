from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.schemas import ActivityCategory, ActivityLogOut

logger = logging.getLogger(__name__)


async def record_activity(
    db: AsyncIOMotorDatabase,
    *,
    user_id: str,
    workspace_id: str,
    category: ActivityCategory,
    action: str,
    title: str,
    description: str = "",
    document_id: str | None = None,
    document_title: str | None = None,
) -> None:
    """Safely persist a workspace activity event without interrupting the caller."""
    try:
        await db.activity_logs.insert_one(
            {
                "_id": str(uuid.uuid4()),
                "user_id": user_id,
                "workspace_id": workspace_id,
                "category": category,
                "action": action,
                "title": title[:180],
                "description": description[:400],
                "document_id": document_id,
                "document_title": document_title,
                "created_at": datetime.now(UTC),
            }
        )
    except Exception:
        logger.warning("Failed to record activity log '%s'", action, exc_info=True)


class ActivityService:
    """Queries workspace activity feeds."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self.db = db

    async def list_activity(
        self,
        *,
        user_id: str,
        workspace_id: str,
        category: str | None = None,
        limit: int = 40,
    ) -> list[ActivityLogOut]:
        query: dict[str, Any] = {
            "user_id": user_id,
            "workspace_id": workspace_id,
        }
        if category and category != "all":
            query["category"] = category

        cursor = (
            self.db.activity_logs.find(query)
            .sort("created_at", -1)
            .limit(limit)
        )
        return [self._to_out(item) async for item in cursor]

    @staticmethod
    def _to_out(doc: dict[str, Any]) -> ActivityLogOut:
        return ActivityLogOut(
            id=str(doc["_id"]),
            workspace_id=doc["workspace_id"],
            category=doc["category"],
            action=doc["action"],
            title=doc["title"],
            description=doc.get("description", ""),
            document_id=doc.get("document_id"),
            document_title=doc.get("document_title"),
            created_at=doc["created_at"],
        )
