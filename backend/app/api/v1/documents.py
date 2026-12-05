
from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse

from app.api.deps import get_document_service, get_ingestion_service
from app.core.config import get_settings
from app.core.rate_limit import require_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.models.schemas import (
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    DocumentUpdate,
    SearchRequest,
    SearchResponse,
)
from app.services.document_service import DocumentService
from app.services.ingestion_service import IngestionService

router = APIRouter()

UPLOAD_READ_CHUNK_SIZE = 1024 * 1024


async def _read_upload_limited(file: UploadFile) -> bytes:
    """Read an upload without exceeding the configured memory limit."""

    max_size = get_settings().max_upload_size_bytes
    data = bytearray()

    while True:
        remaining = max_size + 1 - len(data)
        chunk = await file.read(min(UPLOAD_READ_CHUNK_SIZE, remaining))

        if not chunk:
            break

        data.extend(chunk)

        if len(data) > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=(
                    "Uploaded file exceeds the maximum allowed size "
                    f"of {get_settings().max_upload_size_mb} MB."
                ),
            )

    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    return bytes(data)


@router.post(
    "/upload",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_rate_limit("document_upload"))],
)
async def upload_document(
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    ingestion: Annotated[IngestionService, Depends(get_ingestion_service)],
    workspace_id: str = Form(..., min_length=1, max_length=64),
    file: UploadFile = File(...),
) -> DocumentOut:
    try:
        data = await _read_upload_limited(file)

        doc = await service.create_from_upload(
            user_id=user.user_id,
            workspace_id=workspace_id,
            filename=file.filename or "document.pdf",
            content_type=file.content_type,
            data=data,
        )

        background_tasks.add_task(
            ingestion.process_document,
            doc.id,
        )

        return doc

    finally:
        await file.close()


@router.get("", response_model=DocumentListOut)
async def list_documents(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    workspace_id: str = Query(..., min_length=1, max_length=64),
    q: str | None = Query(default=None, max_length=500),
    file_type: str | None = Query(default=None, max_length=20),
    status_filter: str | None = Query(
        default=None,
        alias="status",
        max_length=30,
    ),
    tag: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DocumentListOut:
    return await service.list_documents(
        user_id=user.user_id,
        workspace_id=workspace_id,
        search=q,
        file_type=file_type,
        status_filter=status_filter,
        tag=tag,
        limit=limit,
        offset=offset,
    )


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentDetailOut:
    return await service.get_document_detail(
        user.user_id,
        document_id,
    )


@router.get("/{document_id}/file")
async def download_document_file(
    document_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> FileResponse:
    doc = await service.require_document(
        user.user_id,
        document_id,
    )

    path = Path(doc["storage_path"])

    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored file not found.",
        )

    return FileResponse(
        path=path,
        media_type=doc["mime_type"],
        filename=doc["original_filename"],
        content_disposition_type="inline",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/{document_id}", response_model=DocumentOut)
async def update_document(
    document_id: str,
    payload: DocumentUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentOut:
    return await service.update_document(
        user.user_id,
        document_id,
        payload,
    )


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    ingestion: Annotated[IngestionService, Depends(get_ingestion_service)],
) -> DocumentOut:
    doc = await service.require_document(
        user.user_id,
        document_id,
    )

    background_tasks.add_task(
        ingestion.process_document,
        str(doc["_id"]),
    )

    return service._to_out(doc)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> None:
    await service.delete_document(
        user.user_id,
        document_id,
    )


@router.post("/search", response_model=SearchResponse)
async def search_documents(
    payload: SearchRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> SearchResponse:
    return await service.semantic_search(
        user.user_id,
        payload,
    )
