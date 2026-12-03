
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.ai_service import AIConfigurationError
from app.services.ingestion_service import IngestionService


def make_parsed(
    *,
    pages=None,
    page_count=1,
    word_count=10,
    ocr_applied=False,
):
    if pages is None:
        pages = [
            SimpleNamespace(
                page_number=1,
                text="This is sample document text.",
                ocr_used=False,
            )
        ]

    return SimpleNamespace(
        pages=pages,
        page_count=page_count,
        word_count=word_count,
        ocr_applied=ocr_applied,
    )


def make_chunks():
    return [
        SimpleNamespace(
            text="Sample chunk one",
            page_number=1,
            chunk_index=0,
            section_title="Introduction",
            char_start=0,
            char_end=17,
        ),
        SimpleNamespace(
            text="Sample chunk two",
            page_number=1,
            chunk_index=1,
            section_title="Introduction",
            char_start=18,
            char_end=35,
        ),
    ]


def make_service(monkeypatch, tmp_path, *, parsed=None, chunks=None):
    file_path = tmp_path / "sample.pdf"
    file_path.write_bytes(b"%PDF-1.4 test")

    document = {
        "_id": "doc-123",
        "storage_path": str(file_path),
        "file_type": "pdf",
        "user_id": "user-123",
        "workspace_id": "workspace-123",
        "title": "Sample Document",
    }

    db = SimpleNamespace(
        documents=SimpleNamespace(
            find_one=AsyncMock(return_value=document),
            update_one=AsyncMock(),
        )
    )

    qdrant = SimpleNamespace(
        delete_document_chunks=AsyncMock(),
        upsert_chunks=AsyncMock(),
    )

    ai = SimpleNamespace(
        embed_texts=AsyncMock(
            return_value=[[0.1, 0.2], [0.3, 0.4]]
        )
    )

    settings = SimpleNamespace(
        enable_ocr=True,
        chunk_size_tokens=500,
        chunk_overlap_tokens=50,
    )

    parser = MagicMock()
    parser.parse.return_value = parsed or make_parsed()

    registry = MagicMock()
    registry.get.return_value = parser

    monkeypatch.setattr(
        "app.services.ingestion_service.create_default_registry",
        lambda **kwargs: registry,
    )

    monkeypatch.setattr(
        "app.services.ingestion_service.chunk_document",
        lambda *args, **kwargs: chunks if chunks is not None else make_chunks(),
    )

    service = IngestionService(
        db=db,
        qdrant=qdrant,
        ai=ai,
        settings=settings,
    )

    service.intelligence.build_summary_from_text = AsyncMock(
        return_value={"summary": "Sample summary"}
    )

    return service, db, qdrant, ai, parser, document


@pytest.mark.asyncio
async def test_set_status_clamps_progress_and_truncates_message(
    monkeypatch, tmp_path
):
    service, db, *_ = make_service(monkeypatch, tmp_path)

    await service._set_status(
        "doc-123",
        status="processing",
        progress=150,
        message="x" * 600,
    )

    update = db.documents.update_one.await_args
    assert update.args[0] == {"_id": "doc-123"}

    fields = update.args[1]["$set"]
    assert fields["progress"] == 100
    assert len(fields["status_message"]) == 500
    assert fields["status"] == "processing"
    assert "updated_at" in fields


@pytest.mark.asyncio
async def test_set_status_clamps_negative_progress(monkeypatch, tmp_path):
    service, db, *_ = make_service(monkeypatch, tmp_path)

    await service._set_status(
        "doc-123",
        status="failed",
        progress=-10,
        message="Failed",
        extra={"error_message": "Some error"},
    )

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["progress"] == 0
    assert fields["error_message"] == "Some error"


@pytest.mark.asyncio
async def test_process_document_returns_when_document_missing(
    monkeypatch, tmp_path
):
    service, db, qdrant, *_ = make_service(monkeypatch, tmp_path)
    db.documents.find_one.return_value = None

    await service.process_document("missing-doc")

    db.documents.find_one.assert_awaited_once_with(
        {"_id": "missing-doc"}
    )
    db.documents.update_one.assert_not_awaited()
    qdrant.delete_document_chunks.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_document_fails_when_file_is_missing(
    monkeypatch, tmp_path
):
    service, db, qdrant, *_ = make_service(monkeypatch, tmp_path)
    db.documents.find_one.return_value["storage_path"] = str(
        tmp_path / "missing.pdf"
    )

    await service.process_document("doc-123")

    qdrant.delete_document_chunks.assert_not_awaited()

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert fields["progress"] == 0
    assert "missing" in fields["error_message"].lower()


@pytest.mark.asyncio
async def test_process_document_fails_when_parser_returns_no_pages(
    monkeypatch, tmp_path
):
    parsed = make_parsed(pages=[], page_count=0, word_count=0)
    service, db, *_ = make_service(
        monkeypatch, tmp_path, parsed=parsed
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "No extractable text" in fields["error_message"]


@pytest.mark.asyncio
async def test_process_document_fails_when_all_pages_are_blank(
    monkeypatch, tmp_path
):
    parsed = make_parsed(
        pages=[
            SimpleNamespace(
                page_number=1,
                text="   ",
                ocr_used=False,
            )
        ]
    )
    service, db, *_ = make_service(
        monkeypatch, tmp_path, parsed=parsed
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "No extractable text" in fields["error_message"]


@pytest.mark.asyncio
async def test_process_document_fails_when_parser_raises(
    monkeypatch, tmp_path
):
    service, db, *_ = make_service(monkeypatch, tmp_path)
    service.registry.get.return_value.parse.side_effect = ValueError(
        "Invalid PDF"
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert fields["error_message"] == "Invalid PDF"


@pytest.mark.asyncio
async def test_process_document_deletes_old_vectors_before_parsing(
    monkeypatch, tmp_path
):
    service, _, qdrant, _, parser, _ = make_service(
        monkeypatch, tmp_path
    )

    await service.process_document("doc-123")

    qdrant.delete_document_chunks.assert_awaited_once_with(
        user_id="user-123",
        document_id="doc-123",
    )
    parser.parse.assert_called_once()


@pytest.mark.asyncio
async def test_process_document_handles_ocr_status(
    monkeypatch, tmp_path
):
    parsed = make_parsed(ocr_applied=True)
    service, db, *_ = make_service(
        monkeypatch, tmp_path, parsed=parsed
    )

    await service.process_document("doc-123")

    updates = [
        call.args[1]["$set"]
        for call in db.documents.update_one.await_args_list
    ]

    assert any(item["status"] == "ocr" for item in updates)
    assert any(item["status"] == "ready" for item in updates)


@pytest.mark.asyncio
async def test_process_document_fails_when_chunking_returns_empty(
    monkeypatch, tmp_path
):
    service, db, _, ai, *_ = make_service(
        monkeypatch, tmp_path, chunks=[]
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "searchable chunks" in fields["error_message"]
    ai.embed_texts.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_document_fails_when_embedding_count_mismatches(
    monkeypatch, tmp_path
):
    service, db, _, ai, *_ = make_service(monkeypatch, tmp_path)
    ai.embed_texts.return_value = [[0.1, 0.2]]

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "vector indexing failed" in fields["error_message"]


@pytest.mark.asyncio
async def test_process_document_handles_ai_configuration_error(
    monkeypatch, tmp_path
):
    service, db, _, ai, *_ = make_service(monkeypatch, tmp_path)
    ai.embed_texts.side_effect = AIConfigurationError(
        "API key missing"
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "AI embedding is not configured" in fields["error_message"]


@pytest.mark.asyncio
async def test_process_document_handles_qdrant_failure(
    monkeypatch, tmp_path
):
    service, db, qdrant, *_ = make_service(monkeypatch, tmp_path)
    qdrant.upsert_chunks.side_effect = RuntimeError("Qdrant unavailable")

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "failed"
    assert "vector indexing failed" in fields["error_message"]


@pytest.mark.asyncio
async def test_process_document_upserts_expected_payloads(
    monkeypatch, tmp_path
):
    service, _, qdrant, ai, *_ = make_service(monkeypatch, tmp_path)

    await service.process_document("doc-123")

    ai.embed_texts.assert_awaited_once_with(
        ["Sample chunk one", "Sample chunk two"]
    )

    qdrant.upsert_chunks.assert_awaited_once()
    payloads, vectors = qdrant.upsert_chunks.await_args.args

    assert len(payloads) == 2
    assert len(vectors) == 2
    assert payloads[0]["user_id"] == "user-123"
    assert payloads[0]["workspace_id"] == "workspace-123"
    assert payloads[0]["document_id"] == "doc-123"
    assert payloads[0]["document_title"] == "Sample Document"
    assert payloads[0]["file_type"] == "pdf"
    assert payloads[0]["page_number"] == 1
    assert payloads[0]["text"] == "Sample chunk one"


@pytest.mark.asyncio
async def test_process_document_summarizes_and_marks_ready(
    monkeypatch, tmp_path
):
    service, db, *_ = make_service(monkeypatch, tmp_path)

    await service.process_document("doc-123")

    service.intelligence.build_summary_from_text.assert_awaited_once()

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "ready"
    assert fields["progress"] == 100
    assert fields["chunk_count"] == 2
    assert fields["summary"] == {"summary": "Sample summary"}
    assert fields["error_message"] is None


@pytest.mark.asyncio
async def test_process_document_continues_when_summarization_fails(
    monkeypatch, tmp_path
):
    service, db, *_ = make_service(monkeypatch, tmp_path)
    service.intelligence.build_summary_from_text.side_effect = RuntimeError(
        "Summary provider unavailable"
    )

    await service.process_document("doc-123")

    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "ready"
    assert fields["progress"] == 100
    assert "summary" not in fields


@pytest.mark.asyncio
async def test_process_document_skips_summary_for_blank_excerpt(
    monkeypatch, tmp_path
):
    parsed = make_parsed(
        pages=[
            SimpleNamespace(
                page_number=1,
                text="   ",
                ocr_used=False,
            )
        ]
    )
    service, db, *_ = make_service(
        monkeypatch, tmp_path, parsed=parsed
    )

    # Keep parsing valid while producing no summary excerpt.
    parsed.pages[0].text = "Valid searchable text"
    service.intelligence.build_summary_from_text.return_value = None

    await service.process_document("doc-123")

    service.intelligence.build_summary_from_text.assert_awaited_once()
    fields = db.documents.update_one.await_args.args[1]["$set"]
    assert fields["status"] == "ready"
    assert "summary" not in fields


@pytest.mark.asyncio
async def test_process_document_records_page_metadata(
    monkeypatch, tmp_path
):
    parsed = make_parsed(
        page_count=2,
        word_count=25,
        pages=[
            SimpleNamespace(
                page_number=1,
                text="First page text",
                ocr_used=False,
            ),
            SimpleNamespace(
                page_number=2,
                text="Second page text",
                ocr_used=True,
            ),
        ],
    )
    service, db, *_ = make_service(
        monkeypatch, tmp_path, parsed=parsed
    )

    await service.process_document("doc-123")

    updates = [
        call.args[1]["$set"]
        for call in db.documents.update_one.await_args_list
    ]
    chunking_update = next(
        item for item in updates if item["status"] == "chunking"
    )

    assert chunking_update["page_count"] == 2
    assert chunking_update["word_count"] == 25
    assert chunking_update["ocr_applied"] is False
    assert len(chunking_update["pages_preview"]) == 2
    assert chunking_update["pages_preview"][1]["ocr_used"] is True
