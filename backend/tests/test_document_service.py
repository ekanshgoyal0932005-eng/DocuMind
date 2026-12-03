
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.services.ai_service import AIConfigurationError
from app.services.document_service import DocumentService


class FakeCursor:
    def __init__(self, items):
        self.items = list(items)

    def sort(self, field, direction):
        self.items.sort(
            key=lambda item: item.get(field),
            reverse=direction < 0,
        )
        return self

    def skip(self, count):
        self.items = self.items[count:]
        return self

    def limit(self, count):
        self.items = self.items[:count]
        return self

    def __aiter__(self):
        self._iterator = iter(self.items)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration from None


class FakeCollection:
    def __init__(self, documents=None):
        self.items = list(documents or [])
        self.last_query = None
        self.insert_error = None

    @staticmethod
    def _matches(document, query):
        for key, value in query.items():
            if key == "$or":
                if not any(
                    FakeCollection._matches(document, condition)
                    for condition in value
                ):
                    return False
                continue

            actual = document.get(key)

            if isinstance(value, dict):
                if "$in" in value:
                    if actual not in value["$in"]:
                        return False
                elif "$regex" in value:
                    pattern = value["$regex"]
                    flags = (
                        re.IGNORECASE
                        if value.get("$options") == "i"
                        else 0
                    )
                    values = actual if isinstance(actual, list) else [actual]
                    if not any(
                        isinstance(item, str)
                        and re.search(pattern, item, flags)
                        for item in values
                    ):
                        return False
                else:
                    return False
            elif isinstance(actual, list):
                if value not in actual:
                    return False
            elif actual != value:
                return False

        return True

    async def insert_one(self, document):
        if self.insert_error:
            raise self.insert_error
        self.items.append(dict(document))
        return SimpleNamespace(inserted_id=document["_id"])

    async def count_documents(self, query):
        self.last_query = query
        return sum(self._matches(item, query) for item in self.items)

    def find(self, query):
        self.last_query = query
        return FakeCursor(
            [
                item
                for item in self.items
                if self._matches(item, query)
            ]
        )

    async def find_one(self, query):
        self.last_query = query
        return next(
            (
                item
                for item in self.items
                if self._matches(item, query)
            ),
            None,
        )

    async def update_one(self, query, update):
        document = await self.find_one(query)
        if document:
            document.update(update.get("$set", {}))
            return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    async def delete_one(self, query):
        document = await self.find_one(query)
        if document:
            self.items.remove(document)
            return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class FakeStorage:
    def __init__(self):
        self.deleted = []
        self.saved = []
        self.validated_type = "pdf"
        self.delete_error = None

    def validate_upload(self, **kwargs):
        return self.validated_type

    @staticmethod
    def compute_sha256(data):
        return hashlib.sha256(data).hexdigest()

    def save_file(self, **kwargs):
        self.saved.append(kwargs)
        return Path("uploads") / kwargs["document_id"] / kwargs["filename"]

    @staticmethod
    def sanitize_filename(filename):
        return Path(filename.replace("\\", "/")).name

    def delete_document_files(self, **kwargs):
        if self.delete_error:
            raise self.delete_error
        self.deleted.append(kwargs)


class FakeQdrant:
    def __init__(self):
        self.deleted = []
        self.search_results = []
        self.delete_error = None

    async def delete_document_chunks(self, **kwargs):
        if self.delete_error:
            raise self.delete_error
        self.deleted.append(kwargs)

    async def search(self, **kwargs):
        return self.search_results


class FakeAI:
    def __init__(self):
        self.vectors = [[0.1, 0.2, 0.3]]
        self.embed_error = None

    async def embed_texts(self, texts):
        if self.embed_error:
            raise self.embed_error
        return self.vectors


def make_document(**overrides):
    now = datetime.now(UTC)
    document = {
        "_id": "doc-1",
        "user_id": "user-1",
        "workspace_id": "workspace-1",
        "title": "Sample Document",
        "original_filename": "sample.pdf",
        "file_type": "pdf",
        "mime_type": "application/pdf",
        "file_size": 100,
        "sha256": "abc123",
        "storage_path": "uploads/doc-1/sample.pdf",
        "page_count": 2,
        "word_count": 50,
        "chunk_count": 3,
        "status": "ready",
        "progress": 100,
        "status_message": "Completed",
        "error_message": None,
        "tags": ["work"],
        "ocr_applied": False,
        "summary": None,
        "entities": None,
        "pages_preview": [
            {"page_number": 1, "text": "This is sample page one."},
            {"page_number": 2, "text": "This is sample page two."},
        ],
        "created_at": now,
        "updated_at": now,
    }
    document.update(overrides)
    return document


def make_service(documents=None):
    db = SimpleNamespace(documents=FakeCollection(documents))
    storage = FakeStorage()
    qdrant = FakeQdrant()
    ai = FakeAI()

    service = DocumentService(db, storage, qdrant, ai)
    service.workspaces.require_workspace = AsyncMock()

    return service, db, storage, qdrant, ai


@pytest.mark.asyncio
async def test_create_from_upload_saves_document():
    service, db, storage, _, _ = make_service()

    result = await service.create_from_upload(
        user_id="user-1",
        workspace_id="workspace-1",
        filename="My_Report.pdf",
        content_type="application/pdf",
        data=b"pdf-content",
    )

    assert result.title == "My Report"
    assert result.file_type == "pdf"
    assert result.mime_type == "application/pdf"
    assert result.file_size == len(b"pdf-content")
    assert result.status == "uploaded"
    assert result.progress == 5
    assert result.tags == []
    assert len(db.documents.items) == 1
    assert len(storage.saved) == 1
    service.workspaces.require_workspace.assert_awaited_once_with(
        "user-1",
        "workspace-1",
    )


@pytest.mark.asyncio
async def test_create_from_upload_uses_untitled_for_empty_stem():
    service, db, _, _, _ = make_service()

    result = await service.create_from_upload(
        user_id="user-1",
        workspace_id="workspace-1",
        filename="   ",
        content_type="application/pdf",
        data=b"content",
    )

    assert result.title == "Untitled document"
    assert len(db.documents.items) == 1


@pytest.mark.asyncio
async def test_create_from_upload_supports_docx():
    service, _, _, _, _ = make_service()
    service.storage.validated_type = "docx"

    result = await service.create_from_upload(
        user_id="user-1",
        workspace_id="workspace-1",
        filename="report.docx",
        content_type=None,
        data=b"docx-content",
    )

    assert result.file_type == "docx"
    assert result.mime_type.startswith(
        "application/vnd.openxmlformats-officedocument"
    )


@pytest.mark.asyncio
async def test_create_from_upload_cleans_files_when_insert_fails():
    service, db, storage, _, _ = make_service()
    db.documents.insert_error = RuntimeError("database unavailable")

    with pytest.raises(RuntimeError, match="database unavailable"):
        await service.create_from_upload(
            user_id="user-1",
            workspace_id="workspace-1",
            filename="report.pdf",
            content_type="application/pdf",
            data=b"content",
        )

    assert len(storage.saved) == 1
    assert len(storage.deleted) == 1
    assert db.documents.items == []


@pytest.mark.asyncio
async def test_create_from_upload_preserves_original_error_if_cleanup_fails():
    service, db, storage, _, _ = make_service()
    db.documents.insert_error = RuntimeError("insert failed")
    storage.delete_error = OSError("cleanup failed")

    with pytest.raises(RuntimeError, match="insert failed"):
        await service.create_from_upload(
            user_id="user-1",
            workspace_id="workspace-1",
            filename="report.pdf",
            content_type=None,
            data=b"content",
        )


@pytest.mark.asyncio
async def test_list_documents_returns_matching_documents():
    first = make_document()
    second = make_document(
        _id="doc-2",
        title="Another Document",
        created_at=datetime(2025, 1, 1, tzinfo=UTC),
    )
    service, _, _, _, _ = make_service([first, second])

    result = await service.list_documents(
        user_id="user-1",
        workspace_id="workspace-1",
    )

    assert result.total == 2
    assert len(result.items) == 2
    assert result.items[0].id == "doc-1"


@pytest.mark.asyncio
async def test_list_documents_applies_all_filters():
    service, db, _, _, _ = make_service([make_document()])

    result = await service.list_documents(
        user_id="user-1",
        workspace_id="workspace-1",
        search="Sample",
        file_type="pdf",
        status_filter="ready",
        tag="work",
        limit=10,
        offset=0,
    )

    assert result.total == 1
    query = db.documents.last_query
    assert query["file_type"] == "pdf"
    assert query["status"] == "ready"
    assert query["tags"] == "work"
    assert "$or" in query


@pytest.mark.asyncio
async def test_list_documents_escapes_search_regex():
    service, db, _, _, _ = make_service([make_document()])

    await service.list_documents(
        user_id="user-1",
        workspace_id="workspace-1",
        search="Sample.*",
    )

    regex = db.documents.last_query["$or"][0]["title"]["$regex"]
    assert regex == re.escape("Sample.*")


@pytest.mark.asyncio
async def test_list_documents_ignores_blank_search():
    service, db, _, _, _ = make_service([make_document()])

    await service.list_documents(
        user_id="user-1",
        workspace_id="workspace-1",
        search="   ",
    )

    assert "$or" not in db.documents.last_query


@pytest.mark.asyncio
async def test_list_documents_applies_pagination():
    documents = [
        make_document(
            _id=f"doc-{index}",
            created_at=datetime(2025, 1, index, tzinfo=UTC),
        )
        for index in range(1, 5)
    ]
    service, _, _, _, _ = make_service(documents)

    result = await service.list_documents(
        user_id="user-1",
        workspace_id="workspace-1",
        limit=2,
        offset=1,
    )

    assert result.total == 4
    assert len(result.items) == 2


@pytest.mark.asyncio
async def test_require_document_returns_owned_document():
    service, _, _, _, _ = make_service([make_document()])

    result = await service.require_document("user-1", "doc-1")

    assert result["_id"] == "doc-1"


@pytest.mark.asyncio
async def test_require_document_rejects_missing_document():
    service, _, _, _, _ = make_service()

    with pytest.raises(HTTPException) as exc:
        await service.require_document("user-1", "missing")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_require_document_rejects_other_users_document():
    service, _, _, _, _ = make_service(
        [make_document(user_id="another-user")]
    )

    with pytest.raises(HTTPException) as exc:
        await service.require_document("user-1", "doc-1")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_get_document_detail_includes_page_previews():
    service, _, _, _, _ = make_service([make_document()])

    result = await service.get_document_detail("user-1", "doc-1")

    assert result.id == "doc-1"
    assert len(result.pages_preview) == 2
    assert result.pages_preview[0].page_number == 1


@pytest.mark.asyncio
async def test_get_document_detail_handles_missing_previews():
    service, _, _, _, _ = make_service(
        [make_document(pages_preview=[])]
    )

    result = await service.get_document_detail("user-1", "doc-1")

    assert result.pages_preview == []


@pytest.mark.asyncio
async def test_update_document_changes_title_and_tags():
    service, _, _, _, _ = make_service([make_document()])

    result = await service.update_document(
        "user-1",
        "doc-1",
        SimpleNamespace(
            title="  Updated title  ",
            tags=[" beta ", "", "alpha", "alpha"],
        ),
    )

    assert result.title == "Updated title"
    assert result.tags == ["alpha", "beta"]


@pytest.mark.asyncio
async def test_update_document_limits_tags_to_twenty():
    service, _, _, _, _ = make_service([make_document()])
    tags = [f"tag-{index:02}" for index in range(25)]

    result = await service.update_document(
        "user-1",
        "doc-1",
        SimpleNamespace(title=None, tags=tags),
    )

    assert len(result.tags) == 20


@pytest.mark.asyncio
async def test_update_document_can_clear_tags():
    service, _, _, _, _ = make_service([make_document()])

    result = await service.update_document(
        "user-1",
        "doc-1",
        SimpleNamespace(title=None, tags=[" ", ""]),
    )

    assert result.tags == []


@pytest.mark.asyncio
async def test_update_document_rejects_missing_document():
    service, _, _, _, _ = make_service()

    with pytest.raises(HTTPException) as exc:
        await service.update_document(
            "user-1",
            "missing",
            SimpleNamespace(title="New title", tags=None),
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_delete_document_removes_vectors_files_and_record():
    service, db, storage, qdrant, _ = make_service([make_document()])

    await service.delete_document("user-1", "doc-1")

    assert len(qdrant.deleted) == 1
    assert len(storage.deleted) == 1
    assert db.documents.items == []


@pytest.mark.asyncio
async def test_delete_document_stops_if_vector_deletion_fails():
    service, db, storage, qdrant, _ = make_service([make_document()])
    qdrant.delete_error = RuntimeError("Qdrant unavailable")

    with pytest.raises(RuntimeError, match="Qdrant unavailable"):
        await service.delete_document("user-1", "doc-1")

    assert storage.deleted == []
    assert len(db.documents.items) == 1


@pytest.mark.asyncio
async def test_delete_document_stops_if_file_deletion_fails():
    service, db, storage, qdrant, _ = make_service([make_document()])
    storage.delete_error = OSError("Storage unavailable")

    with pytest.raises(OSError, match="Storage unavailable"):
        await service.delete_document("user-1", "doc-1")

    assert len(qdrant.deleted) == 1
    assert len(db.documents.items) == 1


@pytest.mark.asyncio
async def test_delete_document_rejects_missing_document():
    service, _, _, qdrant, _ = make_service()

    with pytest.raises(HTTPException) as exc:
        await service.delete_document("user-1", "missing")

    assert exc.value.status_code == 404
    assert qdrant.deleted == []


@pytest.mark.asyncio
async def test_semantic_search_returns_vector_results():
    service, _, _, qdrant, ai = make_service()
    qdrant.search_results = [
        {
            "document_id": "doc-1",
            "document_title": "Sample",
            "file_type": "pdf",
            "page_number": 0,
            "chunk_index": -1,
            "score": 0.876543,
            "text": "Relevant content",
        }
    ]

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert len(result.hits) == 1
    assert result.hits[0].page_number == 1
    assert result.hits[0].chunk_index == 0
    assert result.hits[0].score == 0.8765
    assert result.hits[0].snippet == "Relevant content"
    assert ai.vectors


@pytest.mark.asyncio
async def test_semantic_search_truncates_long_snippets():
    service, _, _, qdrant, _ = make_service()
    qdrant.search_results = [
        {
            "document_id": "doc-1",
            "document_title": "Sample",
            "file_type": "pdf",
            "page_number": 1,
            "chunk_index": 0,
            "score": 0.9,
            "text": "x" * 500,
        }
    ]

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert len(result.hits[0].snippet) == 420


@pytest.mark.asyncio
async def test_semantic_search_uses_keyword_fallback_when_no_vectors():
    service, _, _, _, ai = make_service()
    ai.vectors = []

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert result.hits == []


@pytest.mark.asyncio
async def test_semantic_search_uses_keyword_fallback_on_ai_configuration_error():
    service, _, _, _, ai = make_service()
    ai.embed_error = AIConfigurationError("AI unavailable")

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert result.hits == []


@pytest.mark.asyncio
async def test_semantic_search_keyword_fallback_finds_matching_page():
    service, _, _, _, ai = make_service()
    ai.vectors = []
    service.db.documents.items = [
        make_document(
            pages_preview=[
                {
                    "page_number": 2,
                    "text": "The important keyword appears here.",
                }
            ]
        )
    ]

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="KEYWORD",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert len(result.hits) == 1
    assert result.hits[0].page_number == 2
    assert result.hits[0].score == 0.75
    assert "keyword" in result.hits[0].snippet.lower()


@pytest.mark.asyncio
async def test_semantic_search_keyword_fallback_ignores_invalid_page_text():
    service, _, _, _, ai = make_service()
    ai.vectors = []
    service.db.documents.items = [
        make_document(
            pages_preview=[
                {"page_number": 1, "text": None},
                {"page_number": 2, "text": ""},
                {"page_number": 3, "text": 123},
            ]
        )
    ]

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=10,
        ),
    )

    assert result.hits == []


@pytest.mark.asyncio
async def test_semantic_search_keyword_fallback_applies_document_filters():
    service, db, _, _, ai = make_service()
    ai.vectors = []

    await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=["doc-1"],
            file_type="pdf",
            limit=10,
        ),
    )

    query = db.documents.last_query
    assert query["user_id"] == "user-1"
    assert query["workspace_id"] == "workspace-1"
    assert query["status"] == "ready"
    assert query["_id"] == {"$in": ["doc-1"]}
    assert query["file_type"] == "pdf"


@pytest.mark.asyncio
async def test_semantic_search_keyword_fallback_respects_limit():
    service, _, _, _, ai = make_service()
    ai.vectors = []
    service.db.documents.items = [
        make_document(
            pages_preview=[
                {"page_number": 1, "text": "sample text"},
                {"page_number": 2, "text": "more sample text"},
            ]
        )
    ]

    result = await service.semantic_search(
        "user-1",
        SimpleNamespace(
            workspace_id="workspace-1",
            query="sample",
            document_ids=None,
            file_type=None,
            limit=1,
        ),
    )

    assert len(result.hits) == 1


def test_to_out_uses_defaults_for_optional_fields():
    document = make_document()
    for key in (
        "page_count",
        "word_count",
        "chunk_count",
        "progress",
        "status_message",
        "tags",
        "ocr_applied",
        "summary",
        "entities",
        "error_message",
    ):
        document.pop(key)

    result = DocumentService._to_out(document)

    assert result.page_count == 0
    assert result.word_count == 0
    assert result.chunk_count == 0
    assert result.progress == 0
    assert result.status_message == ""
    assert result.tags == []
    assert result.ocr_applied is False
