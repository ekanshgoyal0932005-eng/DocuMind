
from __future__ import annotations

import logging
import math
import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient, models

from app.core.config import Settings

logger = logging.getLogger(__name__)


class QdrantManager:
    """Manages async Qdrant vector operations with strict ownership filters."""

    def __init__(self) -> None:
        self.client: AsyncQdrantClient | None = None
        self.collection_name: str = "documind_chunks"
        self.vector_size: int = 768
        self._last_settings: Settings | None = None

    async def connect(self, settings: Settings) -> None:
        await self.disconnect()

        self._last_settings = settings
        self.collection_name = settings.qdrant_collection_name
        self.vector_size = settings.embedding_dimension

        if self.vector_size <= 0:
            raise ValueError("Qdrant embedding dimension must be positive.")

        if settings.qdrant_use_memory:
            client = AsyncQdrantClient(location=":memory:")
        else:
            client = AsyncQdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key or None,
                timeout=10.0,
            )

        self.client = client

        try:
            await client.get_collections()
            await self.ensure_collection()

            logger.info(
                "Connected to Qdrant collection '%s'",
                self.collection_name,
            )

        except Exception:
            logger.exception("Qdrant initialization failed.")
            await client.close()
            self.client = None
            raise RuntimeError(
                "Qdrant connection or collection initialization failed."
            ) from None

    async def ensure_collection(self) -> None:
        if self.client is None:
            raise RuntimeError("Qdrant client is not initialized.")

        exists = await self.client.collection_exists(self.collection_name)

        if not exists:
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE,
                ),
            )
        else:
            get_collection = getattr(self.client, "get_collection", None)
            if callable(get_collection):
                info = await get_collection(self.collection_name)
                vectors_cfg = getattr(getattr(getattr(info, "config", None), "params", None), "vectors", None)
                existing_size = getattr(vectors_cfg, "size", None)
                if existing_size is None and isinstance(vectors_cfg, dict) and vectors_cfg:
                    first_cfg = next(iter(vectors_cfg.values()))
                    existing_size = getattr(first_cfg, "size", None)
                if isinstance(existing_size, int) and existing_size != self.vector_size:
                    raise RuntimeError(
                        f"Qdrant collection '{self.collection_name}' vector size ({existing_size}) "
                        f"does not match configured embedding dimension ({self.vector_size})."
                    )

        for field_name in (
            "user_id",
            "workspace_id",
            "document_id",
            "file_type",
        ):
            try:
                await self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                    wait=True,
                )
            except Exception:
                logger.debug(
                    "Payload index initialization skipped for '%s'.",
                    field_name,
                    exc_info=True,
                )

    async def disconnect(self) -> None:
        if self.client is not None:
            await self.client.close()

        self.client = None

    async def _try_reconnect(self) -> None:
        """Attempt lazy reconnection only if a prior connect(settings) configured this manager."""
        if self.client is not None or self._last_settings is None:
            return
        try:
            await self.connect(self._last_settings)
        except Exception:
            logger.warning("Lazy Qdrant reconnect attempt failed.")

    async def ping(self) -> dict[str, Any]:
        await self._try_reconnect()
        if self.client is None:
            return {
                "connected": False,
                "error": "Qdrant client not initialized.",
            }

        try:
            collections = await self.client.get_collections()
            return {
                "connected": True,
                "collections": len(collections.collections),
            }

        except Exception:
            logger.warning("Qdrant health check failed.")
            return {
                "connected": False,
                "error": "Qdrant is unavailable.",
            }

    def _validate_vector(self, vector: list[float]) -> None:
        if len(vector) != self.vector_size:
            raise ValueError(
                f"Invalid vector dimension: expected {self.vector_size}, "
                f"received {len(vector)}."
            )

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            for value in vector
        ):
            raise ValueError("Vector contains invalid numeric values.")

    async def upsert_chunks(
        self,
        chunks: list[dict[str, Any]],
        vectors: list[list[float]],
    ) -> None:
        if not chunks:
            if vectors:
                raise ValueError(
                    "Vectors supplied without corresponding chunks."
                )
            return

        if self.client is None:
            await self._try_reconnect()
        if self.client is None:
            raise RuntimeError("Qdrant client is not initialized.")

        if len(chunks) != len(vectors):
            raise ValueError(
                "Chunk count does not match embedding vector count."
            )

        await self.ensure_collection()

        points: list[models.PointStruct] = []

        for chunk, vector in zip(chunks, vectors, strict=True):
            self._validate_vector(vector)

            required_fields = (
                "user_id",
                "workspace_id",
                "document_id",
                "chunk_index",
            )

            if any(
                chunk.get(field) is None or chunk.get(field) == ""
                for field in required_fields
            ):
                raise ValueError(
                    "Chunk is missing required ownership metadata."
                )

            chunk_index = chunk["chunk_index"]

            if (
                not isinstance(chunk_index, int)
                or isinstance(chunk_index, bool)
                or chunk_index < 0
            ):
                raise ValueError("Chunk index must be a non-negative integer.")

            point_identity = (
                f"{chunk['user_id']}:"
                f"{chunk['workspace_id']}:"
                f"{chunk['document_id']}:"
                f"{chunk_index}"
            )

            point_id = str(
                uuid.uuid5(uuid.NAMESPACE_DNS, point_identity)
            )

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=chunk,
                )
            )

        batch_size = 100

        for index in range(0, len(points), batch_size):
            await self.client.upsert(
                collection_name=self.collection_name,
                points=points[index : index + batch_size],
                wait=True,
            )

    async def search(
        self,
        *,
        user_id: str,
        workspace_id: str,
        query_vector: list[float],
        document_ids: list[str] | None = None,
        file_type: str | None = None,
        limit: int = 8,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        if self.client is None:
            await self._try_reconnect()
        if self.client is None:
            raise RuntimeError("Qdrant client is not initialized.")

        if not user_id or not workspace_id:
            raise ValueError("User ID and workspace ID are required.")

        if limit < 1 or limit > 100:
            raise ValueError("Search limit must be between 1 and 100.")

        if score_threshold is not None and (
            not math.isfinite(score_threshold)
            or score_threshold < -1.0
            or score_threshold > 1.0
        ):
            raise ValueError(
                "Cosine score threshold must be between -1 and 1."
            )

        self._validate_vector(query_vector)

        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="user_id",
                match=models.MatchValue(value=user_id),
            ),
            models.FieldCondition(
                key="workspace_id",
                match=models.MatchValue(value=workspace_id),
            ),
        ]

        if document_ids is not None:
            if not document_ids:
                return []

            if any(not doc_id for doc_id in document_ids):
                raise ValueError("Document IDs cannot be empty.")

            must_conditions.append(
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchAny(any=document_ids),
                )
            )

        if file_type:
            must_conditions.append(
                models.FieldCondition(
                    key="file_type",
                    match=models.MatchValue(value=file_type),
                )
            )

        response = await self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=models.Filter(must=must_conditions),
            limit=limit,
            score_threshold=score_threshold,
            with_payload=True,
            with_vectors=False,
        )

        results: list[dict[str, Any]] = []

        for point in response.points:
            payload = dict(point.payload or {})
            payload["score"] = float(point.score)
            results.append(payload)

        return results

    async def delete_document_chunks(
        self,
        *,
        user_id: str,
        document_id: str,
    ) -> None:
        if self.client is None:
            await self._try_reconnect()
        if self.client is None:
            raise RuntimeError("Qdrant client is not initialized.")

        if not user_id or not document_id:
            raise ValueError("User ID and document ID are required.")

        exists = await self.client.collection_exists(self.collection_name)

        if not exists:
            return

        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="user_id",
                            match=models.MatchValue(value=user_id),
                        ),
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        ),
                    ]
                )
            ),
            wait=True,
        )


qdrant_manager = QdrantManager()


def get_qdrant() -> QdrantManager:
    return qdrant_manager
