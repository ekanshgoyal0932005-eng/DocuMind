from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import CurrentUser
from app.db.qdrant import QdrantManager
from app.models.schemas import RadarScanRequest
from app.services.ingestion_service import recover_stale_documents
from app.services.radar_service import RadarService


@pytest.mark.asyncio
async def test_qdrant_detects_existing_collection_dimension_mismatch() -> None:
    manager = QdrantManager()
    manager.collection_name = "documind_chunks"
    manager.vector_size = 768

    collection_info = SimpleNamespace(
        config=SimpleNamespace(
            params=SimpleNamespace(vectors=SimpleNamespace(size=1536))
        )
    )
    manager.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        get_collection=AsyncMock(return_value=collection_info),
        create_collection=AsyncMock(),
        create_payload_index=AsyncMock(),
    )

    with pytest.raises(RuntimeError, match="does not match configured embedding dimension"):
        await manager.ensure_collection()


@pytest.mark.asyncio
async def test_rate_limiter_enforces_limit_and_resets() -> None:
    limiter = SlidingWindowRateLimiter(window_seconds=60)
    await limiter.check(bucket="chat", subject="user-1", limit=2)
    await limiter.check(bucket="chat", subject="user-1", limit=2)

    with pytest.raises(HTTPException) as exc:
        await limiter.check(bucket="chat", subject="user-1", limit=2)
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"]

    # Different user is isolated
    await limiter.check(bucket="chat", subject="user-2", limit=2)


@pytest.mark.asyncio
async def test_recover_stale_documents_marks_interrupted_jobs() -> None:
    fake_db = SimpleNamespace(
        documents=SimpleNamespace(
            update_many=AsyncMock(return_value=SimpleNamespace(modified_count=2))
        )
    )
    count = await recover_stale_documents(fake_db)
    assert count == 2
    args = fake_db.documents.update_many.await_args.args
    assert "parsing" in args[0]["status"]["$in"]
    assert args[1]["$set"]["status"] == "failed"


def test_end_to_end_radar_activity_outline_and_isolation(
    test_client, sample_pdf_bytes: bytes, sample_docx_bytes: bytes
) -> None:
    client, active_user, _ = test_client

    ws_resp = client.get("/api/v1/workspaces")
    assert ws_resp.status_code == 200
    ws_id = ws_resp.json()[0]["id"]

    # Upload two documents
    pdf_up = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        files={"file": ("q3_report.pdf", sample_pdf_bytes, "application/pdf")},
    )
    assert pdf_up.status_code == 201
    pdf_id = pdf_up.json()["id"]

    docx_up = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        files={
            "file": (
                "roadmap.docx",
                sample_docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_up.status_code == 201
    docx_id = docx_up.json()["id"]

    # Detail includes outline, related_documents, and sets last_accessed_at
    detail = client.get(f"/api/v1/documents/{docx_id}")
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["last_accessed_at"] is not None
    assert len(detail_json["outline"]) >= 1
    assert any(r["id"] == pdf_id for r in detail_json["related_documents"])

    # Run Knowledge Impact Radar scan
    scan_resp = client.post(
        "/api/v1/radar/scan",
        json={"workspace_id": ws_id, "focus": "Financial alignment"},
    )
    assert scan_resp.status_code == 200
    scan = scan_resp.json()
    assert scan["scanned_documents"] == 2
    assert 0 <= scan["overall_score"] <= 100
    assert len(scan["axes"]) == 5
    assert len(scan["document_impacts"]) == 2

    latest_resp = client.get(f"/api/v1/radar/latest?workspace_id={ws_id}")
    assert latest_resp.status_code == 200
    assert latest_resp.json()["id"] == scan["id"]

    history_resp = client.get(f"/api/v1/radar/history?workspace_id={ws_id}")
    assert history_resp.status_code == 200
    assert len(history_resp.json()) >= 1

    # Dashboard stats include real radar summary, daily activity, breakdown, and activity feed
    stats_resp = client.get(f"/api/v1/workspaces/{ws_id}/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["file_type_breakdown"]["pdf"] == 1
    assert stats["file_type_breakdown"]["docx"] == 1
    assert len(stats["daily_activity"]) == 7
    assert stats["radar_summary"]["scan_id"] == scan["id"]
    assert len(stats["recent_activity"]) >= 3

    # Activity endpoint
    act_resp = client.get(f"/api/v1/workspaces/{ws_id}/activity")
    assert act_resp.status_code == 200
    assert any(a["category"] == "radar" for a in act_resp.json())

    # Cross-user isolation check
    active_user["user"] = CurrentUser(
        user_id="user_beta", email="beta@test.dev", full_name="Beta"
    )
    assert client.get(f"/api/v1/radar/latest?workspace_id={ws_id}").status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_id}/activity").status_code == 404
    assert (
        client.post("/api/v1/radar/scan", json={"workspace_id": ws_id}).status_code
        == 404
    )


@pytest.mark.asyncio
async def test_qdrant_lazy_reconnect_recovers_after_failed_initial_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings

    manager = QdrantManager()
    settings = Settings(app_env="test", qdrant_use_memory=True)
    attempts = 0

    class FlakyClient:
        async def get_collections(self):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ConnectionError("Qdrant cluster is waking up")
            return SimpleNamespace(collections=[])

        async def collection_exists(self, _name: str) -> bool:
            return True

        async def get_collection(self, _name: str):
            return SimpleNamespace(
                config=SimpleNamespace(
                    params=SimpleNamespace(
                        vectors=SimpleNamespace(size=settings.embedding_dimension)
                    )
                )
            )

        async def create_payload_index(self, **_kwargs):
            return None

        async def close(self):
            return None

    monkeypatch.setattr("app.db.qdrant.AsyncQdrantClient", lambda **_kw: FlakyClient())

    with pytest.raises(RuntimeError, match="Qdrant connection or collection initialization failed"):
        await manager.connect(settings)
    assert manager.client is None

    status = await manager.ping()
    assert status["connected"] is True
    assert manager.client is not None
    await manager.disconnect()


def test_app_startup_survives_qdrant_outage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.db import mongodb, qdrant
    from app.main import create_app

    settings = Settings(
        app_env="test",
        allow_dev_auth_fallback=True,
        local_storage_path=tmp_path,
    )

    monkeypatch.setattr(mongodb.mongo_manager, "connect", AsyncMock(return_value=None))
    monkeypatch.setattr(mongodb.mongo_manager, "disconnect", AsyncMock(return_value=None))
    monkeypatch.setattr(
        mongodb.mongo_manager,
        "ping",
        AsyncMock(return_value={"connected": True}),
    )
    monkeypatch.setattr(
        qdrant.qdrant_manager,
        "connect",
        AsyncMock(side_effect=RuntimeError("Qdrant suspended")),
    )
    monkeypatch.setattr(qdrant.qdrant_manager, "disconnect", AsyncMock(return_value=None))
    monkeypatch.setattr(
        qdrant.qdrant_manager,
        "ping",
        AsyncMock(return_value={"connected": False, "error": "Qdrant client not initialized."}),
    )

    app = create_app(settings)
    with TestClient(app) as test_client:
        resp = test_client.get("/api/v1/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "degraded"
        assert body["mongodb"]["connected"] is True
        assert body["qdrant"]["connected"] is False
