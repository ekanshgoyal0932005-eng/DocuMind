from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.config import Settings, get_settings
from app.db.mongodb import get_db
from app.db.qdrant import QdrantManager, get_qdrant
from app.services.activity_service import ActivityService
from app.services.ai_service import AIService
from app.services.document_service import DocumentService
from app.services.ingestion_service import IngestionService
from app.services.intelligence_service import IntelligenceService
from app.services.radar_service import RadarService
from app.services.rag_service import RagService
from app.services.storage_service import StorageService
from app.services.workspace_service import WorkspaceService


def get_database() -> AsyncIOMotorDatabase:
    return get_db()


def get_storage_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> StorageService:
    return StorageService(settings)


def get_ai_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AIService:
    return AIService(settings)


def get_workspace_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
) -> WorkspaceService:
    return WorkspaceService(db)


def get_activity_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
) -> ActivityService:
    return ActivityService(db)


def get_document_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
    storage: Annotated[StorageService, Depends(get_storage_service)],
    qdrant: Annotated[QdrantManager, Depends(get_qdrant)],
    ai: Annotated[AIService, Depends(get_ai_service)],
) -> DocumentService:
    return DocumentService(db=db, storage=storage, qdrant=qdrant, ai=ai)


def get_ingestion_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
    qdrant: Annotated[QdrantManager, Depends(get_qdrant)],
    ai: Annotated[AIService, Depends(get_ai_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestionService:
    return IngestionService(db=db, qdrant=qdrant, ai=ai, settings=settings)


def get_rag_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
    qdrant: Annotated[QdrantManager, Depends(get_qdrant)],
    ai: Annotated[AIService, Depends(get_ai_service)],
) -> RagService:
    return RagService(db=db, qdrant=qdrant, ai=ai)


def get_intelligence_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
    ai: Annotated[AIService, Depends(get_ai_service)],
) -> IntelligenceService:
    return IntelligenceService(db=db, ai=ai)


def get_radar_service(
    db: Annotated[AsyncIOMotorDatabase, Depends(get_database)],
    ai: Annotated[AIService, Depends(get_ai_service)],
) -> RadarService:
    return RadarService(db=db, ai=ai)
