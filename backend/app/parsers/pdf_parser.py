
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import fitz

from app.parsers.base import BaseParser, ParsedDocument, ParsedPage

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 1000
MAX_OCR_PIXELS = 20_000_000
OCR_DPI = 150


class PdfParser(BaseParser):
    """Extracts PDF text with bounded OCR resource usage."""

    def __init__(
        self,
        *,
        enable_ocr: bool = True,
        ocr_min_chars: int = 35,
        max_pages: int = MAX_PDF_PAGES,
    ) -> None:
        if ocr_min_chars < 0:
            raise ValueError("ocr_min_chars cannot be negative.")

        if max_pages < 1:
            raise ValueError("max_pages must be positive.")

        self.enable_ocr = enable_ocr
        self.ocr_min_chars = ocr_min_chars
        self.max_pages = max_pages
        self._ocr_engine: Any = None

    def _get_ocr_engine(self) -> Any:
        if self._ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._ocr_engine = RapidOCR()

        return self._ocr_engine

    def _run_ocr_on_page(self, page: fitz.Page) -> str:
        """Run OCR only when the rendered image stays within memory limits."""

        rect = page.rect

        if rect.width <= 0 or rect.height <= 0:
            return ""

        scale = OCR_DPI / 72
        estimated_pixels = rect.width * scale * rect.height * scale

        if estimated_pixels > MAX_OCR_PIXELS:
            logger.warning(
                "OCR skipped for oversized PDF page %d.",
                page.number + 1,
            )
            return ""

        pix = page.get_pixmap(
            dpi=OCR_DPI,
            colorspace=fitz.csRGB,
            alpha=False,
        )

        if pix.width * pix.height > MAX_OCR_PIXELS:
            logger.warning(
                "OCR skipped because rendered page exceeds pixel limit."
            )
            return ""

        img_bytes = pix.tobytes("png")
        engine = self._get_ocr_engine()

        result, _ = engine(img_bytes)

        if not result:
            return ""

        lines = [
            str(item[1])
            for item in result
            if len(item) >= 2 and item[1]
        ]

        return "\n".join(lines).strip()

    def parse(self, file_path: Path) -> ParsedDocument:
        pages: list[ParsedPage] = []
        total_words = 0
        ocr_applied = False

        try:
            with fitz.open(str(file_path)) as doc:
                if doc.is_encrypted:
                    raise ValueError("Encrypted PDF files are not supported.")

                if doc.page_count < 1:
                    raise ValueError("PDF contains no pages.")

                if doc.page_count > self.max_pages:
                    raise ValueError(
                        f"PDF exceeds the maximum page limit of {self.max_pages}."
                    )

                raw_meta = doc.metadata or {}
                metadata = {
                    key: str(value)[:1000]
                    for key, value in raw_meta.items()
                    if value and isinstance(value, (str, int))
                }

                for idx, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    used_ocr = False

                    if self.enable_ocr and len(text) < self.ocr_min_chars:
                        try:
                            ocr_text = self._run_ocr_on_page(page)

                            if len(ocr_text) > len(text):
                                text = ocr_text
                                used_ocr = True
                                ocr_applied = True

                        except Exception:
                            logger.warning(
                                "OCR fallback failed on PDF page %d.",
                                idx,
                                exc_info=True,
                            )

                    total_words += len(text.split())

                    pages.append(
                        ParsedPage(
                            page_number=idx,
                            text=text,
                            ocr_used=used_ocr,
                        )
                    )

        except (fitz.FileDataError, fitz.FileNotFoundError) as exc:
            raise ValueError("PDF file is invalid or cannot be opened.") from exc

        return ParsedDocument(
            pages=pages,
            page_count=len(pages),
            word_count=total_words,
            ocr_applied=ocr_applied,
            metadata=metadata,
        )
