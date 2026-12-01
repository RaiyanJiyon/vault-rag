from pathlib import Path

from pypdf import PdfReader

from app.services.extractors.base import BaseExtractor, ExtractedSegment

MAX_PDF_PAGES = 1000


class PDFExtractor(BaseExtractor):
    """Extract text from PDF files preserving 1-based page numbers and closing handles cleanly."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        segments: list[ExtractedSegment] = []

        with file_path.open("rb") as f:
            reader = PdfReader(f)
            if getattr(reader, "is_encrypted", False):
                raise ValueError("Encrypted PDF documents are not supported")

            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES})")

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
