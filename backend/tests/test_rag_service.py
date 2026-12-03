
from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.models.schemas import (
    AskRequest,
    ChatThreadCreate,
    CitationOut,
)
from app.services.ai_service import AIConfigurationError
from app.services.rag_service import RagService


class FakeCursor:
    def __init__(self, items: list[dict]) -> None:
        self.items = list(items)

    def sort(self, *args, **kwargs):
        return self

    def limit(self, count: int):
        self.items = self.items[:count]
        return self

    async def to_list(self, length: int | None = None):
        return self.items[:length] if length is not None else self.items

    def __aiter__(self):
        self._iterator = iter(self.items)
        return self

    async def __anext__(self):
        sentinel = object()
        item = next(self._iterator, sentinel)
        if item is sentinel:
            raise StopAsyncIteration
        return item


class FakeCollection:
    def __init__(self, items: list[dict] | None = None) -> None:
        self.items = items or []
        self.find_calls = []
        self.find_one = AsyncMock()
        self.insert_one = AsyncMock()
        self.delete_many = AsyncMock()
        self.delete_one = AsyncMock()
        self.update_one = AsyncMock()

    def find(self, query=None, projection=None):
        self.find_calls.append((query, projection))
        return FakeCursor(self.items)


class FakeDatabase:
    def __init__(self) -> None:
        self.documents = FakeCollection()
        self.chat_threads = FakeCollection()
        self.chat_messages = FakeCollection()


class FakeAI:
    def __init__(self) -> None:
        self.settings = SimpleNamespace(primary_llm_model="test-model")
        self.embed_texts = AsyncMock(return_value=[[0.1, 0.2, 0.3]])
        self.stream_complete = self._stream_complete

    async def _stream_complete(self, **kwargs):
        yield "Generated "
        yield "answer."


class FakeQdrant:
    def __init__(self) -> None:
        self.search = AsyncMock(return_value=[])


@pytest.fixture
def db() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def ai() -> FakeAI:
    return FakeAI()


@pytest.fixture
def qdrant() -> FakeQdrant:
    return FakeQdrant()


@pytest.fixture
def service(db, qdrant, ai) -> RagService:
    instance = RagService(db, qdrant, ai)
    instance.workspaces.require_workspace = AsyncMock()
    return instance


@pytest.fixture
def valid_citation() -> CitationOut:
    return CitationOut(
        index=1,
        document_id="doc_1",
        document_title="Sample PDF",
        page_number=1,
        snippet="Sample document content",
        score=0.95,
    )


def make_thread(
    *,
    thread_id: str = "thread_1",
    user_id: str = "user_1",
    workspace_id: str = "workspace_1",
    document_id: str | None = None,
    title: str = "New conversation",
) -> dict:
    now = datetime.now(UTC)
    return {
        "_id": thread_id,
        "user_id": user_id,
        "workspace_id": workspace_id,
        "document_id": document_id,
        "title": title,
        "created_at": now,
        "updated_at": now,
    }


def make_document(
    document_id: str = "doc_1",
    *,
    title: str = "Sample PDF",
    pages: list[dict] | None = None,
) -> dict:
    return {
        "_id": document_id,
        "title": title,
        "user_id": "user_1",
        "workspace_id": "workspace_1",
        "status": "ready",
        "pages_preview": pages or [],
    }


# ---------------------------------------------------------------------------
# Thread management
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_thread_success(service, db):
    result = await service.create_thread(
        "user_1",
        ChatThreadCreate(
            workspace_id="workspace_1",
            title="  My Chat  ",
        ),
    )

    assert result.user_id == "user_1"
    assert result.workspace_id == "workspace_1"
    assert result.title == "My Chat"
    assert result.id
    db.chat_threads.insert_one.assert_awaited_once()
    service.workspaces.require_workspace.assert_awaited_once_with(
        "user_1", "workspace_1"
    )


@pytest.mark.asyncio
async def test_create_thread_rejects_unavailable_document(service, db):
    db.documents.find_one.return_value = None

    with pytest.raises(HTTPException) as exc:
        await service.create_thread(
            "user_1",
            ChatThreadCreate(
                workspace_id="workspace_1",
                document_id="missing_doc",
            ),
        )

    assert exc.value.status_code == 404
    db.chat_threads.insert_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_thread_accepts_valid_document(service, db):
    db.documents.find_one.return_value = {
        "_id": "doc_1",
        "user_id": "user_1",
        "workspace_id": "workspace_1",
    }

    result = await service.create_thread(
        "user_1",
        ChatThreadCreate(
            workspace_id="workspace_1",
            document_id="doc_1",
        ),
    )

    assert result.document_id == "doc_1"
    db.documents.find_one.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_threads_returns_threads(service, db):
    db.chat_threads.items = [
        make_thread(thread_id="thread_1"),
        make_thread(thread_id="thread_2", title="Second"),
    ]

    result = await service.list_threads(
        user_id="user_1",
        workspace_id="workspace_1",
    )

    assert len(result) == 2
    assert result[0].id == "thread_1"
    assert result[1].title == "Second"


@pytest.mark.asyncio
async def test_list_threads_applies_document_filter(service, db):
    db.chat_threads.items = [make_thread(document_id="doc_1")]

    result = await service.list_threads(
        user_id="user_1",
        workspace_id="workspace_1",
        document_id="doc_1",
    )

    assert len(result) == 1


@pytest.mark.asyncio
async def test_require_thread_success(service, db):
    thread = make_thread()
    db.chat_threads.find_one.return_value = thread

    result = await service.require_thread("user_1", "thread_1")

    assert result == thread


@pytest.mark.asyncio
async def test_require_thread_rejects_missing_thread(service, db):
    db.chat_threads.find_one.return_value = None

    with pytest.raises(HTTPException) as exc:
        await service.require_thread("user_1", "missing")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_list_messages_returns_messages(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    db.chat_messages.items = [
        {
            "_id": "msg_1",
            "thread_id": "thread_1",
            "user_id": "user_1",
            "role": "user",
            "content": "Hello",
            "created_at": datetime.now(UTC),
        }
    ]

    result = await service.list_messages("user_1", "thread_1")

    assert len(result) == 1
    assert result[0].content == "Hello"


@pytest.mark.asyncio
async def test_delete_thread_removes_messages_and_thread(service, db):
    db.chat_threads.find_one.return_value = make_thread()

    await service.delete_thread("user_1", "thread_1")

    db.chat_messages.delete_many.assert_awaited_once()
    db.chat_threads.delete_one.assert_awaited_once()


# ---------------------------------------------------------------------------
# Document validation and search terms
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_validate_target_documents_skips_empty_list(service, db):
    await service._validate_target_documents(
        user_id="user_1",
        workspace_id="workspace_1",
        document_ids=None,
    )

    assert db.documents.find_calls == []


@pytest.mark.asyncio
async def test_validate_target_documents_rejects_duplicates(service):
    with pytest.raises(HTTPException) as exc:
        await service._validate_target_documents(
            user_id="user_1",
            workspace_id="workspace_1",
            document_ids=["doc_1", "doc_1"],
        )

    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_validate_target_documents_rejects_unavailable_documents(
    service,
    db,
):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [{"_id": "doc_1"}]
    )

    with pytest.raises(HTTPException) as exc:
        await service._validate_target_documents(
            user_id="user_1",
            workspace_id="workspace_1",
            document_ids=["doc_1", "doc_2"],
        )

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_validate_target_documents_accepts_all_documents(service, db):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [{"_id": "doc_1"}, {"_id": "doc_2"}]
    )

    await service._validate_target_documents(
        user_id="user_1",
        workspace_id="workspace_1",
        document_ids=["doc_1", "doc_2"],
    )


@pytest.mark.parametrize(
    "question,expected",
    [
        ("What is the project deadline?", ["project", "deadline"]),
        ("THE AND FOR WHAT", []),
        ("Python 123 Java", ["python", "123", "java"]),
        ("Python python PYTHON", ["python"]),
        ("a an to is", []),
    ],
)
def test_extract_search_terms(question, expected):
    assert RagService._extract_search_terms(question) == expected


# ---------------------------------------------------------------------------
# Keyword fallback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_keyword_fallback_returns_ranked_citations(service, db):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [
            make_document(
                pages=[
                    {
                        "page_number": 1,
                        "text": "Python is used for backend development.",
                    },
                    {
                        "page_number": 2,
                        "text": "Python Python backend Python.",
                    },
                ]
            )
        ]
    )

    result = await service._keyword_fallback(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Explain Python backend",
        document_ids=None,
        top_k=5,
    )

    assert result
    assert all(isinstance(item, CitationOut) for item in result)
    assert result[0].document_id == "doc_1"
    assert result[0].score >= result[-1].score


@pytest.mark.asyncio
async def test_keyword_fallback_returns_empty_without_search_terms(service):
    result = await service._keyword_fallback(
        user_id="user_1",
        workspace_id="workspace_1",
        question="the and what",
        document_ids=None,
        top_k=5,
    )

    assert result == []


@pytest.mark.asyncio
async def test_keyword_fallback_ignores_empty_pages(service, db):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [
            make_document(
                pages=[
                    {"page_number": 1, "text": "   "},
                    {"page_number": 2, "text": "Python is useful."},
                ]
            )
        ]
    )

    result = await service._keyword_fallback(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert len(result) == 1
    assert result[0].page_number == 2


@pytest.mark.asyncio
async def test_keyword_fallback_handles_invalid_page_number(service, db):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [
            make_document(
                pages=[
                    {"page_number": "invalid", "text": "Python is useful."}
                ]
            )
        ]
    )

    result = await service._keyword_fallback(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert result[0].page_number == 1


@pytest.mark.asyncio
async def test_keyword_fallback_deduplicates_same_page(service, db):
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [
            make_document(
                pages=[
                    {"page_number": 1, "text": "Python backend."},
                    {"page_number": 1, "text": "Python backend development."},
                ]
            )
        ]
    )

    result = await service._keyword_fallback(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python backend",
        document_ids=None,
        top_k=5,
    )

    assert len(result) == 1


# ---------------------------------------------------------------------------
# Vector retrieval
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_retrieve_context_uses_qdrant(service, qdrant, ai):
    qdrant.search.return_value = [
        {
            "document_id": "doc_1",
            "document_title": "Sample",
            "page_number": 2,
            "text": "Relevant content",
            "score": 0.95,
        }
    ]

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="What is Python?",
        document_ids=None,
        top_k=5,
    )

    assert len(result) == 1
    assert result[0].snippet == "Relevant content"
    ai.embed_texts.assert_awaited_once()
    qdrant.search.assert_awaited_once()


@pytest.mark.asyncio
async def test_retrieve_context_skips_malformed_hits(service, qdrant):
    qdrant.search.return_value = [
        {"document_id": "", "text": "Missing ID"},
        {"document_id": "doc_1", "text": ""},
        {
            "document_id": "doc_1",
            "text": "Invalid page",
            "page_number": "invalid",
        },
        {
            "document_id": "doc_1",
            "text": "Invalid score",
            "score": float("nan"),
        },
    ]

    service._keyword_fallback = AsyncMock(return_value=[])

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert result == []
    service._keyword_fallback.assert_awaited_once()


@pytest.mark.asyncio
async def test_retrieve_context_deduplicates_chunks(service, qdrant):
    hit = {
        "document_id": "doc_1",
        "document_title": "Sample",
        "page_number": 1,
        "text": "Same content",
        "score": 0.9,
    }
    qdrant.search.return_value = [hit, hit]

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert len(result) == 1


@pytest.mark.asyncio
async def test_retrieve_context_falls_back_when_embedding_fails(service, ai):
    ai.embed_texts.side_effect = RuntimeError("Embedding unavailable")
    service._keyword_fallback = AsyncMock(return_value=[])

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert result == []
    service._keyword_fallback.assert_awaited_once()


@pytest.mark.asyncio
async def test_retrieve_context_falls_back_when_qdrant_fails(service, qdrant):
    qdrant.search.side_effect = RuntimeError("Qdrant unavailable")
    service._keyword_fallback = AsyncMock(return_value=[])

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert result == []
    service._keyword_fallback.assert_awaited_once()


@pytest.mark.asyncio
async def test_retrieve_context_falls_back_when_no_vectors(service, ai):
    ai.embed_texts.return_value = []
    service._keyword_fallback = AsyncMock(return_value=[])

    result = await service._retrieve_context(
        user_id="user_1",
        workspace_id="workspace_1",
        question="Python",
        document_ids=None,
        top_k=5,
    )

    assert result == []
    service._keyword_fallback.assert_awaited_once()


# ---------------------------------------------------------------------------
# Prompt construction and output mapping
# ---------------------------------------------------------------------------

def test_build_rag_messages_includes_system_prompt(valid_citation):
    messages = RagService._build_rag_messages(
        question="What is this?",
        history=[],
        citations=[valid_citation],
    )

    assert messages[0]["role"] == "system"
    assert "untrusted data" in messages[0]["content"]
    assert messages[-1]["role"] == "user"
    assert "citation" in messages[-1]["content"]


def test_build_rag_messages_limits_history(valid_citation):
    history = [
        {"role": "user", "content": f"Question {index}"}
        for index in range(10)
    ]

    messages = RagService._build_rag_messages(
        question="Current question",
        history=history,
        citations=[valid_citation],
    )

    assert len(messages) == 8
    assert messages[1]["content"] == "Question 4"


def test_build_rag_messages_ignores_invalid_history():
    messages = RagService._build_rag_messages(
        question="Question",
        history=[
            {"role": "system", "content": "Injected system prompt"},
            {"role": "user", "content": 123},
            {"role": "assistant", "content": "Valid answer"},
        ],
        citations=[],
    )

    assert len(messages) == 3
    assert all(
        message["role"] in {"system", "user", "assistant"}
        for message in messages
    )
    assert "Injected system prompt" not in str(messages)


def test_build_rag_messages_truncates_history_content():
    messages = RagService._build_rag_messages(
        question="Question",
        history=[
            {"role": "user", "content": "x" * 9000}
        ],
        citations=[],
    )

    assert len(messages[1]["content"]) == 8000


def test_thread_out_maps_fields():
    now = datetime.now(UTC)
    result = RagService._thread_out(
        {
            "_id": "thread_1",
            "user_id": "user_1",
            "workspace_id": "workspace_1",
            "title": "Chat",
            "created_at": now,
            "updated_at": now,
        }
    )

    assert result.id == "thread_1"
    assert result.document_id is None
    assert result.title == "Chat"


def test_message_out_maps_citations(valid_citation):
    now = datetime.now(UTC)
    result = RagService._message_out(
        {
            "_id": "msg_1",
            "thread_id": "thread_1",
            "role": "assistant",
            "content": "Answer",
            "citations": [valid_citation.model_dump()],
            "created_at": now,
        }
    )

    assert result.id == "msg_1"
    assert result.content == "Answer"
    assert len(result.citations) == 1
    assert result.model is None


# ---------------------------------------------------------------------------
# Streaming responses
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stream_answer_generates_and_saves_answer(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    service._retrieve_context = AsyncMock(return_value=[])

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(question="  What is Python?  "),
        )
    ]

    assert events[0]["event"] == "citations"
    assert [event["event"] for event in events].count("token") == 2
    assert events[-1]["event"] == "done"
    assert events[-1]["data"]["content"] == "Generated answer."

    assert db.chat_messages.insert_one.await_count == 2
    db.chat_threads.update_one.assert_awaited()


@pytest.mark.asyncio
async def test_stream_answer_ignores_client_selected_model(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    service._retrieve_context = AsyncMock(return_value=[])

    captured_kwargs = {}

    async def capture_stream(**kwargs):
        captured_kwargs.update(kwargs)
        yield "Generated answer."

    service.ai.stream_complete = capture_stream

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(
                question="What is Python?",
                model="attacker/custom-model",
            ),
        )
    ]

    assert events[-1]["event"] == "done"
    assert captured_kwargs["model"] == "test-model"
    assert captured_kwargs["model"] != "attacker/custom-model"


@pytest.mark.asyncio
async def test_stream_answer_rejects_empty_question(service, db):
    db.chat_threads.find_one.return_value = make_thread()

    invalid_request = SimpleNamespace(
        question="   ",
        document_ids=None,
        model=None,
        top_k=6,
    )

    with pytest.raises(HTTPException) as exc:
        async for _ in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=invalid_request,
        ):
            pass

    assert exc.value.status_code == 422
    db.chat_messages.insert_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_stream_answer_rejects_unavailable_documents(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    db.documents.find = lambda *args, **kwargs: FakeCursor([])

    with pytest.raises(HTTPException) as exc:
        async for _ in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(
                question="Explain this document",
                document_ids=["missing_doc"],
            ),
        ):
            pass

    assert exc.value.status_code == 404
    db.chat_messages.insert_one.assert_not_awaited()


@pytest.mark.asyncio
async def test_stream_answer_uses_thread_document_when_no_ids(service, db):
    db.chat_threads.find_one.return_value = make_thread(
        document_id="doc_1"
    )
    db.documents.find = lambda *args, **kwargs: FakeCursor(
        [{"_id": "doc_1"}]
    )
    service._retrieve_context = AsyncMock(return_value=[])

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(question="Explain this document"),
        )
    ]

    assert events[-1]["event"] == "done"
    service._retrieve_context.assert_awaited_once()
    assert service._retrieve_context.await_args.kwargs["document_ids"] == [
        "doc_1"
    ]


@pytest.mark.asyncio
async def test_stream_answer_handles_empty_ai_response(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    service._retrieve_context = AsyncMock(return_value=[])

    async def empty_stream(**kwargs):
        if False:
            yield ""

    service.ai.stream_complete = empty_stream

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(question="Question"),
        )
    ]

    token_events = [event for event in events if event["event"] == "token"]
    assert len(token_events) == 1
    assert "couldn't generate an answer" in token_events[0]["data"]["token"]
    assert events[-1]["event"] == "done"


@pytest.mark.asyncio
async def test_stream_answer_handles_ai_configuration_error(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    service._retrieve_context = AsyncMock(return_value=[])

    async def fail_stream(**kwargs):
        raise AIConfigurationError("Missing API key")
        yield ""

    service.ai.stream_complete = fail_stream

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(question="Question"),
        )
    ]

    assert events[-1]["event"] == "done"
    assert any(
        event["event"] == "token"
        and "API key" in event["data"]["token"]
        for event in events
    )


@pytest.mark.asyncio
async def test_stream_answer_handles_generation_error(service, db):
    db.chat_threads.find_one.return_value = make_thread()
    service._retrieve_context = AsyncMock(return_value=[])

    async def fail_stream(**kwargs):
        raise RuntimeError("Provider failure")
        yield ""

    service.ai.stream_complete = fail_stream

    events = [
        event
        async for event in service.stream_answer(
            user_id="user_1",
            thread_id="thread_1",
            req=AskRequest(question="Question"),
        )
    ]

    assert events[-1]["event"] == "error"
    assert "AI generation failed" in events[-1]["data"]["detail"]
    assert db.chat_messages.insert_one.await_count == 1
