from __future__ import annotations

import inspect
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.models.schemas import (
    ActivityLogOut,
    DailyActivityPoint,
    DashboardStatsOut,
    DocumentOut,
    RadarSummaryOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services.activity_service import record_activity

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
        last_accessed_at=doc.get("last_accessed_at"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


async def _collect_async_cursor(cursor: Any) -> list[dict[str, Any]]:
    if cursor is None or not hasattr(cursor, "__aiter__"):
        return []
    try:
        return [item async for item in cursor]
    except TypeError:
        return []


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
        await record_activity(
            self.db,
            user_id=user_id,
            workspace_id=ws_id,
            category="workspace",
            action="workspace_created",
            title=f'Created workspace "{payload["name"]}"',
            description=payload["description"],
        )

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
        recent_docs_raw = await _collect_async_cursor(recent_cursor)
        recent_documents = [_doc_to_out(document) for document in recent_docs_raw]

        # Derive real breakdown & daily activity from workspace collections
        all_docs_raw = await _collect_async_cursor(self.db.documents.find(query))
        if not all_docs_raw:
            all_docs_raw = recent_docs_raw

        file_type_breakdown: dict[str, int] = {"pdf": 0, "docx": 0}
        for d in all_docs_raw:
            ft = str(d.get("file_type", "")).lower()
            if ft in file_type_breakdown:
                file_type_breakdown[ft] += 1

        status_breakdown = {
            "ready": ready_documents,
            "processing": processing_documents,
            "failed": failed_documents,
        }

        recently_accessed_raw = sorted(
            all_docs_raw,
            key=lambda d: (
                d.get("last_accessed_at") or d.get("updated_at") or d.get("created_at")
            ),
            reverse=True,
        )[:5]
        recently_accessed_documents = [_doc_to_out(d) for d in recently_accessed_raw]

        # 7-day activity series from real timestamps
        today = datetime.now(UTC).date()
        day_buckets: dict[str, dict[str, int]] = {}
        day_order: list[tuple[str, str]] = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            key = day.isoformat()
            day_order.append((key, day.strftime("%a")))
            day_buckets[key] = {"uploads": 0, "ai_interactions": 0}

        for d in all_docs_raw:
            created = d.get("created_at")
            if isinstance(created, datetime):
                k = created.date().isoformat()
                if k in day_buckets:
                    day_buckets[k]["uploads"] += 1

        chat_col = getattr(self.db, "chat_messages", None)
        if chat_col is not None and hasattr(chat_col, "find"):
            chat_rows = await _collect_async_cursor(chat_col.find(query))
            for msg in chat_rows:
                created = msg.get("created_at")
                if isinstance(created, datetime):
                    k = created.date().isoformat()
                    if k in day_buckets:
                        day_buckets[k]["ai_interactions"] += 1

        daily_activity = [
            DailyActivityPoint(
                date=key,
                label=label,
                uploads=day_buckets[key]["uploads"],
                ai_interactions=day_buckets[key]["ai_interactions"],
            )
            for key, label in day_order
        ]

        # Recent activity logs
        recent_activity: list[ActivityLogOut] = []
        activity_col = getattr(self.db, "activity_logs", None)
        if activity_col is not None and hasattr(activity_col, "find"):
            act_cursor = (
                activity_col.find(query)
                .sort("created_at", -1)
                .limit(8)
            )
            act_rows = await _collect_async_cursor(act_cursor)
            recent_activity = [
                ActivityLogOut(
                    id=str(item["_id"]),
                    workspace_id=item["workspace_id"],
                    category=item["category"],
                    action=item["action"],
                    title=item["title"],
                    description=item.get("description", ""),
                    document_id=item.get("document_id"),
                    document_title=item.get("document_title"),
                    created_at=item["created_at"],
                )
                for item in act_rows
            ]

        # Latest Knowledge Impact Radar summary
        radar_summary: RadarSummaryOut | None = None
        radar_col = getattr(self.db, "radar_scans", None)
        if radar_col is not None and callable(getattr(radar_col, "find_one", None)):
            scan_res = radar_col.find_one(query, sort=[("created_at", -1)])
            latest_scan = await scan_res if inspect.isawaitable(scan_res) else None
            if isinstance(latest_scan, dict) and "_id" in latest_scan:
                signals = latest_scan.get("signals") or []
                radar_summary = RadarSummaryOut(
                    scan_id=str(latest_scan["_id"]),
                    overall_score=int(latest_scan.get("overall_score", 0)),
                    signal_count=len(signals),
                    high_impact_count=sum(
                        1 for s in signals if s.get("severity") == "high"
                    ),
                    connection_count=len(latest_scan.get("connections") or []),
                    scanned_documents=int(latest_scan.get("scanned_documents", 0)),
                    headline=str(latest_scan.get("headline", "")),
                    created_at=latest_scan["created_at"],
                )

        # AI Insights synthesized from actual workspace summaries & topics
        ai_insights: list[str] = []
        for d in all_docs_raw:
            summary = d.get("summary")
            if isinstance(summary, dict):
                points = summary.get("key_points") or []
                if points:
                    ai_insights.append(f"{d['title']}: {points[0]}")
                elif summary.get("overview"):
                    ai_insights.append(f"{d['title']}: {summary['overview']}")
            if len(ai_insights) >= 4:
                break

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
            recently_accessed_documents=recently_accessed_documents,
            recent_activity=recent_activity,
            file_type_breakdown=file_type_breakdown,
            status_breakdown=status_breakdown,
            daily_activity=daily_activity,
            radar_summary=radar_summary,
            ai_insights=ai_insights,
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
