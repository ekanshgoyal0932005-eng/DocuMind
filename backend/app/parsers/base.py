
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ParsedPage:
    """Extracted text and metadata for a single page or logical section."""

    page_number: int
    text: str
    ocr_used: bool = False
    section_title: str = ""

    def __post_init__(self) -> None:
        if self.page_number < 1:
            raise ValueError("page_number must be at least 1.")

        if not isinstance(self.text, str):
            raise TypeError("Page text must be a string.")

        if not isinstance(self.section_title, str):
            raise TypeError("section_title must be a string.")


@dataclass(slots=True)
class ParsedDocument:
    """Normalized output produced by any document parser."""

    pages: list[ParsedPage] = field(default_factory=list)
    page_count: int = 0
    word_count: int = 0
    ocr_applied: bool = False
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.page_count < 0:
            raise ValueError("page_count cannot be negative.")

        if self.word_count < 0:
            raise ValueError("word_count cannot be negative.")

        if self.page_count != len(self.pages):
            raise ValueError(
                "page_count must match the number of parsed pages."
            )

        if not all(isinstance(page, ParsedPage) for page in self.pages):
            raise TypeError("pages must contain ParsedPage instances.")

        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a dictionary.")

        if not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in self.metadata.items()
        ):
            raise TypeError("metadata keys and values must be strings.")

        if self.pages:
            page_numbers = [page.page_number for page in self.pages]

            if len(page_numbers) != len(set(page_numbers)):
                raise ValueError("Parsed page numbers must be unique.")

        actual_word_count = sum(
            len(page.text.split()) for page in self.pages
        )

        if self.word_count != actual_word_count:
            raise ValueError(
                "word_count does not match the extracted page text."
            )

        if self.ocr_applied and not any(page.ocr_used for page in self.pages):
            raise ValueError(
                "ocr_applied must be true when at least one page used OCR."
            )


class BaseParser(ABC):
    """Abstract base class for modular document format parsers."""

    @abstractmethod
    def parse(self, file_path: Path) -> ParsedDocument:
        """Extract normalized page-level text and metadata from a document."""


class ParserRegistry:
    """Maps supported file types to registered parser implementations."""

    def __init__(self) -> None:
        self._parsers: dict[str, BaseParser] = {}

    @staticmethod
    def _normalize_file_type(file_type: str) -> str:
        if not isinstance(file_type, str):
            raise TypeError("file_type must be a string.")

        key = file_type.strip().lower().lstrip(".")

        if not key or "/" in key or "\\" in key:
            raise ValueError("Invalid file type.")

        return key

    def register(self, file_type: str, parser: BaseParser) -> None:
        key = self._normalize_file_type(file_type)

        if not isinstance(parser, BaseParser):
            raise TypeError("parser must inherit from BaseParser.")

        if key in self._parsers:
            raise ValueError(f"Parser already registered for '{key}'.")

        self._parsers[key] = parser

    def get(self, file_type: str) -> BaseParser:
        key = self._normalize_file_type(file_type)

        if key not in self._parsers:
            raise ValueError(f"No parser registered for file type '{key}'.")

        return self._parsers[key]

    def supported_types(self) -> list[str]:
        return sorted(self._parsers.keys())
