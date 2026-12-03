
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from pymongo import ASCENDING, DESCENDING

from app.core.config import Settings
from app.db import mongodb


def make_settings() -> Settings:
    return Settings.model_construct(
        mongodb_uri="mongodb://localhost:27017",
        mongodb_db_name="documind_test",
    )


def make_mongo_mocks():
    client = MagicMock()
    database = MagicMock()

    client.__getitem__.return_value = database
    client.admin.command = AsyncMock(return_value={"ok": 1})

    collections = [
        "workspaces",
        "documents",
        "chat_threads",
        "chat_messages",
        "comparisons",
        "quizzes",
    ]

    for name in collections:
        collection = MagicMock()
        collection.create_index = AsyncMock(return_value="index_name")
        setattr(database, name, collection)

    return client, database


def test_mongo_manager_initial_state():
    manager = mongodb.MongoManager()

    assert manager.client is None
    assert manager.db is None


def test_get_db_rejects_uninitialized_database(monkeypatch):
    manager = mongodb.MongoManager()
    monkeypatch.setattr(mongodb, "mongo_manager", manager)

    with pytest.raises(
        RuntimeError,
        match="MongoDB database is not initialized",
    ):
        mongodb.get_db()


def test_get_db_returns_initialized_database(monkeypatch):
    manager = mongodb.MongoManager()
    database = MagicMock()
    manager.db = database

    monkeypatch.setattr(mongodb, "mongo_manager", manager)

    assert mongodb.get_db() is database


def test_ensure_indexes_rejects_uninitialized_database():
    manager = mongodb.MongoManager()

    with pytest.raises(
        RuntimeError,
        match="MongoDB database is not initialized",
    ):
        asyncio.run(manager.ensure_indexes())


def test_ensure_indexes_creates_all_indexes():
    manager = mongodb.MongoManager()
    client, database = make_mongo_mocks()
    manager.client = client
    manager.db = database

    asyncio.run(manager.ensure_indexes())

    assert database.workspaces.create_index.await_count == 1
    assert database.documents.create_index.await_count == 2
    assert database.chat_threads.create_index.await_count == 1
    assert database.chat_messages.create_index.await_count == 1
    assert database.comparisons.create_index.await_count == 1
    assert database.quizzes.create_index.await_count == 1

    database.workspaces.create_index.assert_awaited_once_with(
        [
            ("user_id", ASCENDING),
            ("slug", ASCENDING),
        ],
        unique=True,
    )

    database.documents.create_index.assert_has_awaits(
        [
            call(
                [
                    ("user_id", ASCENDING),
                    ("workspace_id", ASCENDING),
                    ("created_at", DESCENDING),
                ]
            ),
            call(
                [
                    ("user_id", ASCENDING),
                    ("workspace_id", ASCENDING),
                    ("sha256", ASCENDING),
                ]
            ),
        ],
        any_order=True,
    )

    database.chat_threads.create_index.assert_awaited_once_with(
        [
            ("user_id", ASCENDING),
            ("workspace_id", ASCENDING),
            ("updated_at", DESCENDING),
        ]
    )

    database.chat_messages.create_index.assert_awaited_once_with(
        [
            ("user_id", ASCENDING),
            ("thread_id", ASCENDING),
            ("created_at", ASCENDING),
        ]
    )

    database.comparisons.create_index.assert_awaited_once_with(
        [
            ("user_id", ASCENDING),
            ("workspace_id", ASCENDING),
            ("created_at", DESCENDING),
        ]
    )

    database.quizzes.create_index.assert_awaited_once_with(
        [
            ("user_id", ASCENDING),
            ("workspace_id", ASCENDING),
            ("document_id", ASCENDING),
        ]
    )


def test_disconnect_closes_client_and_clears_state():
    manager = mongodb.MongoManager()
    client, database = make_mongo_mocks()
    manager.client = client
    manager.db = database

    asyncio.run(manager.disconnect())

    client.close.assert_called_once_with()
    assert manager.client is None
    assert manager.db is None


def test_disconnect_without_client():
    manager = mongodb.MongoManager()

    asyncio.run(manager.disconnect())

    assert manager.client is None
    assert manager.db is None


def test_ping_without_client():
    manager = mongodb.MongoManager()

    result = asyncio.run(manager.ping())

    assert result == {
        "connected": False,
        "error": "MongoDB client not initialized.",
    }


def test_ping_success():
    manager = mongodb.MongoManager()
    client, _ = make_mongo_mocks()
    manager.client = client

    result = asyncio.run(manager.ping())

    assert result == {"connected": True}
    client.admin.command.assert_awaited_once_with("ping")


def test_ping_failure():
    manager = mongodb.MongoManager()
    client, _ = make_mongo_mocks()
    client.admin.command = AsyncMock(
        side_effect=ConnectionError("database offline")
    )
    manager.client = client

    result = asyncio.run(manager.ping())

    assert result == {
        "connected": False,
        "error": "MongoDB is unavailable.",
    }


def test_connect_success(monkeypatch):
    manager = mongodb.MongoManager()
    client, database = make_mongo_mocks()
    constructor = MagicMock(return_value=client)

    monkeypatch.setattr(
        mongodb,
        "AsyncIOMotorClient",
        constructor,
    )

    asyncio.run(manager.connect(make_settings()))

    constructor.assert_called_once_with(
        "mongodb://localhost:27017",
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        socketTimeoutMS=15000,
        retryWrites=True,
    )

    client.admin.command.assert_awaited_once_with("ping")
    assert manager.client is client
    assert manager.db is database

    assert database.workspaces.create_index.await_count == 1
    assert database.documents.create_index.await_count == 2
    assert database.chat_threads.create_index.await_count == 1
    assert database.chat_messages.create_index.await_count == 1
    assert database.comparisons.create_index.await_count == 1
    assert database.quizzes.create_index.await_count == 1


def test_connect_closes_client_when_ping_fails(monkeypatch):
    manager = mongodb.MongoManager()
    client, _ = make_mongo_mocks()
    client.admin.command = AsyncMock(
        side_effect=ConnectionError("database offline")
    )

    monkeypatch.setattr(
        mongodb,
        "AsyncIOMotorClient",
        MagicMock(return_value=client),
    )

    with pytest.raises(
        RuntimeError,
        match="MongoDB connection or index initialization failed",
    ):
        asyncio.run(manager.connect(make_settings()))

    client.close.assert_called_once_with()
    assert manager.client is None
    assert manager.db is None


def test_connect_closes_client_when_index_creation_fails(monkeypatch):
    manager = mongodb.MongoManager()
    client, database = make_mongo_mocks()

    database.workspaces.create_index = AsyncMock(
        side_effect=RuntimeError("index creation failed")
    )

    monkeypatch.setattr(
        mongodb,
        "AsyncIOMotorClient",
        MagicMock(return_value=client),
    )

    with pytest.raises(
        RuntimeError,
        match="MongoDB connection or index initialization failed",
    ):
        asyncio.run(manager.connect(make_settings()))

    client.close.assert_called_once_with()
    assert manager.client is None
    assert manager.db is None


def test_connect_disconnects_existing_connection_before_reconnecting(
    monkeypatch,
):
    manager = mongodb.MongoManager()
    old_client, _ = make_mongo_mocks()
    new_client, new_database = make_mongo_mocks()

    manager.client = old_client
    manager.db = MagicMock()

    constructor = MagicMock(return_value=new_client)
    monkeypatch.setattr(
        mongodb,
        "AsyncIOMotorClient",
        constructor,
    )

    asyncio.run(manager.connect(make_settings()))

    old_client.close.assert_called_once_with()
    assert manager.client is new_client
    assert manager.db is new_database
    constructor.assert_called_once()


def test_connect_clears_state_after_reconnect_failure(monkeypatch):
    manager = mongodb.MongoManager()
    old_client, _ = make_mongo_mocks()
    new_client, _ = make_mongo_mocks()

    new_client.admin.command = AsyncMock(
        side_effect=ConnectionError("database offline")
    )

    manager.client = old_client
    manager.db = MagicMock()

    monkeypatch.setattr(
        mongodb,
        "AsyncIOMotorClient",
        MagicMock(return_value=new_client),
    )

    with pytest.raises(RuntimeError):
        asyncio.run(manager.connect(make_settings()))

    old_client.close.assert_called_once_with()
    new_client.close.assert_called_once_with()
    assert manager.client is None
    assert manager.db is None
