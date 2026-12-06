import re
from dataclasses import dataclass, field

import pymupdf

from app.core.config import settings


@dataclass(frozen=True)
class ParsedChunk:
    """Single text chunk extracted from a PDF page with provenance metadata."""

    chunk_index: int
    page_number: int
    content: str
    token_count: int
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedDocument:
    """Full parsed result for a PDF file."""

    page_count: int
    chunks: list[ParsedChunk]


def _clean_page_text(raw_text: str) -> str:
    """Strip NUL bytes and normalize excessive whitespace while keeping paragraph breaks."""
    no_nul = raw_text.replace("\x00", "")
    normalized_lines = [re.sub(r"[ \t]+", " ", line).strip() for line in no_nul.splitlines()]
    collapsed = "\n".join(normalized_lines)
    return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def _estimate_tokens(text: str) -> int:
    """Approximate token count for budget tracking without external tokenizer overhead."""
    return max(1, len(text.split()))


def _find_split_end(text: str, start: int, max_end: int) -> int:
    """Choose a natural split boundary near max_end (paragraph, newline, sentence, or space)."""
    if max_end >= len(text):
        return len(text)

    window_start = start + max(1, (max_end - start) // 2)
    for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
        idx = text.rfind(sep, window_start, max_end)
        if idx != -1:
            return idx + len(sep)
    return max_end


def split_page_text(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[tuple[str, int, int]]:
    """Split a single page's cleaned text into overlapping segments with char offsets."""
    if not text:
        return []

    segments: list[tuple[str, int, int]] = []
    start = 0
    length = len(text)

    while start < length:
        target_end = min(start + chunk_size, length)
        end = _find_split_end(text, start, target_end)
        segment = text[start:end].strip()
        if segment:
            segments.append((segment, start, end))
        if end >= length:
            break
        next_start = max(start + 1, end - chunk_overlap)
        start = next_start

    return segments


def parse_pdf_bytes(
    pdf_bytes: bytes,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> ParsedDocument:
    """Extract per-page text from PDF bytes and chunk it with page provenance."""
    effective_chunk_size = chunk_size or settings.chunk_size
    effective_overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap

    chunks: list[ParsedChunk] = []
    chunk_index = 0

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        for page_idx, page in enumerate(doc, start=1):
            cleaned = _clean_page_text(page.get_text("text"))
            if not cleaned:
                continue
            for segment, char_start, char_end in split_page_text(
                cleaned, effective_chunk_size, effective_overlap
            ):
                chunks.append(
                    ParsedChunk(
                        chunk_index=chunk_index,
                        page_number=page_idx,
                        content=segment,
                        token_count=_estimate_tokens(segment),
                        metadata={"char_start": char_start, "char_end": char_end},
                    )
                )
                chunk_index += 1

    return ParsedDocument(page_count=page_count, chunks=chunks)
