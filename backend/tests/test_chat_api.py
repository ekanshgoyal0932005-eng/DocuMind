
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.responses import StreamingResponse

from app.api.v1 import chat
from app.core.security import CurrentUser


def make_user() -> CurrentUser:
    return CurrentUser(
        user_id="user-123",
        email="user@example.com",
        full_name="Test User",
    )


def make_request(disconnected: bool = False):
    return SimpleNamespace(
        is_disconnected=AsyncMock(return_value=disconnected)
    )


def make_service():
    return Mock(
        create_thread=AsyncMock(),
        list_threads=AsyncMock(),
        list_messages=AsyncMock(),
        delete_thread=AsyncMock(),
        stream_answer=Mock(),
    )


def make_async_stream(*items):
    async def generator():
        for item in items:
            yield item

    return generator()


async def collect_response(response: StreamingResponse) -> list[str]:
    return [
        chunk.decode() if isinstance(chunk, bytes) else chunk
        async for chunk in response.body_iterator
    ]


def test_create_thread_delegates_to_service():
    async def run():
        service = make_service()
        payload = SimpleNamespace(
            title="Test thread",
            workspace_id="workspace-1",
        )
        expected = {"id": "thread-1"}
        service.create_thread.return_value = expected

        result = await chat.create_thread(
            payload,
            make_user(),
            service,
        )

        assert result == expected
        service.create_thread.assert_awaited_once_with(
            "user-123",
            payload,
        )

    asyncio.run(run())


def test_list_threads_delegates_with_filters():
    async def run():
        service = make_service()
        expected = [{"id": "thread-1"}]
        service.list_threads.return_value = expected

        result = await chat.list_threads(
            make_user(),
            service,
            workspace_id="workspace-1",
            document_id="document-1",
        )

        assert result == expected
        service.list_threads.assert_awaited_once_with(
            user_id="user-123",
            workspace_id="workspace-1",
            document_id="document-1",
        )

    asyncio.run(run())


def test_list_threads_without_document_filter():
    async def run():
        service = make_service()
        service.list_threads.return_value = []

        result = await chat.list_threads(
            make_user(),
            service,
            workspace_id="workspace-1",
            document_id=None,
        )

        assert result == []
        service.list_threads.assert_awaited_once_with(
            user_id="user-123",
            workspace_id="workspace-1",
            document_id=None,
        )

    asyncio.run(run())


def test_list_messages_delegates_to_service():
    async def run():
        service = make_service()
        expected = [{"id": "message-1"}]
        service.list_messages.return_value = expected

        result = await chat.list_messages(
            "thread-1",
            make_user(),
            service,
        )

        assert result == expected
        service.list_messages.assert_awaited_once_with(
            "user-123",
            "thread-1",
        )

    asyncio.run(run())


def test_delete_thread_delegates_to_service():
    async def run():
        service = make_service()

        result = await chat.delete_thread(
            "thread-1",
            make_user(),
            service,
        )

        assert result is None
        service.delete_thread.assert_awaited_once_with(
            "user-123",
            "thread-1",
        )

    asyncio.run(run())


def test_ask_question_stream_returns_sse_response():
    async def run():
        service = make_service()
        payload = SimpleNamespace(
            question="What is this document about?"
        )
        service.stream_answer.return_value = make_async_stream(
            {
                "event": "token",
                "data": {"text": "Hello"},
            }
        )

        response = await chat.ask_question_stream(
            "thread-1",
            payload,
            make_request(),
            make_user(),
            service,
        )

        assert isinstance(response, StreamingResponse)
        assert response.media_type == "text/event-stream"
        assert response.headers["cache-control"] == "no-cache, no-store"
        assert response.headers["connection"] == "keep-alive"
        assert response.headers["x-accel-buffering"] == "no"
        assert response.headers["content-encoding"] == "identity"

        chunks = await collect_response(response)

        assert len(chunks) == 1
        assert chunks[0] == (
            'event: token\n'
            'data: {"text": "Hello"}\n\n'
        )

        service.stream_answer.assert_called_once_with(
            user_id="user-123",
            thread_id="thread-1",
            req=payload,
        )

    asyncio.run(run())


def test_stream_encodes_unicode_and_non_string_values():
    async def run():
        service = make_service()
        service.stream_answer.return_value = make_async_stream(
            {
                "event": "message",
                "data": {
                    "text": "नमस्ते",
                    "count": 5,
                    "value": None,
                },
            }
        )

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(),
            make_user(),
            service,
        )

        chunks = await collect_response(response)
        output = chunks[0]

        assert "नमस्ते" in output
        assert '"count": 5' in output
        assert '"value": null' in output

    asyncio.run(run())


def test_stream_sends_heartbeat_after_timeout(monkeypatch):
    async def run():
        service = make_service()
        service.stream_answer.return_value = make_async_stream(
            {"event": "token", "data": {"text": "after heartbeat"}}
        )

        original_wait_for = asyncio.wait_for
        calls = 0

        async def wait_for_with_timeout(awaitable, timeout):
            nonlocal calls
            calls += 1

            if calls == 1:
                awaitable.close()
                raise TimeoutError

            return await original_wait_for(
                awaitable,
                timeout=timeout,
            )

        monkeypatch.setattr(
            chat.asyncio,
            "wait_for",
            wait_for_with_timeout,
        )

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(),
            make_user(),
            service,
        )

        chunks = await collect_response(response)
        output = "".join(chunks)

        assert ": keep-alive\n\n" in output
        assert "event: token" in output
        assert calls >= 2

    asyncio.run(run())


def test_stream_stops_when_client_disconnects():
    async def run():
        service = make_service()
        service.stream_answer.return_value = make_async_stream(
            {"event": "token", "data": {"text": "should not be sent"}}
        )

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(disconnected=True),
            make_user(),
            service,
        )

        chunks = await collect_response(response)

        assert chunks == []

    asyncio.run(run())


def test_stream_handles_unexpected_error():
    async def run():
        service = make_service()

        async def broken_stream():
            yield {"event": "token", "data": {"text": "before error"}}
            raise RuntimeError("internal failure")

        service.stream_answer.return_value = broken_stream()

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(),
            make_user(),
            service,
        )

        chunks = await collect_response(response)
        output = "".join(chunks)

        assert "event: token" in output
        assert "before error" in output
        assert "event: error" in output

        error_line = next(
            line
            for line in output.splitlines()
            if line.startswith("data: ")
            and "unexpected error" in line
        )
        error_data = json.loads(
            error_line.removeprefix("data: ")
        )

        assert error_data == {
            "message": "The chat stream encountered an unexpected error."
        }

    asyncio.run(run())


def test_stream_propagates_cancellation():
    async def run():
        service = make_service()
        closed = False

        async def cancelled_stream():
            nonlocal closed
            try:
                raise asyncio.CancelledError
                yield
            finally:
                closed = True

        service.stream_answer.return_value = cancelled_stream()

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(),
            make_user(),
            service,
        )

        with pytest.raises(asyncio.CancelledError):
            await collect_response(response)

        assert closed is True

    asyncio.run(run())


def test_stream_closes_iterator_after_completion():
    async def run():
        service = make_service()
        closed = False

        async def stream():
            nonlocal closed
            try:
                yield {"event": "done", "data": {"ok": True}}
            finally:
                closed = True

        service.stream_answer.return_value = stream()

        response = await chat.ask_question_stream(
            "thread-1",
            SimpleNamespace(question="hello"),
            make_request(),
            make_user(),
            service,
        )

        chunks = await collect_response(response)

        assert len(chunks) == 1
        assert closed is True

    asyncio.run(run())
