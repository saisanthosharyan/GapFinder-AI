import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.upload_config import (
    UPLOAD_DIR,
    MAX_UPLOAD_SIZE,
    ALLOWED_EXTENSIONS,
    ALLOWED_CONTENT_TYPES,
)


PDF_SIGNATURE = b"%PDF-"


async def save_uploaded_pdf(file: UploadFile) -> dict:
    original_filename = Path(file.filename or "").name.strip()

    if not original_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A filename is required.",
        )

    extension = Path(original_filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF files are allowed.",
        )

    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid file content type.",
        )

    stored_filename = f"{uuid.uuid4().hex}.pdf"
    destination = UPLOAD_DIR / stored_filename

    total_size = 0
    sha256 = hashlib.sha256()
    first_chunk = True

    try:
        with destination.open("xb") as output:
            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_UPLOAD_SIZE:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="File exceeds the 15 MB upload limit.",
                    )

                if first_chunk:
                    if not chunk.startswith(PDF_SIGNATURE):
                        raise HTTPException(
                            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            detail="The uploaded file is not a valid PDF.",
                        )
                    first_chunk = False

                sha256.update(chunk)
                output.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded file is empty.",
            )

        return {
            "original_filename": original_filename[:255],
            "stored_filename": stored_filename,
            "file_type": "application/pdf",
            "file_size": total_size,
            "sha256_hash": sha256.hexdigest(),
            "file_path": destination,
        }

    except Exception:
        destination.unlink(missing_ok=True)
        raise

    finally:
        await file.close()
