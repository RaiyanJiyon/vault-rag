from dataclasses import dataclass
from pathlib import Path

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


@dataclass(slots=True)
class ValidatedFile:
    filename: str
    file_size: int
    mime_type: str
    extension: str


async def validate_uploaded_file(file: UploadFile) -> ValidatedFile:
    """
    Validate an uploaded file by extension, MIME type, magic bytes, and size limit.

    Raises:
        HTTPException(400): If filename is missing.
        HTTPException(413): If file size exceeds maximum allowed size (50 MB).
        HTTPException(415): If file extension, MIME type, or magic bytes are unsupported.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    # Validate file extension
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{ext}'. Allowed types: {', '.join(ALLOWED_EXTENSIONS.keys())}",
        )

    expected_mime = ALLOWED_EXTENSIONS[ext]

    # Validate MIME type header (allow text/plain variants like charset)
    content_type = file.content_type or ""
    if ext == ".txt" and not content_type.startswith("text/plain"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Invalid MIME type '{content_type}' for '{ext}'. Expected '{expected_mime}'",
        )
    if ext in (".pdf", ".docx") and content_type != expected_mime:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Invalid MIME type '{content_type}' for '{ext}'. Expected '{expected_mime}'",
        )

    # Validate Magic Bytes
    header = await file.read(8)
    if ext in MAGIC_BYTES:
        magic = MAGIC_BYTES[ext]
        if not header.startswith(magic):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"File content does not match expected {ext.upper()} signature",
            )
    elif ext == ".txt":
        # Check text is not binary data (no null bytes)
        if b"\x00" in header:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="File contains binary data and is not a valid text file",
            )

    # Validate File Size
    # Read remaining content to calculate total size
    remaining = await file.read()
    total_size = len(header) + len(remaining)

    if total_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    if total_size > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(f"File size ({total_size} bytes) exceeds maximum limit ({settings.max_file_size_bytes} bytes)"),
        )

    # Reset file pointer to beginning for subsequent reads
    await file.seek(0)

    return ValidatedFile(
        filename=file.filename,
        file_size=total_size,
        mime_type=expected_mime,
        extension=ext,
    )
