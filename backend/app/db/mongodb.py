
from __future__ import annotations

import inspect
import logging
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING

from app.core.config import Settings

logger = logging.getLogger(__name__)


class MongoManager:
    """Manages the async MongoDB client, database and indexes."""

    def __init__(self) -> None:
        self.client: AsyncIOMotorClient | None = None
        self.db: AsyncIOMotorDatabase | None = None

    async def connect(self, settings: Settings) -> None:
        if self.client is not None:
            await self.disconnect()

        client = AsyncIOMotorClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=15000,
            retryWrites=True,
        )

        self.client = client
        self.db = client[settings.mongodb_db_name]

        try:
            # Verify that MongoDB is reachable before initializing indexes.
            await client.admin.command("ping")

            await self.ensure_indexes()

            logger.info(
                "Connected to MongoDB database '%s'",
                settings.mongodb_db_name,
            )

        except Exception:
            logger.exception("MongoDB initialization failed.")

            client.close()
            self.client = None
            self.db = None

            raise RuntimeError(
                "MongoDB connection or index initialization failed."
            ) from None

    async def ensure_indexes(self) -> None:
        if self.db is None:
            raise RuntimeError("MongoDB database is not initialized.")

        # Workspace lookup and uniqueness.
        await self.db.workspaces.create_index(
            [
                ("user_id", ASCENDING),
                ("slug", ASCENDING),
            ],
            unique=True,
        )

        # Document listing by workspace and creation date.
        await self.db.documents.create_index(
            [
                ("user_id", ASCENDING),
                ("workspace_id", ASCENDING),
                ("created_at", DESCENDING),
            ]
        )

        # Document hash lookup scoped to its owner and workspace.
        await self.db.documents.create_index(
            [
                ("user_id", ASCENDING),
                ("workspace_id", ASCENDING),
                ("sha256", ASCENDING),
            ]
        )

        # Chat thread listing.
        await self.db.chat_threads.create_index(
            [
                ("user_id", ASCENDING),
                ("workspace_id", ASCENDING),
                ("updated_at", DESCENDING),
            ]
        )

        # Chat message lookup scoped to user and thread.
        await self.db.chat_messages.create_index(
            [
                ("user_id", ASCENDING),
                ("thread_id", ASCENDING),
                ("created_at", ASCENDING),
            ]
        )

        # Comparison history.
        await self.db.comparisons.create_index(
            [
                ("user_id", ASCENDING),
                ("workspace_id", ASCENDING),
                ("created_at", DESCENDING),
            ]
        )

        # Quiz lookup by owner, workspace and document.
        await self.db.quizzes.create_index(
            [
                ("user_id", ASCENDING),
                ("workspace_id", ASCENDING),
                ("document_id", ASCENDING),
            ]
        )

        # Activity logs and Knowledge Impact Radar scans (safe with partial test mocks).
        for collection_name, keys in (
            (
                "activity_logs",
                [
                    ("user_id", ASCENDING),
                    ("workspace_id", ASCENDING),
                    ("created_at", DESCENDING),
                ],
            ),
            (
                "radar_scans",
                [
                    ("user_id", ASCENDING),
                    ("workspace_id", ASCENDING),
                    ("created_at", DESCENDING),
                ],
            ),
        ):
            collection = getattr(self.db, collection_name, None)
            if collection is not None:
                res = collection.create_index(keys)
                if inspect.isawaitable(res):
                    await res

        logger.info("MongoDB indexes initialized successfully.")

    async def disconnect(self) -> None:
        if self.client is not None:
            self.client.close()

        self.client = None
        self.db = None

        logger.info("MongoDB connection closed.")

    async def ping(self) -> dict[str, Any]:
        if self.client is None:
            return {
                "connected": False,
                "error": "MongoDB client not initialized.",
            }

        try:
            await self.client.admin.command("ping")
            return {"connected": True}

        except Exception:
            logger.warning("MongoDB health check failed.")

            return {
                "connected": False,
                "error": "MongoDB is unavailable.",
            }


mongo_manager = MongoManager()


def get_db() -> AsyncIOMotorDatabase:
    if mongo_manager.db is None:
        raise RuntimeError("MongoDB database is not initialized.")

    return mongo_manager.db
