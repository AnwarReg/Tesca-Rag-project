"""Shared chunking strategies for PDF ingestion and offline evaluation."""

import re
from dataclasses import dataclass


CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
WORD_CHUNK_SIZE = 170
WORD_CHUNK_OVERLAP = 25
# Development results favor page-bounded sections for ranking and prompt size.
DEFAULT_STRATEGY = "section"
STRATEGIES = ("character", "words", "section")

# Numbered headings in the extracted training manuals mark coherent sections.
SECTION_HEADING = re.compile(r"^[ \t]*\d+(?:\.\d+)*\.[ \t]+\S", re.MULTILINE)


@dataclass(frozen=True)
class ChunkData:
    content: str
    page_start: int | None
    page_end: int | None


def _character_spans(text: str) -> list[tuple[int, int]]:
    # Retain the original overlapping windows, including the final short window.
    return [
        (start, min(start + CHUNK_SIZE, len(text)))
        for start in range(0, len(text), CHUNK_SIZE - CHUNK_OVERLAP)
        if text[start : start + CHUNK_SIZE].strip()
    ]


def baseline_chunk(text: str) -> list[str]:
    """Return exactly the original character chunks for baseline comparisons."""
    return [text[start:end] for start, end in _character_spans(text)]


def _word_spans(text: str) -> list[tuple[int, int]]:
    # Whitespace-delimited words approximate token count without a model-specific
    # tokenizer, and original offsets preserve punctuation and page attribution.
    words = list(re.finditer(r"\S+", text))
    step = WORD_CHUNK_SIZE - WORD_CHUNK_OVERLAP
    return [
        (words[start].start(), words[min(start + WORD_CHUNK_SIZE, len(words)) - 1].end())
        for start in range(0, len(words), step)
    ]


def _section_spans(text: str) -> list[tuple[int, int]]:
    # Keep a document's introductory title attached to its first numbered section.
    headings = list(SECTION_HEADING.finditer(text))
    boundaries = [0, *(heading.start() for heading in headings[1:]), len(text)]
    spans = []
    for start, end in zip(boundaries, boundaries[1:]):
        # Cap very long sections using the same character window and overlap as
        # the baseline. Smaller sections are emitted whole, without fragmenting them.
        if end - start <= CHUNK_SIZE:
            if text[start:end].strip():
                spans.append((start, end))
        else:
            spans.extend((start + left, start + right) for left, right in _character_spans(text[start:end]))
    return spans


def chunk_pages(
    pages: list[tuple[int | None, str]], strategy: str = DEFAULT_STRATEGY
) -> list[ChunkData]:
    """Chunk extracted pages and retain physical page ranges where available."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unsupported chunking strategy: {strategy}")

    if strategy == "section":
        # A section never crosses a physical page boundary, preserving precision
        # for page-level references even when a heading repeats on later pages.
        return [
            ChunkData(text[start:end], page, page)
            for page, text in pages
            for start, end in _section_spans(text)
        ]

    # Reproduce the old newline join while recording the offsets of each page,
    # allowing an unchanged baseline chunk to retain its actual page range.
    text = "\n".join(content for _, content in pages)
    page_spans = []
    offset = 0
    for page, content in pages:
        page_spans.append((page, offset, offset + len(content)))
        offset += len(content) + 1

    # Map character and word windows back to the exact extracted page ranges.
    spans = _character_spans(text) if strategy == "character" else _word_spans(text)
    chunks = []
    for start, end in spans:
        intersecting = [
            page
            for page, page_start, page_end in page_spans
            if page_start < end and page_end > start and page_start < page_end
        ]
        page_start = intersecting[0] if intersecting else None
        page_end = intersecting[-1] if intersecting else None
        chunks.append(ChunkData(text[start:end], page_start, page_end))
    return chunks
