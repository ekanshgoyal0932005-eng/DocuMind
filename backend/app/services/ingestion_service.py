
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import Settings
from app.db.qdrant import QdrantManager
from app.parsers import create_default_registry
from app.parsers.chunker import chunk_document
from app.services.activity_service import record_activity
from app.services.ai_service import AIConfigurationError, AIService
from app.services.intelligence_service import IntelligenceService

logger = logging.getLogger(__name__)

IN_PROGRESS_STATUSES = [
    "uploaded",
    "parsing",
    "ocr",
    "chunking",
    "embedding",
    "summarizing",
]


async def recover_stale_documents(db: AsyncIOMotorDatabase) -> int:
    """Mark in-progress documents interrupted by a prior server shutdown so they can be reprocessed."""
    result = await db.documents.update_many(
        {"status": {"$in": IN_PROGRESS_STATUSES}},
        {
            "$set": {
                "status": "failed",
                "progress": 0,
                "status_message": "Processing interrupted by server restart. Click Reprocess to retry.",
                "error_message": "Interrupted during server restart.",
                "updated_at": datetime.now(UTC),
            }
        },
    )
    count = int(getattr(result, "modified_count", 0))
    if count:
        logger.warning("Recovered %d interrupted document ingestion job(s) on startup.", count)
    return count


class IngestionService:
    """Executes asynchronous document parsing, OCR, chunking, embedding, and summarization."""

    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        qdrant: QdrantManager,
        ai: AIService,
        settings: Settings,
    ) -> None:
        self.db = db
        self.qdrant = qdrant
        self.ai = ai
        self.settings = settings
        self.registry = create_default_registry(enable_ocr=settings.enable_ocr)
        self.intelligence = IntelligenceService(db=db, ai=ai)

    async def _set_status(
        self,
        document_id: str,
        *,
        status: str,
        progress: int,
        message: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        update_fields: dict[str, Any] = {
            "status": status,
            "progress": max(0, min(100, progress)),
            "status_message": message[:500],
            "updated_at": datetime.now(UTC),
        }
        if extra:
            update_fields.update(extra)

        await self.db.documents.update_one(
            {"_id": document_id},
            {"$set": update_fields},
        )

    async def process_document(self, document_id: str) -> None:
        doc = await self.db.documents.find_one({"_id": document_id})
        if not doc:
            logger.warning("Document %s disappeared before ingestion started.", document_id)
            return

        file_path = Path(doc["storage_path"])
        file_type = doc["file_type"]
        user_id = doc["user_id"]
        workspace_id = doc["workspace_id"]
        title = doc["title"]

        try:
            if not file_path.is_file():
                raise FileNotFoundError("Stored document file is missing.")

            await self._set_status(
                document_id,
                status="parsing",
                progress=15,
                message=f"Extracting text and structure from {file_type.upper()}...",
                extra={"error_message": None},
            )

            # Remove old vectors before reprocessing to avoid stale chunks.
            await self.qdrant.delete_document_chunks(
                user_id=user_id,
                document_id=document_id,
            )

            parser = self.registry.get(file_type)
            parsed = await asyncio.to_thread(parser.parse, file_path)

            if not parsed.pages or not any(page.text.strip() for page in parsed.pages):
                raise ValueError("No extractable text found in the document.")

            if parsed.ocr_applied:
                await self._set_status(
                    document_id,
                    status="ocr",
                    progress=35,
                    message="Completed OCR extraction on scanned pages.",
                )

            pages_preview = [
                {
                    "page_number": page.page_number,
                    "text": page.text[:12000],
                    "ocr_used": page.ocr_used,
                }
                for page in parsed.pages
            ]

            await self._set_status(
                document_id,
                status="chunking",
                progress=50,
                message="Splitting document into citation-anchored chunks...",
                extra={
                    "page_count": parsed.page_count,
                    "word_count": parsed.word_count,
                    "ocr_applied": parsed.ocr_applied,
                    "pages_preview": pages_preview,
                },
            )

            chunks = await asyncio.to_thread(
                chunk_document,
                parsed,
                chunk_size_tokens=self.settings.chunk_size_tokens,
                overlap_tokens=self.settings.chunk_overlap_tokens,
            )

            if not chunks:
                raise ValueError("Document could not be converted into searchable chunks.")

            await self._set_status(
                document_id,
                status="embedding",
                progress=65,
                message=f"Generating semantic embeddings for {len(chunks)} chunks...",
                extra={"chunk_count": len(chunks)},
            )

            try:
                vectors = await self.ai.embed_texts([chunk.text for chunk in chunks])

                if len(vectors) != len(chunks):
                    raise ValueError("Embedding count does not match chunk count.")

                payloads = [
                    {
                        "user_id": user_id,
                        "workspace_id": workspace_id,
                        "document_id": document_id,
                        "document_title": title,
                        "file_type": file_type,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                        "section_title": chunk.section_title,
                        "text": chunk.text,
                        "char_start": chunk.char_start,
                        "char_end": chunk.char_end,
                    }
                    for chunk in chunks
                ]

                await self.qdrant.upsert_chunks(payloads, vectors)

            except AIConfigurationError:
                raise RuntimeError(
                    "AI embedding is not configured. Configure the AI API key and reprocess."
                ) from None
            except Exception:
                logger.exception("Embedding or Qdrant indexing failed for document %s", document_id)
                raise RuntimeError(
                    "Document vector indexing failed. Please reprocess the document."
                ) from None

            await self._set_status(
                document_id,
                status="summarizing",
                progress=90,
                message="Generating automatic document summary...",
            )

            summary_payload = None
            try:
                full_excerpt = "\n\n".join(
                    f"[Page {page.page_number}]\n{page.text}"
                    for page in parsed.pages[:12]
                    if page.text.strip()
                )

                if full_excerpt.strip():
                    summary_payload = await self.intelligence.build_summary_from_text(
                        title=title,
                        text=full_excerpt,
                    )
            except Exception:
                logger.exception("Auto-summarization skipped for document %s", document_id)

            await self._set_status(
                document_id,
                status="ready",
                progress=100,
                message="Ready for AI Q&A and analysis.",
                extra={
                    "chunk_count": len(chunks),
                    "error_message": None,
                    **({"summary": summary_payload} if summary_payload else {}),
                },
            )

            await record_activity(
                self.db,
                user_id=user_id,
                workspace_id=workspace_id,
                category="processing",
                action="document_ready",
                title=f'Indexed "{title}"',
                description=(
                    f"{parsed.page_count} pages • {len(chunks)} chunks"
                    + (" • OCR applied" if parsed.ocr_applied else "")
                ),
                document_id=document_id,
                document_title=title,
            )

        except Exception as exc:
            logger.exception("Ingestion failed for document %s", document_id)

            await self._set_status(
                document_id,
                status="failed",
                progress=0,
                message="Document processing failed. Please reprocess it.",
                extra={
                    "error_message": str(exc)[:500],
                },
            )

            await record_activity(
                self.db,
                user_id=user_id,
                workspace_id=workspace_id,
                category="processing",
                action="document_failed",
                title=f'Processing failed for "{title}"',
                description=str(exc)[:200],
                document_id=document_id,
                document_title=title,
            )


