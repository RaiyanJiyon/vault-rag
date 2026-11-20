from pathlib import Path

from pypdf import PdfReader

from app.services.extractors.base import BaseExtractor, ExtractedSegment


class PDFExtractor(BaseExtractor):
    """Extract text from PDF files preserving 1-based page numbers."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        reader = PdfReader(str(file_path))
        segments: list[ExtractedSegment] = []

        for idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            cleaned = text.strip()
            if cleaned:
                segments.append(
                    ExtractedSegment(
                        text=cleaned,
                        page_number=idx,
                        section=None,
                    )
                )

        return segments
