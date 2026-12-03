
from __future__ import annotations

import re
from dataclasses import dataclass

from app.parsers.base import ParsedDocument

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


@dataclass(slots=True)
class TextChunk:
    chunk_index: int
    page_number: int
    section_title: str
    text: str
    char_start: int
    char_end: int


def _create_chunk(
    items: list[tuple[str, int, int]],
    *,
    chunk_index: int,
    page_number: int,
    section_title: str,
) -> TextChunk | None:
    if not items:
        return None

    start = items[0][1]
    end = items[-1][2]

    return TextChunk(
        chunk_index=chunk_index,
        page_number=page_number,
        section_title=section_title,
        text=" ".join(item[0] for item in items).strip(),
        char_start=start,
        char_end=end,
    )


def chunk_document(
    parsed: ParsedDocument,
    *,
    chunk_size_tokens: int = 450,
    overlap_tokens: int = 80,
) -> list[TextChunk]:
    """Split documents into overlapping, page-anchored chunks."""

    if chunk_size_tokens < 1:
        raise ValueError("chunk_size_tokens must be positive.")

    if overlap_tokens < 0:
        raise ValueError("overlap_tokens cannot be negative.")

    max_chars = max(400, chunk_size_tokens * 4)
    overlap_chars = min(overlap_tokens * 4, max_chars // 2)
    step = max(1, max_chars - overlap_chars)

    chunks: list[TextChunk] = []
    chunk_idx = 0

    for page in parsed.pages:
        # Preserve original page text so offsets remain page-relative.
        page_text = page.text

        if not page_text.strip():
            continue

        segments: list[tuple[str, int, int]] = []

        for match in SENTENCE_SPLIT_RE.finditer(page_text):
            raw_segment = match.group()
            segment = raw_segment.strip()

            if not segment:
                continue

            leading = len(raw_segment) - len(raw_segment.lstrip())
            trailing = len(raw_segment.rstrip())

            segments.append(
                (
                    segment,
                    match.start() + leading,
                    match.start() + trailing,
                )
            )

        # Include text that does not contain a sentence boundary.
        if not segments:
            start = len(page_text) - len(page_text.lstrip())
            end = len(page_text.rstrip())

            if start < end:
                segments = [(page_text[start:end], start, end)]

        current: list[tuple[str, int, int]] = []
        current_length = 0

        for segment, start, end in segments:
            if len(segment) > max_chars:
                chunk = _create_chunk(
                    current,
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    section_title=page.section_title,
                )

                if chunk is not None:
                    chunks.append(chunk)
                    chunk_idx += 1

                current = []
                current_length = 0

                position = start

                while position < end:
                    raw_end = min(position + max_chars, end)
                    piece_start = position
                    piece_end = raw_end

                    while (
                        piece_start < piece_end
                        and page_text[piece_start].isspace()
                    ):
                        piece_start += 1

                    while (
                        piece_end > piece_start
                        and page_text[piece_end - 1].isspace()
                    ):
                        piece_end -= 1

                    if piece_start < piece_end:
                        chunks.append(
                            TextChunk(
                                chunk_index=chunk_idx,
                                page_number=page.page_number,
                                section_title=page.section_title,
                                text=page_text[piece_start:piece_end],
                                char_start=piece_start,
                                char_end=piece_end,
                            )
                        )
                        chunk_idx += 1

                    if raw_end >= end:
                        break

                    position += step

                continue

            separator_length = 1 if current else 0

            if (
                current
                and current_length + separator_length + len(segment)
                > max_chars
            ):
                chunk = _create_chunk(
                    current,
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    section_title=page.section_title,
                )

                if chunk is not None:
                    chunks.append(chunk)
                    chunk_idx += 1

                overlap: list[tuple[str, int, int]] = []
                overlap_length = 0

                for item in reversed(current):
                    addition = len(item[0]) + (1 if overlap else 0)

                    if overlap_length + addition > overlap_chars:
                        break

                    overlap.insert(0, item)
                    overlap_length += addition

                current = overlap
                current_length = overlap_length

            current.append((segment, start, end))

            if len(current) == 1:
                current_length = len(segment)
            else:
                current_length += 1 + len(segment)

        chunk = _create_chunk(
            current,
            chunk_index=chunk_idx,
            page_number=page.page_number,
            section_title=page.section_title,
        )

        if chunk is not None:
            chunks.append(chunk)
            chunk_idx += 1

    return chunks
