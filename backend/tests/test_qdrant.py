
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import Settings
from app.db.qdrant import QdrantManager, get_qdrant


@pytest.fixture()
def manager() -> QdrantManager:
    instance = QdrantManager()
    instance.vector_size = 3
    instance.collection_name = "test_chunks"
    return instance


@pytest.fixture()
def valid_chunk() -> dict:
    return {
        "user_id": "user_1",
        "workspace_id": "workspace_1",
        "document_id": "document_1",
        "chunk_index": 0,
        "text": "Sample document content",
        "file_type": "pdf",
    }


@pytest.fixture()
def valid_vector() -> list[float]:
    return [0.1, 0.2, 0.3]


def test_get_qdrant_returns_singleton() -> None:
    assert get_qdrant() is get_qdrant()


@pytest.mark.asyncio
async def test_disconnect_closes_client(manager: QdrantManager) -> None:
    client = SimpleNamespace(close=AsyncMock())
    manager.client = client

    await manager.disconnect()

    client.close.assert_awaited_once()
    assert manager.client is None


@pytest.mark.asyncio
async def test_disconnect_without_client(manager: QdrantManager) -> None:
    await manager.disconnect()
    assert manager.client is None


@pytest.mark.asyncio
async def test_ping_without_client(manager: QdrantManager) -> None:
    result = await manager.ping()

    assert result == {
        "connected": False,
        "error": "Qdrant client not initialized.",
    }


@pytest.mark.asyncio
async def test_ping_success(manager: QdrantManager) -> None:
    manager.client = SimpleNamespace(
        get_collections=AsyncMock(
            return_value=SimpleNamespace(collections=[1, 2])
        )
    )

    result = await manager.ping()

    assert result == {"connected": True, "collections": 2}


@pytest.mark.asyncio
async def test_ping_failure(manager: QdrantManager) -> None:
    manager.client = SimpleNamespace(
        get_collections=AsyncMock(side_effect=RuntimeError("connection error"))
    )

    result = await manager.ping()

    assert result == {
        "connected": False,
        "error": "Qdrant is unavailable.",
    }


def test_validate_vector_accepts_valid_values(
    manager: QdrantManager,
    valid_vector: list[float],
) -> None:
    manager._validate_vector(valid_vector)


@pytest.mark.parametrize(
    "vector",
    [
        [1.0, 2.0],
        [1.0, 2.0, 3.0, 4.0],
        [1.0, float("nan"), 3.0],
        [1.0, float("inf"), 3.0],
        [1.0, float("-inf"), 3.0],
        [1.0, True, 3.0],
    ],
)
def test_validate_vector_rejects_invalid_values(
    manager: QdrantManager,
    vector: list,
) -> None:
    with pytest.raises(ValueError):
        manager._validate_vector(vector)


@pytest.mark.asyncio
async def test_ensure_collection_requires_client(
    manager: QdrantManager,
) -> None:
    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.ensure_collection()


@pytest.mark.asyncio
async def test_ensure_collection_creates_missing_collection(
    manager: QdrantManager,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=False),
        create_collection=AsyncMock(),
        create_payload_index=AsyncMock(),
    )

    await manager.ensure_collection()

    manager.client.create_collection.assert_awaited_once()
    assert manager.client.create_payload_index.await_count == 4


@pytest.mark.asyncio
async def test_ensure_collection_keeps_existing_collection(
    manager: QdrantManager,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        create_collection=AsyncMock(),
        create_payload_index=AsyncMock(),
    )

    await manager.ensure_collection()

    manager.client.create_collection.assert_not_awaited()
    assert manager.client.create_payload_index.await_count == 4


@pytest.mark.asyncio
async def test_ensure_collection_ignores_payload_index_errors(
    manager: QdrantManager,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        create_payload_index=AsyncMock(side_effect=RuntimeError("index error")),
    )

    await manager.ensure_collection()

    assert manager.client.create_payload_index.await_count == 4


@pytest.mark.asyncio
async def test_upsert_empty_chunks_is_noop(
    manager: QdrantManager,
) -> None:
    await manager.upsert_chunks([], [])


@pytest.mark.asyncio
async def test_upsert_rejects_vectors_without_chunks(
    manager: QdrantManager,
    valid_vector: list[float],
) -> None:
    with pytest.raises(ValueError, match="without corresponding chunks"):
        await manager.upsert_chunks([], [valid_vector])


@pytest.mark.asyncio
async def test_upsert_requires_client(
    manager: QdrantManager,
    valid_chunk: dict,
    valid_vector: list[float],
) -> None:
    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.upsert_chunks([valid_chunk], [valid_vector])


@pytest.mark.asyncio
async def test_upsert_rejects_mismatched_counts(
    manager: QdrantManager,
    valid_chunk: dict,
    valid_vector: list[float],
) -> None:
    manager.client = SimpleNamespace()

    with pytest.raises(ValueError, match="does not match"):
        await manager.upsert_chunks([valid_chunk], [valid_vector, valid_vector])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field,value",
    [
        ("user_id", ""),
        ("workspace_id", None),
        ("document_id", ""),
        ("chunk_index", -1),
        ("chunk_index", True),
        ("chunk_index", "0"),
    ],
)
async def test_upsert_rejects_invalid_metadata(
    manager: QdrantManager,
    valid_chunk: dict,
    valid_vector: list[float],
    field: str,
    value,
) -> None:
    chunk = {**valid_chunk, field: value}
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        create_payload_index=AsyncMock(),
    )

    with pytest.raises(ValueError):
        await manager.upsert_chunks([chunk], [valid_vector])


@pytest.mark.asyncio
async def test_upsert_rejects_invalid_vector(
    manager: QdrantManager,
    valid_chunk: dict,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        create_payload_index=AsyncMock(),
    )

    with pytest.raises(ValueError, match="Invalid vector dimension"):
        await manager.upsert_chunks([valid_chunk], [[1.0, 2.0]])


@pytest.mark.asyncio
async def test_upsert_writes_deterministic_point(
    manager: QdrantManager,
    valid_chunk: dict,
    valid_vector: list[float],
) -> None:
    client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        create_payload_index=AsyncMock(),
        upsert=AsyncMock(),
    )
    manager.client = client

    await manager.upsert_chunks([valid_chunk], [valid_vector])
    first_point = client.upsert.await_args.kwargs["points"][0]

    await manager.upsert_chunks([valid_chunk], [valid_vector])
    second_point = client.upsert.await_args.kwargs["points"][0]

    assert first_point.id == second_point.id
    assert first_point.payload == valid_chunk
    assert first_point.vector == valid_vector


@pytest.mark.asyncio
async def test_search_requires_client(
    manager: QdrantManager,
    valid_vector: list[float],
) -> None:
    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.search(
            user_id="user_1",
            workspace_id="workspace_1",
            query_vector=valid_vector,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"user_id": "", "workspace_id": "workspace_1"},
        {"user_id": "user_1", "workspace_id": ""},
        {"user_id": "user_1", "workspace_id": "workspace_1", "limit": 0},
        {"user_id": "user_1", "workspace_id": "workspace_1", "limit": 101},
        {"user_id": "user_1", "workspace_id": "workspace_1", "score_threshold": 1.1},
        {"user_id": "user_1", "workspace_id": "workspace_1", "score_threshold": float("nan")},
        {"user_id": "user_1", "workspace_id": "workspace_1", "document_ids": [""]},
    ],
)
async def test_search_rejects_invalid_arguments(
    manager: QdrantManager,
    valid_vector: list[float],
    kwargs: dict,
) -> None:
    manager.client = SimpleNamespace()

    arguments = {
        "user_id": "user_1",
        "workspace_id": "workspace_1",
        "query_vector": valid_vector,
    }
    arguments.update(kwargs)

    with pytest.raises(ValueError):
        await manager.search(**arguments)


@pytest.mark.asyncio
async def test_search_empty_document_filter_returns_empty(
    manager: QdrantManager,
    valid_vector: list[float],
) -> None:
    manager.client = SimpleNamespace(query_points=AsyncMock())

    result = await manager.search(
        user_id="user_1",
        workspace_id="workspace_1",
        query_vector=valid_vector,
        document_ids=[],
    )

    assert result == []
    manager.client.query_points.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_returns_payload_and_score(
    manager: QdrantManager,
    valid_vector: list[float],
) -> None:
    manager.client = SimpleNamespace(
        query_points=AsyncMock(
            return_value=SimpleNamespace(
                points=[
                    SimpleNamespace(payload={"text": "Hello"}, score=0.95),
                    SimpleNamespace(payload=None, score=0.75),
                ]
            )
        )
    )

    result = await manager.search(
        user_id="user_1",
        workspace_id="workspace_1",
        query_vector=valid_vector,
        document_ids=["doc_1"],
        file_type="pdf",
        score_threshold=0.5,
    )

    assert result == [
        {"text": "Hello", "score": 0.95},
        {"score": 0.75},
    ]

    call_kwargs = manager.client.query_points.await_args.kwargs
    assert call_kwargs["limit"] == 8
    assert call_kwargs["score_threshold"] == 0.5
    assert call_kwargs["with_payload"] is True
    assert call_kwargs["with_vectors"] is False


@pytest.mark.asyncio
async def test_delete_requires_client(
    manager: QdrantManager,
) -> None:
    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.delete_document_chunks(
            user_id="user_1",
            document_id="doc_1",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id,document_id",
    [("", "doc_1"), ("user_1", "")],
)
async def test_delete_rejects_empty_identifiers(
    manager: QdrantManager,
    user_id: str,
    document_id: str,
) -> None:
    manager.client = SimpleNamespace()

    with pytest.raises(ValueError, match="required"):
        await manager.delete_document_chunks(
            user_id=user_id,
            document_id=document_id,
        )


@pytest.mark.asyncio
async def test_delete_missing_collection_is_noop(
    manager: QdrantManager,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=False),
        delete=AsyncMock(),
    )

    await manager.delete_document_chunks(
        user_id="user_1",
        document_id="doc_1",
    )

    manager.client.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_uses_user_and_document_filter(
    manager: QdrantManager,
) -> None:
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        delete=AsyncMock(),
    )

    await manager.delete_document_chunks(
        user_id="user_1",
        document_id="doc_1",
    )

    manager.client.delete.assert_awaited_once()
    call_kwargs = manager.client.delete.await_args.kwargs
    assert call_kwargs["collection_name"] == "test_chunks"
    assert call_kwargs["wait"] is True


@pytest.mark.asyncio
async def test_connect_rejects_invalid_vector_size(
    manager: QdrantManager,
) -> None:
    settings = Settings.model_construct(
        embedding_dimension=0,
        qdrant_collection_name="test_chunks",
        qdrant_use_memory=True,
    )

    with pytest.raises(ValueError, match="must be positive"):
        await manager.connect(settings)
