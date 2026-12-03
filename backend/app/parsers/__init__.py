
"""Modular document parser registry and implementations."""

from app.parsers.base import (
    BaseParser,
    ParsedDocument,
    ParsedPage,
    ParserRegistry,
)
from app.parsers.docx_parser import DocxParser
from app.parsers.pdf_parser import PdfParser


def create_default_registry(
    *,
    enable_ocr: bool = True,
    max_pdf_pages: int = 1000,
    words_per_docx_page: int = 450,
) -> ParserRegistry:
    """Create the default registry with PDF and DOCX parsers."""

    registry = ParserRegistry()

    registry.register(
        "pdf",
        PdfParser(
            enable_ocr=enable_ocr,
            max_pages=max_pdf_pages,
        ),
    )
    registry.register(
        "docx",
        DocxParser(words_per_page=words_per_docx_page),
    )

    return registry


__all__ = [
    "BaseParser",
    "ParsedDocument",
    "ParsedPage",
    "ParserRegistry",
    "PdfParser",
    "DocxParser",
    "create_default_registry",
]
