import zipfile
from pathlib import Path

import docx

from app.services.extractors.base import BaseExtractor, ExtractedSegment

MAX_DOCX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024


class DOCXExtractor(BaseExtractor):
    """Extract paragraphs and tables from DOCX files while enforcing ZIP-bomb size guards."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        with zipfile.ZipFile(file_path, "r") as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError("DOCX uncompressed content exceeds safety limit")

        doc = docx.Document(str(file_path))
        segments: list[ExtractedSegment] = []
        current_section: str | None = None

        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue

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

        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    segments.append(
                        ExtractedSegment(
                            text=row_text,
                            page_number=None,
                            section=current_section,
                        )
                    )

        return segments
