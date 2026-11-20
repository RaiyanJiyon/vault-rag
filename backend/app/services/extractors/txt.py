from pathlib import Path

import charset_normalizer

from app.services.extractors.base import BaseExtractor, ExtractedSegment


class TXTExtractor(BaseExtractor):
    """Extract text from plain text files with automatic encoding detection."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        raw_bytes = file_path.read_bytes()
        detection = charset_normalizer.from_bytes(raw_bytes).best()
        text = str(detection) if detection else raw_bytes.decode("utf-8", errors="replace")

        cleaned = text.strip()
        if not cleaned:
            return []

        return [ExtractedSegment(text=cleaned, page_number=None, section=None)]
