from pathlib import Path

import docx
import pytest

from app.services.extractors import (
    DOCXExtractor,
    PDFExtractor,
    TXTExtractor,
    get_extractor,
)


def test_txt_extractor(tmp_path: Path) -> None:
    txt_file = tmp_path / "document.txt"
    txt_file.write_text("Hello VaultRAG!\nThis is a plain text document.", encoding="utf-8")

    extractor = TXTExtractor()
    segments = extractor.extract(txt_file)

    assert len(segments) == 1
    assert "Hello VaultRAG!" in segments[0].text
    assert segments[0].page_number is None
    assert segments[0].section is None


def test_txt_extractor_empty_file(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   \n  ", encoding="utf-8")

    extractor = TXTExtractor()
    segments = extractor.extract(empty_file)

    assert segments == []


def test_docx_extractor(tmp_path: Path) -> None:
    docx_file = tmp_path / "policy.docx"
    doc = docx.Document()
    doc.add_heading("Section 1: Access Control", level=1)
    doc.add_paragraph("All employees must use MFA.")
    doc.add_heading("Section 2: Data Retention", level=1)
    doc.add_paragraph("Logs are kept for 90 days.")
    doc.add_paragraph("Backups are encrypted.")
    doc.save(str(docx_file))

    extractor = DOCXExtractor()
    segments = extractor.extract(docx_file)

    assert len(segments) == 3
    assert segments[0].section == "Section 1: Access Control"
    assert segments[0].text == "All employees must use MFA."
    assert segments[1].section == "Section 2: Data Retention"
    assert segments[1].text == "Logs are kept for 90 days."
    assert segments[2].section == "Section 2: Data Retention"
    assert segments[2].text == "Backups are encrypted."


def test_docx_extractor_preserves_table_section_order(tmp_path: Path) -> None:
    docx_file = tmp_path / "tables.docx"
    doc = docx.Document()
    doc.add_heading("Leave Policy", level=1)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Type"
    table.cell(0, 1).text = "Days"
    table.cell(1, 0).text = "Annual"
    table.cell(1, 1).text = "25"
    doc.add_heading("Security Policy", level=1)
    doc.add_paragraph("Use hardware keys.")
    doc.save(str(docx_file))

    segments = DOCXExtractor().extract(docx_file)
    assert len(segments) == 2
    assert segments[0].section == "Leave Policy"
    assert "Type | Days\nAnnual | 25" in segments[0].text
    assert segments[1].section == "Security Policy"


def test_pdf_extractor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_file = tmp_path / "handbook.pdf"
    pdf_file.write_bytes(b"%PDF-1.7 mock data")

    class MockPage:
        def __init__(self, text: str) -> None:
            self._text = text

        def extract_text(self) -> str:
            return self._text

    class MockPdfReader:
        def __init__(self, _: str) -> None:
            self.pages = [
                MockPage("Page 1: Welcome to VaultRAG"),
                MockPage("Page 2: Security Guidelines"),
                MockPage("   "),  # Empty page should be omitted
            ]

    monkeypatch.setattr("app.services.extractors.pdf.PdfReader", MockPdfReader)

    extractor = PDFExtractor()
    segments = extractor.extract(pdf_file)

    assert len(segments) == 2
    assert segments[0].page_number == 1
    assert "Page 1: Welcome" in segments[0].text
    assert segments[1].page_number == 2
    assert "Page 2: Security Guidelines" in segments[1].text


def test_get_extractor_factory() -> None:
    assert isinstance(get_extractor(".pdf"), PDFExtractor)
    assert isinstance(get_extractor(".docx"), DOCXExtractor)
    assert isinstance(get_extractor(".txt"), TXTExtractor)
    assert isinstance(get_extractor(".PDF"), PDFExtractor)

    with pytest.raises(ValueError) as exc:
        get_extractor(".unknown")
    assert "No extractor available" in str(exc.value)
