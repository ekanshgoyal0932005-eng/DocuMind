
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

from docx import Document as DocxDocument
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsers.base import BaseParser, ParsedDocument, ParsedPage

logger = logging.getLogger(__name__)

MAX_DOCX_ENTRIES = 2000
MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_DOCX_ENTRY_BYTES = 50 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
MAX_DOCUMENT_CHARS = 5_000_000
MAX_DOCUMENT_BLOCKS = 50_000
MAX_TABLE_ROWS = 10_000
MAX_TABLE_CELLS_PER_ROW = 200
MAX_CELL_CHARS = 10_000


class DocxParser(BaseParser):
    """Extracts paragraphs, headings, and Markdown tables from DOCX files."""

    def __init__(self, words_per_page: int = 450) -> None:
        if words_per_page < 1:
            raise ValueError("words_per_page must be positive.")

        self.words_per_page = words_per_page

    @staticmethod
    def _validate_archive(file_path: Path) -> None:
        """Validate DOCX ZIP structure and resource limits before parsing."""

        try:
            with zipfile.ZipFile(file_path) as archive:
                entries = archive.infolist()

                if len(entries) > MAX_DOCX_ENTRIES:
                    raise ValueError("DOCX contains too many archive entries.")

                total_size = 0

                for entry in entries:
                    if entry.is_dir():
                        continue

                    if entry.file_size > MAX_DOCX_ENTRY_BYTES:
                        raise ValueError("DOCX contains an oversized archive entry.")

                    total_size += entry.file_size

                    if total_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                        raise ValueError("DOCX exceeds the uncompressed size limit.")

                    if entry.file_size > 0:
                        if entry.compress_size == 0:
                            raise ValueError("DOCX contains an invalid compressed entry.")

                        ratio = entry.file_size / entry.compress_size

                        if ratio > MAX_COMPRESSION_RATIO:
                            raise ValueError("DOCX compression ratio exceeds the limit.")

                if "word/document.xml" not in archive.namelist():
                    raise ValueError("Invalid DOCX: document content is missing.")

        except zipfile.BadZipFile as exc:
            raise ValueError("DOCX file is corrupt or invalid.") from exc

    @staticmethod
    def _table_to_markdown(table: Table) -> str:
        rows_md: list[str] = []
        rows = table.rows

        if len(rows) > MAX_TABLE_ROWS:
            raise ValueError("DOCX table exceeds the row limit.")

        for row_idx, row in enumerate(rows):
            if len(row.cells) > MAX_TABLE_CELLS_PER_ROW:
                raise ValueError("DOCX table exceeds the column limit.")

            cells = [
                cell.text.replace("\n", " ").strip()[:MAX_CELL_CHARS]
                for cell in row.cells
            ]

            rows_md.append("| " + " | ".join(cells) + " |")

            if row_idx == 0:
                rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")

        return "\n".join(rows_md)

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_archive(file_path)

        try:
            doc = DocxDocument(str(file_path))
        except (PackageNotFoundError, KeyError, ValueError) as exc:
            raise ValueError("DOCX file could not be parsed.") from exc

        blocks: list[tuple[str, str]] = []
        current_section = ""
        total_chars = 0

        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                text = para.text.strip()

                if not text:
                    continue

                style_name = (
                    (para.style.name or "").lower() if para.style else ""
                )

                if "heading" in style_name or style_name.startswith("title"):
                    current_section = text
                    block_text = f"## {text}"
                else:
                    block_text = text

            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                block_text = self._table_to_markdown(table)

                if not block_text.strip():
                    continue
            else:
                continue

            total_chars += len(block_text)

            if total_chars > MAX_DOCUMENT_CHARS:
                raise ValueError("DOCX exceeds the maximum extracted text limit.")

            if len(blocks) >= MAX_DOCUMENT_BLOCKS:
                raise ValueError("DOCX contains too many content blocks.")

            blocks.append((current_section, block_text))

        pages: list[ParsedPage] = []
        buffer: list[str] = []
        buffer_words = 0
        page_section = ""
        total_words = 0

        for section, block_text in blocks:
            word_count = len(block_text.split())
            total_words += word_count

            if not page_section and section:
                page_section = section

            buffer.append(block_text)
            buffer_words += word_count

            if buffer_words >= self.words_per_page:
                pages.append(
                    ParsedPage(
                        page_number=len(pages) + 1,
                        text="\n\n".join(buffer),
                        ocr_used=False,
                        section_title=page_section,
                    )
                )

                buffer = []
                buffer_words = 0
                page_section = section

            if len(pages) >= MAX_DOCUMENT_BLOCKS:
                raise ValueError("DOCX produces too many logical pages.")

        if buffer or not pages:
            pages.append(
                ParsedPage(
                    page_number=len(pages) + 1,
                    text="\n\n".join(buffer).strip(),
                    ocr_used=False,
                    section_title=page_section,
                )
            )

        props = doc.core_properties
        metadata = {
            key: str(value)[:1000]
            for key, value in {
                "title": props.title,
                "author": props.author,
                "subject": props.subject,
            }.items()
            if value
        }

        logger.info(
            "DOCX parsed successfully: pages=%d, words=%d",
            len(pages),
            total_words,
        )

        return ParsedDocument(
            pages=pages,
            page_count=len(pages),
            word_count=total_words,
            ocr_applied=False,
            metadata=metadata,
        )
