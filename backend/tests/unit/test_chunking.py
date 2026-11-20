import pytest

from app.services.chunking import chunk_segments, split_text_with_overlap
from app.services.extractors.base import ExtractedSegment


def test_split_text_under_size() -> None:
    text = "Short sentence."
    chunks = split_text_with_overlap(text, chunk_size=100, chunk_overlap=20)
    assert len(chunks) == 1
    assert chunks[0] == ("Short sentence.", 0, 15)


def test_split_text_with_sliding_window() -> None:
    text = "Word1 " * 200  # 1200 characters
    chunks = split_text_with_overlap(text, chunk_size=300, chunk_overlap=50)

    assert len(chunks) > 1
    for chunk_text, start, end in chunks:
        assert len(chunk_text) <= 300
        assert start < end


def test_chunk_segments_metadata_preservation() -> None:
    segments = [
        ExtractedSegment(text="Page one text content.", page_number=1, section=None),
        ExtractedSegment(text="Page two text content.", page_number=2, section="HR Policy"),
    ]

    chunks = chunk_segments(segments, chunk_size=500, chunk_overlap=50)

    assert len(chunks) == 2

    assert chunks[0].chunk_index == 0
    assert chunks[0].text == "Page one text content."
    assert chunks[0].page_number == 1
    assert chunks[0].section is None
    assert chunks[0].token_count > 0

    assert chunks[1].chunk_index == 1
    assert chunks[1].text == "Page two text content."
    assert chunks[1].page_number == 2
    assert chunks[1].section == "HR Policy"
    assert chunks[1].token_count > 0


def test_chunk_segments_invalid_overlap() -> None:
    segments = [ExtractedSegment(text="Test text", page_number=1)]
    with pytest.raises(ValueError) as exc:
        chunk_segments(segments, chunk_size=100, chunk_overlap=100)
    assert "strictly less" in str(exc.value)


def test_chunk_segments_empty_input() -> None:
    segments = [
        ExtractedSegment(text="  "),
        ExtractedSegment(text=""),
    ]
    chunks = chunk_segments(segments)
    assert chunks == []
