from app.services.extractors.base import BaseExtractor, ExtractedSegment
from app.services.extractors.docx import DOCXExtractor
from app.services.extractors.pdf import PDFExtractor
from app.services.extractors.txt import TXTExtractor


def get_extractor(extension: str) -> BaseExtractor:
    """Return the appropriate extractor for the given file extension."""
    ext = extension.lower()
    if ext == ".pdf":
        return PDFExtractor()
    if ext == ".docx":
        return DOCXExtractor()
    if ext == ".txt":
        return TXTExtractor()
    raise ValueError(f"No extractor available for extension '{extension}'")


__all__ = [
    "BaseExtractor",
    "ExtractedSegment",
    "PDFExtractor",
    "DOCXExtractor",
    "TXTExtractor",
    "get_extractor",
]
