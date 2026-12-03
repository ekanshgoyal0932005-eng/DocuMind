
from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.models.schemas import (
    DashboardStatsOut,
    DocumentOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)

logger = logging.getLogger(__name__)

SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(name: str) -> str:
    base = SLUG_RE.sub("-", name.lower()).strip("-") or "workspace"
    return f"{base[:40]}-{uuid.uuid4().hex[:6]}"


def _doc_to_out(doc: dict[str, Any]) -> DocumentOut:
    return DocumentOut(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        workspace_id=doc["workspace_id"],
        title=doc["title"],
        original_filename=doc["original_filename"],
        file_type=doc["file_type"],
        mime_type=doc["mime_type"],
        file_size=doc["file_size"],
        sha256=doc["sha256"],
        page_count=doc.get("page_count", 0),
        word_count=doc.get("word_count", 0),
        chunk_count=doc.get("chunk_count", 0),
        status=doc["status"],
        progress=doc.get("progress", 0),
        status_message=doc.get("status_message", ""),
        error_message=doc.get("error_message"),
        tags=doc.get("tags", []),
        ocr_applied=doc.get("ocr_applied", False),
        summary=doc.get("summary"),
        entities=doc.get("entities"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


class WorkspaceService:
    """Manages user-isolated workspaces and dashboard aggregations."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self.db = db

    async def get_or_create_default(self, user_id: str) -> WorkspaceOut:
        existing = await self.db.workspaces.find_one(
            {
                "user_id": user_id,
                "is_default": True,
            }
        )

        if existing:
            doc_count = await self.db.documents.count_documents(
                {
                    "user_id": user_id,
                    "workspace_id": str(existing["_id"]),
                }
            )
            return self._to_out(existing, doc_count)

        now = datetime.now(UTC)
        ws_id = str(uuid.uuid4())

        payload = {
            "_id": ws_id,
            "user_id": user_id,
            "name": "Personal Workspace",
            "slug": _slugify("personal"),
            "description": (
                "Default private workspace for your documents and AI research."
            ),
            "is_default": True,
            "created_at": now,
            "updated_at": now,
        }

        try:
            await self.db.workspaces.insert_one(payload)
            return self._to_out(payload, 0)

        except DuplicateKeyError:
            # Another request may have created the default workspace.
            existing = await self.db.workspaces.find_one(
                {
                    "user_id": user_id,
                    "is_default": True,
                }
            )

            if existing:
                doc_count = await self.db.documents.count_documents(
                    {
                        "user_id": user_id,
                        "workspace_id": str(existing["_id"]),
                    }
                )
                return self._to_out(existing, doc_count)

            raise

    async def list_workspaces(self, user_id: str) -> list[WorkspaceOut]:
        await self.get_or_create_default(user_id)

        cursor = self.db.workspaces.find(
            {"user_id": user_id}
        ).sort("created_at", 1)

        items: list[WorkspaceOut] = []

        async for workspace in cursor:
            count = await self.db.documents.count_documents(
                {
                    "user_id": user_id,
                    "workspace_id": str(workspace["_id"]),
                }
            )

            items.append(self._to_out(workspace, count))

        return items

    async def create_workspace(
        self,
        user_id: str,
        data: WorkspaceCreate,
    ) -> WorkspaceOut:
        now = datetime.now(UTC)
        ws_id = str(uuid.uuid4())

        payload = {
            "_id": ws_id,
            "user_id": user_id,
            "name": data.name.strip(),
            "slug": _slugify(data.name),
            "description": data.description.strip(),
            "is_default": False,
            "created_at": now,
            "updated_at": now,
        }

        await self.db.workspaces.insert_one(payload)

        return self._to_out(payload, 0)

    async def require_workspace(
        self,
        user_id: str,
        workspace_id: str,
    ) -> dict[str, Any]:
        workspace = await self.db.workspaces.find_one(
            {
                "_id": workspace_id,
                "user_id": user_id,
            }
        )

        if not workspace:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found or access denied.",
            )

        return workspace

    async def update_workspace(
        self,
        user_id: str,
        workspace_id: str,
        data: WorkspaceUpdate,
    ) -> WorkspaceOut:
        await self.require_workspace(user_id, workspace_id)

        updates: dict[str, Any] = {
            "updated_at": datetime.now(UTC),
        }

        if data.name is not None:
            updates["name"] = data.name.strip()

        if data.description is not None:
            updates["description"] = data.description.strip()

        await self.db.workspaces.update_one(
            {
                "_id": workspace_id,
                "user_id": user_id,
            },
            {"$set": updates},
        )

        workspace = await self.require_workspace(
            user_id,
            workspace_id,
        )

        count = await self.db.documents.count_documents(
            {
                "user_id": user_id,
                "workspace_id": workspace_id,
            }
        )

        return self._to_out(workspace, count)

    async def get_dashboard_stats(
        self,
        user_id: str,
        workspace_id: str,
    ) -> DashboardStatsOut:
        await self.require_workspace(user_id, workspace_id)

        query = {
            "user_id": user_id,
            "workspace_id": workspace_id,
        }

        # Aggregate dashboard metrics in MongoDB instead of loading
        # every document into application memory.
        pipeline = [
            {"$match": query},
            {
                "$group": {
                    "_id": None,
                    "total_documents": {"$sum": 1},
                    "ready_documents": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$status", "ready"]},
                                1,
                                0,
                            ]
                        }
                    },
                    "failed_documents": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$status", "failed"]},
                                1,
                                0,
                            ]
                        }
                    },
                    "total_pages": {
                        "$sum": {"$ifNull": ["$page_count", 0]}
                    },
                    "total_storage_bytes": {
                        "$sum": {"$ifNull": ["$file_size", 0]}
                    },
                    "total_summaries": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$and": [
                                        {"$ne": ["$summary", None]},
                                        {"$ne": ["$summary", ""]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                }
            },
        ]

        aggregation = await self.db.documents.aggregate(pipeline).to_list(
            length=1
        )

        metrics = aggregation[0] if aggregation else {
            "total_documents": 0,
            "ready_documents": 0,
            "failed_documents": 0,
            "total_pages": 0,
            "total_storage_bytes": 0,
            "total_summaries": 0,
        }

        total_documents = int(metrics["total_documents"])
        ready_documents = int(metrics["ready_documents"])
        failed_documents = int(metrics["failed_documents"])

        processing_documents = max(
            0,
            total_documents - ready_documents - failed_documents,
        )

        total_chat_messages = await self.db.chat_messages.count_documents(
            {
                "user_id": user_id,
                "workspace_id": workspace_id,
            }
        )

        recent_cursor = (
            self.db.documents.find(query)
            .sort("created_at", -1)
            .limit(6)
        )

        recent_documents = [
            _doc_to_out(document)
            async for document in recent_cursor
        ]

        return DashboardStatsOut(
            total_documents=total_documents,
            ready_documents=ready_documents,
            processing_documents=processing_documents,
            failed_documents=failed_documents,
            total_pages=int(metrics["total_pages"]),
            total_storage_bytes=int(metrics["total_storage_bytes"]),
            total_chat_messages=total_chat_messages,
            total_summaries=int(metrics["total_summaries"]),
            recent_documents=recent_documents,
        )

    @staticmethod
    def _to_out(
        workspace: dict[str, Any],
        doc_count: int,
    ) -> WorkspaceOut:
        return WorkspaceOut(
            id=str(workspace["_id"]),
            user_id=workspace["user_id"],
            name=workspace["name"],
            slug=workspace["slug"],
            description=workspace.get("description", ""),
            is_default=bool(workspace.get("is_default", False)),
            document_count=doc_count,
            created_at=workspace["created_at"],
            updated_at=workspace["updated_at"],
        )
