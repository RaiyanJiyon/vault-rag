from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ExtractedSegment:
    """Represents a discrete text block extracted from a document with location metadata."""

    text: str
    page_number: int | None = None
    section: str | None = None


class BaseExtractor:
    """Base interface for all document format extractors."""

    def extract(self, file_path: Path) -> list[ExtractedSegment]:
        raise NotImplementedError
