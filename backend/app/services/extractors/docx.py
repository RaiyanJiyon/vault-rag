from pathlib import Path

import docx

from app.services.extractors.base import BaseExtractor, ExtractedSegment


class DOCXExtractor(BaseExtractor):
    """Extract text from DOCX files detecting heading styles as sections."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        doc = docx.Document(str(file_path))
        segments: list[ExtractedSegment] = []
        current_section: str | None = None

        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue

            # Detect headings
            if paragraph.style and paragraph.style.name.startswith("Heading"):
                current_section = text
                continue

            segments.append(
                ExtractedSegment(
                    text=text,
                    page_number=None,
                    section=current_section,
                )
            )

        return segments
