import re
from dataclasses import dataclass

from app.services.extractors.base import ExtractedSegment

PLACEHOLDER_PATTERN = re.compile(r"<[A-Z0-9_]+_\d+>")


@dataclass(slots=True)
class ChunkData:
    """Represents a chunk prepared for database storage."""

    chunk_index: int
    text: str
    page_number: int | None = None
    section: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    token_count: int = 0
    segment_index: int = 0


def _adjust_end_for_placeholders(text: str, start: int, end: int) -> int:
    """Ensure a split boundary never cuts inside a `<TYPE_N>` redaction placeholder."""
    for match in PLACEHOLDER_PATTERN.finditer(text, max(0, start), min(len(text), end + 32)):
        if match.start() < end < match.end():
            if match.start() > start:
                return match.start()
            return match.end()
    return end


def _snap_end_to_whitespace(text: str, start: int, end: int, chunk_size: int) -> int:
    """Snap window end backwards to whitespace if at least 60% into the chunk."""
    last_space = text.rfind(" ", start, end)
    last_newline = text.rfind("\n", start, end)
    split_at = max(last_space, last_newline)
    if split_at > start + (chunk_size * 0.6):
        end = split_at
    return _adjust_end_for_placeholders(text, start, end)


def _compute_next_start(text: str, start: int, end: int, chunk_overlap: int) -> int:
    """Advance window start relative to actual emitted `end` without skipping text."""
    next_start = end - chunk_overlap
    if next_start <= start:
        return end
    if next_start > 0 and not text[next_start - 1].isspace():
        candidates = [pos + 1 for sep in (" ", "\n") if (pos := text.find(sep, next_start, end)) != -1]
        if candidates and min(candidates) < end:
            return min(candidates)
    return next_start


def split_text_with_overlap(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[tuple[str, int, int]]:
    """
    Split a single string into overlapping windows, snapping to whitespace where possible
    without skipping text or cutting redaction placeholders.
    Returns list of (chunk_text, char_start, char_end).
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be strictly less than chunk_size and non-negative")

    if not text:
        return []

    if len(text) <= chunk_size:
        return [(text, 0, len(text))]

    chunks: list[tuple[str, int, int]] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            end = _snap_end_to_whitespace(text, start, end, chunk_size)

        chunk_str = text[start:end].strip()
        if chunk_str:
            chunks.append((chunk_str, start, end))

        if end >= text_len:
            break

        start = _compute_next_start(text, start, end, chunk_overlap)

    return chunks


def chunk_segments(
    segments: list[ExtractedSegment],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[ChunkData]:
    """
    Chunk extracted document segments while preserving page numbers, section headers,
    and character offsets. Assigns sequential chunk_index across the document.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be strictly less than chunk_size and non-negative")

    all_chunks: list[ChunkData] = []
    current_index = 0

    for seg_idx, segment in enumerate(segments):
        text = segment.text.strip()
        if not text:
            continue

        raw_chunks = split_text_with_overlap(
            text=text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        for chunk_text, char_start, char_end in raw_chunks:
            # Approximate tokens (~4 characters per token)
            token_count = max(1, len(chunk_text) // 4)

            all_chunks.append(
                ChunkData(
                    chunk_index=current_index,
                    text=chunk_text,
                    page_number=segment.page_number,
                    section=segment.section,
                    char_start=char_start,
                    char_end=char_end,
                    token_count=token_count,
                    segment_index=seg_idx,
                )
            )
            current_index += 1

    return all_chunks
