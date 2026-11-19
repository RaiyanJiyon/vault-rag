import io

import pytest
from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.services.validation import validate_uploaded_file


@pytest.mark.asyncio
async def test_validate_valid_pdf() -> None:
    content = b"%PDF-1.7 sample pdf content"
    file = UploadFile(
        filename="report.pdf",
        file=io.BytesIO(content),
        headers={"content-type": "application/pdf"},
    )
    result = await validate_uploaded_file(file)
    assert result.filename == "report.pdf"
    assert result.mime_type == "application/pdf"
    assert result.extension == ".pdf"
    assert result.file_size == len(content)


@pytest.mark.asyncio
async def test_validate_valid_docx() -> None:
    content = b"PK\x03\x04sample docx content"
    file = UploadFile(
        filename="contract.docx",
        file=io.BytesIO(content),
        headers={"content-type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    )
    result = await validate_uploaded_file(file)
    assert result.filename == "contract.docx"
    assert result.extension == ".docx"


@pytest.mark.asyncio
async def test_validate_valid_txt() -> None:
    content = b"This is a plain text file for ingestion."
    file = UploadFile(
        filename="notes.txt",
        file=io.BytesIO(content),
        headers={"content-type": "text/plain"},
    )
    result = await validate_uploaded_file(file)
    assert result.filename == "notes.txt"
    assert result.extension == ".txt"


@pytest.mark.asyncio
async def test_validate_unsupported_extension() -> None:
    content = b"echo 'malicious script'"
    file = UploadFile(
        filename="script.sh",
        file=io.BytesIO(content),
        headers={"content-type": "text/plain"},
    )
    with pytest.raises(HTTPException) as exc_info:
        await validate_uploaded_file(file)
    assert exc_info.value.status_code == 415
    assert "Unsupported file type" in exc_info.value.detail


@pytest.mark.asyncio
async def test_validate_mismatched_magic_bytes() -> None:
    content = b"NOT_A_REAL_PDF_HEADER"
    file = UploadFile(
        filename="fake.pdf",
        file=io.BytesIO(content),
        headers={"content-type": "application/pdf"},
    )
    with pytest.raises(HTTPException) as exc_info:
        await validate_uploaded_file(file)
    assert exc_info.value.status_code == 415
    assert "signature" in exc_info.value.detail


@pytest.mark.asyncio
async def test_validate_empty_file() -> None:
    file = UploadFile(
        filename="empty.txt",
        file=io.BytesIO(b""),
        headers={"content-type": "text/plain"},
    )
    with pytest.raises(HTTPException) as exc_info:
        await validate_uploaded_file(file)
    assert exc_info.value.status_code == 400
    assert "empty" in exc_info.value.detail


@pytest.mark.asyncio
async def test_validate_oversized_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "max_file_size_bytes", 100)
    oversized_content = b"%PDF-" + b"X" * 200
    file = UploadFile(
        filename="large.pdf",
        file=io.BytesIO(oversized_content),
        headers={"content-type": "application/pdf"},
    )
    with pytest.raises(HTTPException) as exc_info:
        await validate_uploaded_file(file)
    assert exc_info.value.status_code == 413
    assert "exceeds maximum limit" in exc_info.value.detail
