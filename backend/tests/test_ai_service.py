
from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import Settings
from app.services.ai_service import AIConfigurationError, AIService


@pytest.fixture
def settings() -> Settings:
    return Settings.model_construct(
        primary_llm_model="gemini/gemini-3.5-flash-lite",
        embedding_model="gemini/text-embedding-004",
        embedding_dimension=3,
        gemini_api_key="test-gemini-key",
        openai_api_key="",
        anthropic_api_key="",
    )


@pytest.fixture
def service(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> AIService:
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    return AIService(settings)


def embedding_response(vectors: list[list[float]]) -> SimpleNamespace:
    return SimpleNamespace(data=[{"embedding": vector} for vector in vectors])


def completion_response(content: object) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


# Provider detection

@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("gemini/gemini-3.5-flash-lite", "gemini"),
        ("GEMINI-PRO", "gemini"),
        ("openai/gpt-4o", "openai"),
        ("gpt-4.1", "openai"),
        ("o1-mini", "openai"),
        ("o3-mini", "openai"),
        ("o4-mini", "openai"),
        ("anthropic/claude-3", "anthropic"),
        ("claude-sonnet-4", "anthropic"),
        ("unknown-model", None),
        ("", None),
    ],
)
def test_provider_for_model(model: str, expected: str | None) -> None:
    assert AIService._provider_for_model(model) == expected


def test_provider_for_model_strips_whitespace() -> None:
    assert AIService._provider_for_model("  gpt-4o  ") == "openai"


# Environment keys

def test_sync_env_keys_sets_configured_keys(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    settings.openai_api_key = "test-openai-key"
    settings.anthropic_api_key = "test-anthropic-key"

    AIService(settings)

    assert os.environ["GEMINI_API_KEY"] == "test-gemini-key"
    assert os.environ["OPENAI_API_KEY"] == "test-openai-key"
    assert os.environ["ANTHROPIC_API_KEY"] == "test-anthropic-key"


def test_sync_env_keys_ignores_placeholder_keys(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    settings.gemini_api_key = "replace_with_real_key"

    AIService(settings)

    assert "GEMINI_API_KEY" not in __import__("os").environ


def test_sync_env_keys_overwrites_existing_key_with_configured_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "existing-environment-key")

    AIService(settings)

    assert __import__("os").environ["GEMINI_API_KEY"] == "test-gemini-key"


# Generation kwargs

def test_generation_kwargs_omits_temperature_for_gemini(
    service: AIService,
) -> None:
    kwargs = service._generation_kwargs(
        model="gemini/gemini-3.5-flash-lite",
        messages=[{"role": "user", "content": "Hello"}],
        temperature=0.7,
        max_tokens=100,
        timeout=45,
    )

    assert "temperature" not in kwargs
    assert kwargs["model"] == "gemini/gemini-3.5-flash-lite"
    assert kwargs["max_tokens"] == 100
    assert kwargs["timeout"] == 45


@pytest.mark.parametrize("model", ["gpt-4o", "claude-sonnet-4"])
def test_generation_kwargs_includes_temperature_for_other_providers(
    service: AIService,
    model: str,
) -> None:
    kwargs = service._generation_kwargs(
        model=model,
        messages=[{"role": "user", "content": "Hello"}],
        temperature=0.6,
        max_tokens=200,
        timeout=30,
    )

    assert kwargs["temperature"] == 0.6


# API key validation

def test_has_key_for_model_uses_configured_gemini_key(
    service: AIService,
) -> None:
    assert service.has_key_for_model("gemini/model") is True


def test_has_key_for_model_uses_openai_key_from_settings(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings.openai_api_key = "openai-test-key"

    service = AIService(settings)

    assert service.has_key_for_model("gpt-4o") is True


def test_has_key_for_model_uses_anthropic_key_from_settings(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    settings.anthropic_api_key = "anthropic-test-key"

    service = AIService(settings)

    assert service.has_key_for_model("claude-sonnet-4") is True


def test_has_key_for_model_returns_false_for_unknown_provider(
    service: AIService,
) -> None:
    assert service.has_key_for_model("unsupported-model") is False


def test_has_key_for_model_returns_false_without_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    settings.gemini_api_key = ""

    service = AIService(settings)

    assert service.has_key_for_model("gemini/model") is False


def test_has_key_for_model_rejects_placeholder_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings.openai_api_key = "replace_with_key"

    service = AIService(settings)

    assert service.has_key_for_model("gpt-4o") is False


def test_has_key_for_model_uses_primary_model_by_default(
    service: AIService,
) -> None:
    assert service.has_key_for_model() is True


def test_require_key_rejects_unsupported_model(service: AIService) -> None:
    with pytest.raises(AIConfigurationError, match="not supported"):
        service._require_key("unsupported-model")


def test_require_key_rejects_missing_provider_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    settings.openai_api_key = ""

    service = AIService(settings)

    with pytest.raises(AIConfigurationError, match="not configured"):
        service._require_key("gpt-4o")


def test_require_key_accepts_configured_model(service: AIService) -> None:
    service._require_key("gemini/model")


# Embeddings

@pytest.mark.asyncio
async def test_embed_texts_returns_empty_list_without_api_call(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock()
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    assert await service.embed_texts([]) == []
    mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_embed_texts_returns_vectors(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vectors = [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    mock = AsyncMock(return_value=embedding_response(vectors))
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    result = await service.embed_texts(["first", "second"])

    assert result == vectors
    mock.assert_awaited_once_with(
        model=service.settings.embedding_model,
        input=["first", "second"],
        dimensions=3,
        timeout=30,
    )


@pytest.mark.asyncio
async def test_embed_texts_splits_into_batches_of_32(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    texts = [f"text-{index}" for index in range(33)]
    mock = AsyncMock(
        side_effect=[
            embedding_response([[0.1, 0.2, 0.3] for _ in range(32)]),
            embedding_response([[0.4, 0.5, 0.6]]),
        ]
    )
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    result = await service.embed_texts(texts)

    assert len(result) == 33
    assert mock.await_count == 2
    assert len(mock.await_args_list[0].kwargs["input"]) == 32
    assert len(mock.await_args_list[1].kwargs["input"]) == 1


@pytest.mark.asyncio
async def test_embed_texts_rejects_invalid_vector_count(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=embedding_response([[0.1, 0.2, 0.3]]))
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    with pytest.raises(RuntimeError, match="invalid vector count"):
        await service.embed_texts(["first", "second"])


@pytest.mark.asyncio
async def test_embed_texts_rejects_invalid_vector_dimension(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=embedding_response([[0.1, 0.2]]))
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    with pytest.raises(RuntimeError, match="invalid vector dimension"):
        await service.embed_texts(["first"])


@pytest.mark.parametrize(
    "vector",
    [
        [0.1, float("nan"), 0.3],
        [0.1, float("inf"), 0.3],
        [0.1, float("-inf"), 0.3],
        [0.1, "invalid", 0.3],
    ],
)
@pytest.mark.asyncio
async def test_embed_texts_rejects_invalid_vector_values(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
    vector: list[object],
) -> None:
    mock = AsyncMock(return_value=embedding_response([vector]))
    monkeypatch.setattr("app.services.ai_service.litellm.aembedding", mock)

    with pytest.raises(RuntimeError, match="invalid vector values"):
        await service.embed_texts(["first"])


@pytest.mark.asyncio
async def test_embed_texts_rejects_missing_api_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    settings.gemini_api_key = ""
    service = AIService(settings)

    with pytest.raises(AIConfigurationError):
        await service.embed_texts(["hello"])


# Completion

@pytest.mark.asyncio
async def test_complete_returns_stripped_content(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=completion_response("  Hello world  "))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = await service.complete(
        messages=[{"role": "user", "content": "Hello"}]
    )

    assert result == "Hello world"
    kwargs = mock.await_args.kwargs
    assert kwargs["model"] == service.settings.primary_llm_model
    assert kwargs["timeout"] == 45
    assert "temperature" not in kwargs


@pytest.mark.asyncio
async def test_complete_supports_json_mode(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    mock = AsyncMock(return_value=completion_response('{"ok": true}'))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    await service.complete(
        messages=[{"role": "user", "content": "Return JSON"}],
        model="gpt-4o",
        temperature=0.4,
        max_tokens=500,
        json_mode=True,
    )

    kwargs = mock.await_args.kwargs
    assert kwargs["model"] == "gpt-4o"
    assert kwargs["temperature"] == 0.4
    assert kwargs["max_tokens"] == 500
    assert kwargs["response_format"] == {"type": "json_object"}


@pytest.mark.asyncio
async def test_complete_converts_multimodal_content_list_to_text(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = [
        {"type": "text", "text": "Hello "},
        {"type": "image", "image_url": "ignored"},
        {"type": "text", "text": "world"},
        "ignored",
    ]
    mock = AsyncMock(return_value=completion_response(content))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = await service.complete(
        messages=[{"role": "user", "content": "Hello"}]
    )

    assert result == "Hello world"


@pytest.mark.asyncio
async def test_complete_returns_empty_string_for_empty_content(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=completion_response(None))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = await service.complete(
        messages=[{"role": "user", "content": "Hello"}]
    )

    assert result == ""


@pytest.mark.asyncio
async def test_complete_rejects_missing_api_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    settings.gemini_api_key = ""
    service = AIService(settings)

    with pytest.raises(AIConfigurationError):
        await service.complete(
            messages=[{"role": "user", "content": "Hello"}]
        )


# JSON completion and parsing

@pytest.mark.asyncio
async def test_complete_json_parses_object(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=completion_response('{"answer": 42}'))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = await service.complete_json(
        messages=[{"role": "user", "content": "Return JSON"}]
    )

    assert result == {"answer": 42}
    assert mock.await_args.kwargs["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"answer": 42}', {"answer": 42}),
        ('```json\n{"answer": 42}\n```', {"answer": 42}),
        ('```\n{"answer": 42}\n```', {"answer": 42}),
        ("[1, 2, 3]", {"data": [1, 2, 3]}),
        ('"hello"', {"data": "hello"}),
        ("42", {"data": 42}),
        ("true", {"data": True}),
        ("null", {"data": None}),
    ],
)
def test_parse_json_response(raw: str, expected: dict) -> None:
    assert AIService._parse_json_response(raw) == expected


def test_parse_json_response_rejects_malformed_json(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        with pytest.raises(ValueError, match="malformed JSON output"):
            AIService._parse_json_response("{invalid json")

    assert "AI returned malformed JSON." in caplog.text


@pytest.mark.asyncio
async def test_complete_json_propagates_invalid_json(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock = AsyncMock(return_value=completion_response("not-json"))
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    with pytest.raises(ValueError, match="malformed JSON output"):
        await service.complete_json(
            messages=[{"role": "user", "content": "Return JSON"}]
        )


# Streaming

class AsyncChunks:
    def __init__(self, chunks: list[object]) -> None:
        self.chunks = chunks

    def __aiter__(self):
        self._iterator = iter(self.chunks)
        return self

    async def __anext__(self):
         try:
            return next(self._iterator)
         except StopIteration as exc:
            raise StopAsyncIteration from exc


def stream_chunk(content: object = None, choices: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(delta=SimpleNamespace(content=content))
        ] if choices else []
    )


@pytest.mark.asyncio
async def test_stream_complete_yields_string_chunks(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunks = AsyncChunks(
        [
            stream_chunk("Hello"),
            stream_chunk(" world"),
            stream_chunk(""),
            stream_chunk(choices=False),
        ]
    )
    mock = AsyncMock(return_value=chunks)
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = [
        part
        async for part in service.stream_complete(
            messages=[{"role": "user", "content": "Hello"}]
        )
    ]

    assert result == ["Hello", " world"]
    assert mock.await_args.kwargs["stream"] is True
    assert mock.await_args.kwargs["timeout"] == 45


@pytest.mark.asyncio
async def test_stream_complete_yields_text_from_content_list(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunks = AsyncChunks(
        [
            stream_chunk(
                [
                    {"type": "text", "text": "Hello"},
                    {"type": "image"},
                    {"type": "text", "text": " world"},
                    "ignored",
                ]
            )
        ]
    )
    mock = AsyncMock(return_value=chunks)
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = [
        part
        async for part in service.stream_complete(
            messages=[{"role": "user", "content": "Hello"}]
        )
    ]

    assert result == ["Hello", " world"]


@pytest.mark.asyncio
async def test_stream_complete_ignores_empty_text_items(
    service: AIService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chunks = AsyncChunks(
        [
            stream_chunk(
                [
                    {"type": "text", "text": ""},
                    {"type": "text", "text": None},
                    {"type": "image"},
                ]
            )
        ]
    )
    mock = AsyncMock(return_value=chunks)
    monkeypatch.setattr("app.services.ai_service.litellm.acompletion", mock)

    result = [
        part
        async for part in service.stream_complete(
            messages=[{"role": "user", "content": "Hello"}]
        )
    ]

    assert result == []


@pytest.mark.asyncio
async def test_stream_complete_rejects_missing_api_key(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    settings.gemini_api_key = ""
    service = AIService(settings)

    with pytest.raises(AIConfigurationError):
        async for _ in service.stream_complete(
            messages=[{"role": "user", "content": "Hello"}]
        ):
            pass
