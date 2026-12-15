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
        para_map = {p._element: p for p in doc.paragraphs}
        table_map = {t._element: t for t in doc.tables}

        for child in doc.element.body:
            if child in para_map:
                paragraph = para_map[child]
                text = paragraph.text.strip()
                if not text:
                    continue

                if paragraph.style and paragraph.style.name and paragraph.style.name.startswith("Heading"):
                    current_section = text
                    continue

                segments.append(
                    ExtractedSegment(
                        text=text,
                        page_number=None,
                        section=current_section,
                    )
                )
            elif child in table_map:
                table = table_map[child]
                rows_text: list[str] = []
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        rows_text.append(row_text)
                if rows_text:
                    segments.append(
                        ExtractedSegment(
                            text="\n".join(rows_text),
                            page_number=None,
                            section=current_section,
                        )
                    )

        return segments
