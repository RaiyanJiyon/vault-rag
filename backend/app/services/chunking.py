from dataclasses import dataclass

from app.services.extractors.base import ExtractedSegment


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


def split_text_with_overlap(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[tuple[str, int, int]]:
    """
    Split a single string into overlapping windows, snapping to whitespace where possible.
    Returns list of (chunk_text, char_start, char_end).
    """
    if not text:
        return []

    if len(text) <= chunk_size:
        return [(text, 0, len(text))]

    chunks: list[tuple[str, int, int]] = []
    start = 0
    text_len = len(text)
    step = chunk_size - chunk_overlap

    while start < text_len:
        end = min(start + chunk_size, text_len)

        # If not at the very end of text, snap backwards to nearest whitespace to keep words whole
        if end < text_len:
            last_space = text.rfind(" ", start, end)
            last_newline = text.rfind("\n", start, end)
            split_at = max(last_space, last_newline)
            # Only snap if reasonable boundary found (at least 60% into the chunk)
            if split_at > start + (chunk_size * 0.6):
                end = split_at

        chunk_str = text[start:end].strip()
        if chunk_str:
            chunks.append((chunk_str, start, end))

        if end >= text_len:
            break

        start += step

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
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be strictly less than chunk_size")

    all_chunks: list[ChunkData] = []
    current_index = 0

    for segment in segments:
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
                )
            )
            current_index += 1

    return all_chunks
