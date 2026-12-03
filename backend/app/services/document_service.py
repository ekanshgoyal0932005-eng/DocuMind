
from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.qdrant import QdrantManager
from app.models.schemas import (
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    DocumentUpdate,
    PagePreview,
    SearchHit,
    SearchRequest,
    SearchResponse,
)
from app.services.ai_service import AIConfigurationError, AIService
from app.services.storage_service import StorageService
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)

MIME_TYPES = {
    "pdf": "application/pdf",
    "docx": (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document"
    ),
}


class DocumentService:
    """Manages document lifecycle, ownership, search, and cleanup."""

    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        storage: StorageService,
        qdrant: QdrantManager,
        ai: AIService,
    ) -> None:
        self.db = db
        self.storage = storage
        self.qdrant = qdrant
        self.ai = ai
        self.workspaces = WorkspaceService(db)

    async def create_from_upload(
        self,
        *,
        user_id: str,
        workspace_id: str,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> DocumentOut:
        await self.workspaces.require_workspace(user_id, workspace_id)

        file_type = self.storage.validate_upload(
            filename=filename,
            content_type=content_type,
            data=data,
        )

        sha256 = self.storage.compute_sha256(data)
        doc_id = str(uuid.uuid4())

        saved_path = self.storage.save_file(
            workspace_id=workspace_id,
            document_id=doc_id,
            filename=filename,
            data=data,
        )

        now = datetime.now(UTC)
        clean_title = (
            Path(filename.replace("\\", "/").split("/")[-1])
            .stem.replace("_", " ")
            .replace("-", " ")
            .strip()
            or "Untitled document"
        )

        record = {
            "_id": doc_id,
            "user_id": user_id,
            "workspace_id": workspace_id,
            "title": clean_title[:180],
            "original_filename": self.storage.sanitize_filename(filename),
            "file_type": file_type,
            "mime_type": MIME_TYPES[file_type],
            "file_size": len(data),
            "sha256": sha256,
            "storage_path": str(saved_path),
            "page_count": 0,
            "word_count": 0,
            "chunk_count": 0,
            "status": "uploaded",
            "progress": 5,
            "status_message": "Queued for processing",
            "error_message": None,
            "tags": [],
            "ocr_applied": False,
            "summary": None,
            "entities": None,
            "pages_preview": [],
            "created_at": now,
            "updated_at": now,
        }

        try:
            await self.db.documents.insert_one(record)
        except Exception:
            logger.exception("Document database insertion failed.")

            try:
                self.storage.delete_document_files(
                    workspace_id=workspace_id,
                    document_id=doc_id,
                )
            except Exception:
                logger.exception("Failed to clean up uploaded document files.")

            raise

        return self._to_out(record)

    async def list_documents(
        self,
        *,
        user_id: str,
        workspace_id: str,
        search: str | None = None,
        file_type: str | None = None,
        status_filter: str | None = None,
        tag: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> DocumentListOut:
        await self.workspaces.require_workspace(user_id, workspace_id)

        query: dict[str, Any] = {
            "user_id": user_id,
            "workspace_id": workspace_id,
        }

        if file_type:
            query["file_type"] = file_type

        if status_filter:
            query["status"] = status_filter

        if tag:
            query["tags"] = tag

        if search and search.strip():
            escaped = re.escape(search.strip())
            query["$or"] = [
                {"title": {"$regex": escaped, "$options": "i"}},
                {"original_filename": {"$regex": escaped, "$options": "i"}},
                {"tags": {"$regex": escaped, "$options": "i"}},
            ]

        total = await self.db.documents.count_documents(query)

        cursor = (
            self.db.documents.find(query)
            .sort("created_at", -1)
            .skip(offset)
            .limit(limit)
        )

        items = [self._to_out(doc) async for doc in cursor]

        return DocumentListOut(items=items, total=total)

    async def require_document(
        self,
        user_id: str,
        document_id: str,
    ) -> dict[str, Any]:
        doc = await self.db.documents.find_one(
            {
                "_id": document_id,
                "user_id": user_id,
            }
        )

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found or access denied.",
            )

        return doc

    async def get_document_detail(
        self,
        user_id: str,
        document_id: str,
    ) -> DocumentDetailOut:
        doc = await self.require_document(user_id, document_id)

        base = self._to_out(doc)
        pages = [
            PagePreview(**page)
            for page in doc.get("pages_preview", [])
        ]

        return DocumentDetailOut(
            **base.model_dump(),
            pages_preview=pages,
        )

    async def update_document(
        self,
        user_id: str,
        document_id: str,
        data: DocumentUpdate,
    ) -> DocumentOut:
        await self.require_document(user_id, document_id)

        updates: dict[str, Any] = {
            "updated_at": datetime.now(UTC),
        }

        if data.title is not None:
            updates["title"] = data.title.strip()

        if data.tags is not None:
            clean_tags = sorted(
                {
                    tag.strip()
                    for tag in data.tags
                    if tag.strip()
                }
            )
            updates["tags"] = clean_tags[:20]

        await self.db.documents.update_one(
            {
                "_id": document_id,
                "user_id": user_id,
            },
            {"$set": updates},
        )

        updated = await self.require_document(user_id, document_id)

        return self._to_out(updated)

    async def delete_document(
        self,
        user_id: str,
        document_id: str,
    ) -> None:
        doc = await self.require_document(user_id, document_id)
        workspace_id = doc["workspace_id"]

        # Remove vector data first, then physical files and database record.
        await self.qdrant.delete_document_chunks(
            user_id=user_id,
            document_id=document_id,
        )

        self.storage.delete_document_files(
            workspace_id=workspace_id,
            document_id=document_id,
        )

        await self.db.documents.delete_one(
            {
                "_id": document_id,
                "user_id": user_id,
            }
        )

    async def semantic_search(
        self,
        user_id: str,
        req: SearchRequest,
    ) -> SearchResponse:
        await self.workspaces.require_workspace(
            user_id,
            req.workspace_id,
        )

        hits: list[SearchHit] = []

        try:
            vectors = await self.ai.embed_texts([req.query])

            if vectors:
                raw_hits = await self.qdrant.search(
                    user_id=user_id,
                    workspace_id=req.workspace_id,
                    query_vector=vectors[0],
                    document_ids=req.document_ids,
                    file_type=req.file_type,
                    limit=req.limit,
                )

                for hit in raw_hits:
                    hits.append(
                        SearchHit(
                            document_id=str(hit.get("document_id", "")),
                            document_title=str(
                                hit.get("document_title", "Untitled")
                            ),
                            file_type=str(hit.get("file_type", "pdf")),
                            page_number=max(
                                1,
                                int(hit.get("page_number", 1)),
                            ),
                            chunk_index=max(
                                0,
                                int(hit.get("chunk_index", 0)),
                            ),
                            score=round(
                                float(hit.get("score", 0.0)),
                                4,
                            ),
                            snippet=str(hit.get("text", ""))[:420],
                        )
                    )

                if hits:
                    return SearchResponse(
                        query=req.query,
                        hits=hits,
                    )

        except AIConfigurationError:
            logger.info(
                "Semantic search unavailable; using keyword fallback."
            )

        # Keyword fallback uses only ready documents belonging to this user.
        escaped = re.escape(req.query.strip())

        query_filter: dict[str, Any] = {
            "user_id": user_id,
            "workspace_id": req.workspace_id,
            "status": "ready",
        }

        if req.document_ids:
            query_filter["_id"] = {"$in": req.document_ids}

        if req.file_type:
            query_filter["file_type"] = req.file_type

        async for doc in self.db.documents.find(query_filter):
            for page in doc.get("pages_preview", []):
                text = page.get("text", "")

                if not isinstance(text, str) or not text:
                    continue

                match = re.search(
                    escaped,
                    text,
                    re.IGNORECASE,
                )

                if not match:
                    continue

                start = max(0, match.start() - 120)
                end = min(len(text), match.end() + 240)

                hits.append(
                    SearchHit(
                        document_id=str(doc["_id"]),
                        document_title=doc["title"],
                        file_type=doc["file_type"],
                        page_number=max(
                            1,
                            int(page.get("page_number", 1)),
                        ),
                        chunk_index=0,
                        score=0.75,
                        snippet=text[start:end].strip(),
                    )
                )

                if len(hits) >= req.limit:
                    return SearchResponse(
                        query=req.query,
                        hits=hits,
                    )

        return SearchResponse(
            query=req.query,
            hits=hits,
        )

    @staticmethod
    def _to_out(doc: dict[str, Any]) -> DocumentOut:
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
