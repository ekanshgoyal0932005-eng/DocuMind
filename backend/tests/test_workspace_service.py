
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.models.schemas import WorkspaceCreate, WorkspaceUpdate
from app.services.workspace_service import (
    WorkspaceService,
    _doc_to_out,
    _slugify,
)


class AsyncCursor:
    def __init__(self, items: list[dict]) -> None:
        self.items = items

    def sort(self, *args, **kwargs):
        return self

    def limit(self, count: int):
        self.items = self.items[:count]
        return self

    def __aiter__(self):
        async def iterate():
            for item in self.items:
                yield item

        return iterate()


class AggregationResult:
    def __init__(self, items: list[dict]) -> None:
        self.items = items

    async def to_list(self, length=None):
        return self.items[:length] if length else self.items


def make_workspace(
    workspace_id="workspace-1",
    user_id="user-1",
    is_default=False,
):
    now = datetime.now(UTC)
    return {
        "_id": workspace_id,
        "user_id": user_id,
        "name": "Test Workspace",
        "slug": "test-workspace-123abc",
        "description": "A test workspace",
        "is_default": is_default,
        "created_at": now,
        "updated_at": now,
    }


def make_document(
    document_id="document-1",
    user_id="user-1",
    workspace_id="workspace-1",
):
    now = datetime.now(UTC)
    return {
        "_id": document_id,
        "user_id": user_id,
        "workspace_id": workspace_id,
        "title": "Test Document",
        "original_filename": "test.pdf",
        "file_type": "pdf",
        "mime_type": "application/pdf",
        "file_size": 1024,
        "sha256": "a" * 64,
        "page_count": 5,
        "word_count": 100,
        "chunk_count": 3,
        "status": "ready",
        "progress": 100,
        "status_message": "Completed",
        "error_message": None,
        "tags": ["test"],
        "ocr_applied": False,
        "summary": None,
        "entities": None,
        "created_at": now,
        "updated_at": now,
    }


@pytest.fixture
def db():
    database = MagicMock()
    database.workspaces.find_one = AsyncMock()
    database.workspaces.insert_one = AsyncMock()
    database.workspaces.update_one = AsyncMock()
    database.workspaces.find = MagicMock()
    database.documents.count_documents = AsyncMock()
    database.documents.find = MagicMock()
    database.documents.aggregate = MagicMock()
    database.chat_messages.count_documents = AsyncMock()
    return database


@pytest.fixture
def service(db):
    return WorkspaceService(db)


def test_slugify_generates_valid_unique_slug():
    first = _slugify("My Test Workspace!")
    second = _slugify("My Test Workspace!")

    assert first.startswith("my-test-workspace-")
    assert len(first.rsplit("-", 1)[-1]) == 6
    assert first != second


def test_slugify_uses_fallback_for_non_ascii_name():
    assert _slugify("你好").startswith("workspace-")


def test_doc_to_out_maps_document_fields():
    result = _doc_to_out(make_document())

    assert result.id == "document-1"
    assert result.title == "Test Document"
    assert result.page_count == 5
    assert result.tags == ["test"]
    assert result.summary is None


def test_doc_to_out_uses_defaults_for_optional_fields():
    document = make_document()
    for field in (
        "page_count",
        "word_count",
        "chunk_count",
        "progress",
        "status_message",
        "tags",
        "ocr_applied",
    ):
        document.pop(field)

    result = _doc_to_out(document)

    assert result.page_count == 0
    assert result.word_count == 0
    assert result.chunk_count == 0
    assert result.progress == 0
    assert result.status_message == ""
    assert result.tags == []
    assert result.ocr_applied is False


@pytest.mark.asyncio
async def test_get_or_create_default_returns_existing_workspace(
    service, db
):
    db.workspaces.find_one.return_value = make_workspace(is_default=True)
    db.documents.count_documents.return_value = 4

    result = await service.get_or_create_default("user-1")

    assert result.id == "workspace-1"
    assert result.document_count == 4
    db.workspaces.insert_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_or_create_default_creates_workspace(service, db):
    db.workspaces.find_one.return_value = None

    result = await service.get_or_create_default("user-1")

    assert result.user_id == "user-1"
    assert result.name == "Personal Workspace"
    assert result.is_default is True
    assert result.document_count == 0
    db.workspaces.insert_one.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_or_create_default_handles_duplicate_key_race(
    service, db
):
    workspace = make_workspace(is_default=True)
    db.workspaces.find_one.side_effect = [None, workspace]
    db.workspaces.insert_one.side_effect = DuplicateKeyError("duplicate")
    db.documents.count_documents.return_value = 2

    result = await service.get_or_create_default("user-1")

    assert result.id == "workspace-1"
    assert result.document_count == 2
    assert db.workspaces.find_one.await_count == 2


@pytest.mark.asyncio
async def test_get_or_create_default_reraises_unresolved_duplicate(
    service, db
):
    db.workspaces.find_one.side_effect = [None, None]
    db.workspaces.insert_one.side_effect = DuplicateKeyError("duplicate")

    with pytest.raises(DuplicateKeyError):
        await service.get_or_create_default("user-1")


@pytest.mark.asyncio
async def test_list_workspaces_returns_workspaces_with_counts(
    service, db
):
    first = make_workspace(workspace_id="workspace-1")
    second = make_workspace(workspace_id="workspace-2")

    service.get_or_create_default = AsyncMock()
    db.workspaces.find.return_value = AsyncCursor([first, second])
    db.documents.count_documents.side_effect = [3, 7]

    result = await service.list_workspaces("user-1")

    assert len(result) == 2
    assert result[0].document_count == 3
    assert result[1].document_count == 7
    service.get_or_create_default.assert_awaited_once_with("user-1")


@pytest.mark.asyncio
async def test_create_workspace_strips_input_and_saves(service, db):
    data = WorkspaceCreate.model_construct(
        name="  Research Workspace  ",
        description="  My research files  ",
    )

    result = await service.create_workspace("user-1", data)

    assert result.name == "Research Workspace"
    assert result.description == "My research files"
    assert result.is_default is False
    assert result.document_count == 0

    payload = db.workspaces.insert_one.await_args.args[0]
    assert payload["user_id"] == "user-1"
    assert payload["name"] == "Research Workspace"


@pytest.mark.asyncio
async def test_require_workspace_returns_workspace(service, db):
    workspace = make_workspace()
    db.workspaces.find_one.return_value = workspace

    result = await service.require_workspace("user-1", "workspace-1")

    assert result == workspace
    db.workspaces.find_one.assert_awaited_once_with(
        {"_id": "workspace-1", "user_id": "user-1"}
    )


@pytest.mark.asyncio
async def test_require_workspace_rejects_missing_workspace(service, db):
    db.workspaces.find_one.return_value = None

    with pytest.raises(HTTPException) as exc:
        await service.require_workspace("user-1", "missing")

    assert exc.value.status_code == 404
    assert "not found" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_update_workspace_updates_name_and_description(
    service, db
):
    original = make_workspace()
    updated = {
        **original,
        "name": "Updated Workspace",
        "description": "Updated description",
    }
    db.workspaces.find_one.side_effect = [original, updated]
    db.documents.count_documents.return_value = 5

    data = WorkspaceUpdate.model_construct(
        name="  Updated Workspace  ",
        description="  Updated description  ",
    )

    result = await service.update_workspace(
        "user-1", "workspace-1", data
    )

    assert result.name == "Updated Workspace"
    assert result.description == "Updated description"
    assert result.document_count == 5

    update = db.workspaces.update_one.await_args.args[1]["$set"]
    assert update["name"] == "Updated Workspace"
    assert update["description"] == "Updated description"
    assert "updated_at" in update


@pytest.mark.asyncio
async def test_update_workspace_with_no_optional_changes(service, db):
    workspace = make_workspace()
    db.workspaces.find_one.side_effect = [workspace, workspace]
    db.documents.count_documents.return_value = 0

    data = WorkspaceUpdate.model_construct(
        name=None,
        description=None,
    )

    result = await service.update_workspace(
        "user-1", "workspace-1", data
    )

    assert result.id == "workspace-1"
    update = db.workspaces.update_one.await_args.args[1]["$set"]
    assert list(update.keys()) == ["updated_at"]


@pytest.mark.asyncio
async def test_update_workspace_rejects_missing_workspace(service, db):
    db.workspaces.find_one.return_value = None
    data = WorkspaceUpdate.model_construct(
        name="Updated",
        description=None,
    )

    with pytest.raises(HTTPException) as exc:
        await service.update_workspace("user-1", "missing", data)

    assert exc.value.status_code == 404
    db.workspaces.update_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_dashboard_stats_returns_aggregated_metrics(
    service, db
):
    db.workspaces.find_one.return_value = make_workspace()
    db.documents.aggregate.return_value = AggregationResult(
        [
            {
                "total_documents": 10,
                "ready_documents": 6,
                "failed_documents": 1,
                "total_pages": 50,
                "total_storage_bytes": 20480,
                "total_summaries": 4,
            }
        ]
    )
    db.chat_messages.count_documents.return_value = 12
    db.documents.find.return_value = AsyncCursor([make_document()])

    result = await service.get_dashboard_stats(
        "user-1", "workspace-1"
    )

    assert result.total_documents == 10
    assert result.ready_documents == 6
    assert result.failed_documents == 1
    assert result.processing_documents == 3
    assert result.total_pages == 50
    assert result.total_storage_bytes == 20480
    assert result.total_chat_messages == 12
    assert result.total_summaries == 4
    assert len(result.recent_documents) == 1
    assert result.recent_documents[0].id == "document-1"


@pytest.mark.asyncio
async def test_dashboard_stats_handles_empty_aggregation(service, db):
    db.workspaces.find_one.return_value = make_workspace()
    db.documents.aggregate.return_value = AggregationResult([])
    db.chat_messages.count_documents.return_value = 0
    db.documents.find.return_value = AsyncCursor([])

    result = await service.get_dashboard_stats(
        "user-1", "workspace-1"
    )

    assert result.total_documents == 0
    assert result.ready_documents == 0
    assert result.processing_documents == 0
    assert result.failed_documents == 0
    assert result.total_pages == 0
    assert result.total_storage_bytes == 0
    assert result.total_chat_messages == 0
    assert result.total_summaries == 0
    assert result.recent_documents == []


@pytest.mark.asyncio
async def test_dashboard_stats_clamps_processing_documents_to_zero(
    service, db
):
    db.workspaces.find_one.return_value = make_workspace()
    db.documents.aggregate.return_value = AggregationResult(
        [
            {
                "total_documents": 2,
                "ready_documents": 3,
                "failed_documents": 1,
                "total_pages": 0,
                "total_storage_bytes": 0,
                "total_summaries": 0,
            }
        ]
    )
    db.chat_messages.count_documents.return_value = 0
    db.documents.find.return_value = AsyncCursor([])

    result = await service.get_dashboard_stats(
        "user-1", "workspace-1"
    )

    assert result.processing_documents == 0


@pytest.mark.asyncio
async def test_dashboard_stats_rejects_inaccessible_workspace(
    service, db
):
    db.workspaces.find_one.return_value = None

    with pytest.raises(HTTPException) as exc:
        await service.get_dashboard_stats("user-1", "missing")

    assert exc.value.status_code == 404
    db.documents.aggregate.assert_not_called()
