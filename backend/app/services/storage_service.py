
from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, status

from app.core.config import Settings

logger = logging.getLogger(__name__)

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

MAX_DOCX_ENTRIES = 2000
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_ENTRY_BYTES = 50 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200


class StorageService:
    """Validates uploaded files and persists them safely."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root = settings.local_storage_path.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        if not isinstance(filename, str):
            return "document"

        # Handle both Windows and Unix path separators.
        name = filename.replace("\\", "/").split("/")[-1].strip()

        if not name or name in {".", ".."}:
            return "document"

        sanitized = SAFE_FILENAME_RE.sub("_", name)
        sanitized = sanitized.strip("._")

        return sanitized[:160] or "document"

    @staticmethod
    def _validate_path_id(value: str, field_name: str) -> str:
        if not isinstance(value, str) or not SAFE_ID_RE.fullmatch(value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid {field_name}.",
            )

        return value

    @staticmethod
    def _validate_docx_archive(data: bytes) -> None:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()

                if len(entries) > MAX_DOCX_ENTRIES:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="DOCX contains too many archive entries.",
                    )

                total_size = 0
                names = set()

                for entry in entries:
                    names.add(entry.filename)

                    if entry.is_dir():
                        continue

                    if entry.file_size > MAX_DOCX_ENTRY_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="DOCX contains an oversized archive entry.",
                        )

                    total_size += entry.file_size

                    if total_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="DOCX exceeds the uncompressed size limit.",
                        )

                    if entry.file_size > 0:
                        if entry.compress_size == 0:
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Invalid DOCX compressed entry.",
                            )

                        ratio = entry.file_size / entry.compress_size

                        if ratio > MAX_COMPRESSION_RATIO:
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail="DOCX compression ratio exceeds the limit.",
                            )

                if (
                    "[Content_Types].xml" not in names
                    or "word/document.xml" not in names
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Archive is not a valid Word (.docx) document.",
                    )

        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Corrupted DOCX file.",
            ) from exc

    def validate_upload(
        self,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> Literal["pdf", "docx"]:
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )

        if len(data) > self.settings.max_upload_size_bytes:
            raise HTTPException(
                status_code=getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413),
                detail=(
                    f"File exceeds maximum allowed size of "
                    f"{self.settings.max_upload_size_mb} MB."
                ),
            )

        if not isinstance(filename, str) or not filename.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required.",
            )

        ext = Path(filename.replace("\\", "/").split("/")[-1]).suffix.lower().lstrip(".")

        if ext not in self.settings.allowed_extensions_set:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=(
                    f"Unsupported file extension '.{ext}'. "
                    "Only PDF and DOCX are supported."
                ),
            )

        if ext == "pdf":
            if not data[:1024].lstrip().startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid PDF file signature.",
                )

            return "pdf"

        if ext == "docx":
            if not data.startswith(b"PK\x03\x04"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid DOCX archive signature.",
                )

            self._validate_docx_archive(data)
            return "docx"

        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported document type.",
        )

    @staticmethod
    def compute_sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def _get_document_directory(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> Path:
        workspace_id = self._validate_path_id(workspace_id, "workspace ID")
        document_id = self._validate_path_id(document_id, "document ID")

        target_dir = self.root / workspace_id / document_id

        try:
            resolved = target_dir.resolve()

            if self.root not in resolved.parents:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid storage path.",
                )

            return resolved

        except (OSError, RuntimeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage path.",
            ) from exc

    def save_file(
        self,
        *,
        workspace_id: str,
        document_id: str,
        filename: str,
        data: bytes,
    ) -> Path:
        if not isinstance(data, bytes) or not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file data.",
            )

        safe_name = self.sanitize_filename(filename)
        target_dir = self._get_document_directory(
            workspace_id=workspace_id,
            document_id=document_id,
        )

        target_dir.mkdir(parents=True, exist_ok=True)

        # Re-resolve after directory creation to detect unexpected symlinks.
        target_dir = target_dir.resolve()

        if self.root not in target_dir.parents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage path.",
            )

        target_file = target_dir / safe_name
        temp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target_dir,
                prefix=".upload-",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                temp_file.write(data)
                temp_file.flush()
                os.fsync(temp_file.fileno())

            os.replace(temp_path, target_file)
            temp_path = None

            return target_file

        except OSError as exc:
            logger.error("Document file could not be saved.")

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to save uploaded document.",
            ) from exc

        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def delete_document_files(
        self,
        *,
        workspace_id: str,
        document_id: str,
    ) -> None:
        target_dir = self._get_document_directory(
            workspace_id=workspace_id,
            document_id=document_id,
        )

        if not target_dir.exists():
            return

        if target_dir.is_symlink() or self.root not in target_dir.resolve().parents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage path.",
            )

        try:
            shutil.rmtree(target_dir)
        except OSError as exc:
            logger.error("Document files could not be deleted.")

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to delete document files.",
            ) from exc
