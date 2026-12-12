import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

# Supported MIME types and extensions
ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}

# Magic byte signatures
MAGIC_BYTES: dict[str, bytes] = {
    ".pdf": b"%PDF-",
    ".docx": b"PK\x03\x04",
}

MAX_DOCX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # 200 MB zip-bomb ceiling
READ_CHUNK_BYTES = 64 * 1024
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(slots=True)
class ValidatedFile:
    filename: str
    file_size: int
    mime_type: str
    extension: str


def sanitize_filename(raw_filename: str) -> str:
    """Strip directory traversal components, control characters, and enforce safe length."""
    base = Path(raw_filename.replace("\\", "/")).name
    cleaned = _CONTROL_CHARS_RE.sub("", base).strip()
    if not cleaned or cleaned in {".", ".."} or len(cleaned) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )
    return cleaned


def _validate_docx_archive(source: IO[bytes] | bytes) -> None:
    """Verify OOXML structure and enforce an uncompressed size limit against ZIP bombs."""
    stream = io.BytesIO(source) if isinstance(source, bytes) else source
    try:
        with zipfile.ZipFile(stream) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="File content does not match expected .DOCX archive structure",
                )
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="DOCX uncompressed content exceeds safety limit",
                )
    except zipfile.BadZipFile as err:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match expected .DOCX signature",
        ) from err


async def validate_uploaded_file(file: UploadFile) -> ValidatedFile:
    """
    Validate an uploaded file by sanitized filename, extension, MIME type, magic bytes,
    incremental chunked size limit, and format integrity.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    safe_filename = sanitize_filename(file.filename)

    # Validate file extension
    ext = Path(safe_filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{ext}'. Allowed types: {', '.join(ALLOWED_EXTENSIONS.keys())}",
        )

    expected_mime = ALLOWED_EXTENSIONS[ext]

    # Validate MIME type header (allow text/plain with charset parameter)
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type != expected_mime:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Invalid MIME type '{file.content_type or ''}' for '{ext}'. Expected '{expected_mime}'",
        )

    # Stream file incrementally so oversized uploads fail fast without unbounded RAM buffering
    total_size = 0
    first_chunk = True

    while chunk := await file.read(READ_CHUNK_BYTES):
        total_size += len(chunk)
        if total_size > settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File size ({total_size} bytes) exceeds maximum limit ({settings.max_file_size_bytes} bytes)",
            )

        if first_chunk:
            first_chunk = False
            if ext in MAGIC_BYTES and not chunk.startswith(MAGIC_BYTES[ext]):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"File content does not match expected {ext.upper()} signature",
                )

        if ext == ".txt" and b"\x00" in chunk:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="File contains binary data and is not a valid text file",
            )

    if total_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    await file.seek(0)
    if ext == ".docx":
        _validate_docx_archive(file.file)
        await file.seek(0)

    return ValidatedFile(
        filename=safe_filename,
        file_size=total_size,
        mime_type=expected_mime,
        extension=ext,
    )
