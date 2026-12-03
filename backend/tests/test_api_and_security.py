
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.parsers import create_default_registry
from app.parsers.chunker import chunk_document
from app.services.storage_service import StorageService


def test_storage_validates_pdf_and_docx(
    tmp_path: Path, sample_pdf_bytes: bytes, sample_docx_bytes: bytes
):
    settings = Settings(local_storage_path=tmp_path / "storage", max_upload_size_mb=1)
    storage = StorageService(settings)

    assert (
        storage.validate_upload(
            filename="report.pdf", content_type="application/pdf", data=sample_pdf_bytes
        )
        == "pdf"
    )
    assert (
        storage.validate_upload(filename="spec.docx", content_type=None, data=sample_docx_bytes)
        == "docx"
    )


def test_storage_rejects_spoofed_and_oversized_files(tmp_path: Path):
    settings = Settings(local_storage_path=tmp_path / "storage", max_upload_size_mb=1)
    storage = StorageService(settings)

    with pytest.raises(HTTPException) as exc:
        storage.validate_upload(
            filename="evil.pdf", content_type="application/pdf", data=b"<script>alert(1)</script>"
        )
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc_ext:
        storage.validate_upload(
            filename="script.exe", content_type="application/octet-stream", data=b"MZ123"
        )
    assert exc_ext.value.status_code == 415

    with pytest.raises(HTTPException) as exc_big:
        storage.validate_upload(
            filename="big.pdf",
            content_type="application/pdf",
            data=b"%PDF-" + b"A" * (2 * 1024 * 1024),
        )
    assert exc_big.value.status_code == 413


def test_storage_rejects_empty_and_malformed_docx(tmp_path: Path):
    storage = StorageService(Settings(local_storage_path=tmp_path / "storage"))

    with pytest.raises(HTTPException) as empty:
        storage.validate_upload(filename="empty.pdf", content_type=None, data=b"")
    assert empty.value.status_code == 400

    with pytest.raises(HTTPException) as malformed:
        storage.validate_upload(filename="broken.docx", content_type=None, data=b"PK\x03\x04broken")
    assert malformed.value.status_code == 400


def test_storage_rejects_docx_without_required_word_entries(tmp_path: Path):
    storage = StorageService(Settings(local_storage_path=tmp_path / "storage"))

    archive_data = __import__("io").BytesIO()
    with zipfile.ZipFile(archive_data, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("not-a-document.xml", "<document/>")

    with pytest.raises(HTTPException) as exc:
        storage.validate_upload(
            filename="invalid.docx",
            content_type=None,
            data=archive_data.getvalue(),
        )

    assert exc.value.status_code == 400


def test_storage_sanitizes_filenames_and_rejects_invalid_ids(tmp_path: Path):
    storage = StorageService(Settings(local_storage_path=tmp_path / "storage"))

    assert storage.sanitize_filename("../../my report?.pdf") == "my_report_.pdf"
    assert storage.sanitize_filename(r"..\..\secret.pdf") == "secret.pdf"
    assert storage.sanitize_filename("") == "document"

    with pytest.raises(HTTPException) as exc:
        storage.save_file(
            workspace_id="../outside",
            document_id="document-1",
            filename="report.pdf",
            data=b"content",
        )

    assert exc.value.status_code == 400


def test_storage_saves_and_replaces_file_atomically(tmp_path: Path):
    storage = StorageService(Settings(local_storage_path=tmp_path / "storage"))

    first_path = storage.save_file(
        workspace_id="workspace-1",
        document_id="document-1",
        filename="report.pdf",
        data=b"first version",
    )
    assert first_path.read_bytes() == b"first version"

    second_path = storage.save_file(
        workspace_id="workspace-1",
        document_id="document-1",
        filename="report.pdf",
        data=b"second version",
    )

    assert second_path == first_path
    assert second_path.read_bytes() == b"second version"
    assert not list(second_path.parent.glob(".upload-*.tmp"))


def test_storage_delete_is_scoped_to_document(tmp_path: Path):
    storage = StorageService(Settings(local_storage_path=tmp_path / "storage"))

    first = storage.save_file(
        workspace_id="workspace-1",
        document_id="document-1",
        filename="report.pdf",
        data=b"first",
    )
    second = storage.save_file(
        workspace_id="workspace-1",
        document_id="document-2",
        filename="report.pdf",
        data=b"second",
    )

    storage.delete_document_files(
        workspace_id="workspace-1",
        document_id="document-1",
    )

    assert not first.exists()
    assert second.exists()
    assert second.read_bytes() == b"second"


def test_storage_rejects_symlinked_document_directory(tmp_path: Path):
    storage_root = tmp_path / "storage"
    outside = tmp_path / "outside"
    outside.mkdir()

    storage = StorageService(Settings(local_storage_path=storage_root))

    workspace_dir = storage_root / "workspace-1"
    workspace_dir.mkdir()
    document_link = workspace_dir / "document-1"

    try:
        document_link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlinks are unavailable on this system.")

    with pytest.raises(HTTPException) as exc:
        storage.save_file(
            workspace_id="workspace-1",
            document_id="document-1",
            filename="report.pdf",
            data=b"should not escape storage",
        )

    assert exc.value.status_code == 400
    assert not (outside / "report.pdf").exists()


def test_pdf_and_docx_parsers_and_chunking(
    tmp_path: Path, sample_pdf_bytes: bytes, sample_docx_bytes: bytes
):
    registry = create_default_registry(enable_ocr=False)

    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(sample_pdf_bytes)
    parsed_pdf = registry.get("pdf").parse(pdf_path)

    assert parsed_pdf.page_count == 2
    assert "24% YoY" in parsed_pdf.pages[0].text
    assert "Finalize Q4 forecast" in parsed_pdf.pages[1].text

    pdf_chunks = chunk_document(parsed_pdf, chunk_size_tokens=120, overlap_tokens=20)
    assert len(pdf_chunks) >= 2
    assert {c.page_number for c in pdf_chunks} == {1, 2}

    docx_path = tmp_path / "sample.docx"
    docx_path.write_bytes(sample_docx_bytes)
    parsed_docx = registry.get("docx").parse(docx_path)

    assert parsed_docx.page_count >= 1
    assert "Engineering Architecture Spec" in parsed_docx.pages[0].text
    assert "| Component | Role |" in parsed_docx.pages[0].text
