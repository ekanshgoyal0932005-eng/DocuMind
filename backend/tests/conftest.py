from __future__ import annotations

import io
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import fitz
import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.api.deps import get_ai_service, get_database
from app.core.config import Settings
from app.core.security import CurrentUser, get_current_user
from app.db.mongodb import mongo_manager
from app.db.qdrant import qdrant_manager
from app.main import create_app


class FakeAIService:
    """Deterministic AI stub for fast, network-free backend tests."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def has_key_for_model(self, model: str | None = None) -> bool:
        return True

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        import hashlib
        import re

        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.settings.embedding_dimension
            tokens = re.findall(r"[a-z0-9]+", text.lower())
            for tok in tokens:
                digest = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
                vec[digest % self.settings.embedding_dimension] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            vectors.append([v / norm for v in vec])
        return vectors

    async def complete_json(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 3000,
    ) -> dict[str, Any]:
        sys_msg = messages[0]["content"].lower()
        if "executive_summary" in sys_msg:
            return {
                "executive_summary": "Both documents cover quarterly operational metrics.",
                "similarities": ["Focus on Q3 revenue growth."],
                "differences": ["Document A targets EMEA while Document B targets APAC."],
                "matrix": [
                    {
                        "dimension": "Target Region",
                        "values": {"Doc 1": "EMEA", "Doc 2": "APAC"},
                    }
                ],
                "recommendation": "Adopt combined regional budget.",
            }
        if "comprehension questions" in sys_msg:
            return {
                "questions": [
                    {
                        "type": "multiple_choice",
                        "question": "What was the primary revenue growth metric?",
                        "options": ["15%", "24%", "32%", "40%"],
                        "correct_answer": "24%",
                        "explanation": "Page 1 states revenue grew by 24% YoY.",
                        "page_number": 1,
                    }
                ]
            }
        if "people" in sys_msg and "organizations" in sys_msg:
            return {
                "people": ["Alice Vance (CFO)"],
                "organizations": ["DocuMind Corp"],
                "dates": ["2026-10-15"],
                "amounts": ["$4.2M"],
                "locations": ["San Francisco"],
                "key_terms": ["Annual Recurring Revenue"],
                "action_items": ["Finalize Q4 forecast"],
            }
        return {
            "overview": "This document details Q3 financial performance and strategic roadmap.",
            "key_points": ["Revenue increased 24% YoY.", "Customer retention reached 96%."],
            "topics": ["Finance", "Strategy", "Growth"],
        }

    async def stream_complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        for token in ["Based on ", "the report [1], ", "revenue grew by 24% YoY."]:
            yield token


@pytest.fixture()
def sample_pdf_bytes() -> bytes:
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "DocuMind Q3 Financial Report.\n"
        "Alice Vance (CFO) reported revenue grew by 24% YoY to $4.2M in San Francisco.\n"
        "Customer retention reached 96% across enterprise workspaces.",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Page 2 Operational Roadmap.\n"
        "Next quarter action item: Finalize Q4 forecast by 2026-10-15.",
    )
    return doc.tobytes()


@pytest.fixture()
def sample_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Engineering Architecture Spec", level=1)
    doc.add_paragraph(
        "DocuMind uses FastAPI, MongoDB, and Qdrant for hybrid document intelligence."
    )
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Component"
    table.cell(0, 1).text = "Role"
    table.cell(1, 0).text = "Qdrant"
    table.cell(1, 1).text = "Vector Retrieval"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture()
def test_client(tmp_path: Path):
    settings = Settings(
        app_env="test",
        local_storage_path=tmp_path / "storage",
        qdrant_use_memory=True,
        embedding_dimension=64,
        enable_ocr=False,
    )

    mock_mongo = AsyncMongoMockClient()
    mock_db = mock_mongo["documind_test"]
    fake_ai = FakeAIService(settings)
    active_user = {
        "user": CurrentUser(user_id="user_alpha", email="alpha@test.dev", full_name="Alpha")
    }

    mongo_manager.db = mock_db
    app = create_app(settings)
    app.dependency_overrides[get_database] = lambda: mock_db
    app.dependency_overrides[get_ai_service] = lambda: fake_ai
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]

    # Override settings dependency in routes that call get_settings directly
    from app.core.config import get_settings as orig_get_settings

    app.dependency_overrides[orig_get_settings] = lambda: settings

    # Avoid real TCP MongoDB connection attempt during unit tests
    async def _noop_connect(_settings):
        mongo_manager.db = mock_db

    orig_connect = mongo_manager.connect
    mongo_manager.connect = _noop_connect
    try:
        with TestClient(app) as client:
            qdrant_manager.vector_size = settings.embedding_dimension
            yield client, active_user, mock_db
    finally:
        mongo_manager.connect = orig_connect
