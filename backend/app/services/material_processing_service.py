from sqlalchemy.orm import Session

from app.core.upload_config import UPLOAD_DIR
from app.models import MaterialPage, StudyMaterial
from app.services.pdf_service import (
    PDFExtractionError,
    extract_pdf_pages,
)


def process_study_material(
    material: StudyMaterial,
    db: Session,
) -> int:
    material.processing_status = "processing"
    material.processing_error = None
    db.commit()

    pdf_path = UPLOAD_DIR / material.stored_filename

    try:
        extracted_pages = extract_pdf_pages(pdf_path)

        page_records = [
            MaterialPage(
                material_id=material.id,
                page_number=page["page_number"],
                extracted_text=page["text"],
            )
            for page in extracted_pages
        ]

        db.add_all(page_records)

        material.processing_status = "completed"
        material.processing_error = None

        db.commit()

        return len(page_records)

    except PDFExtractionError as exc:
        db.rollback()

        material = db.get(StudyMaterial, material.id)

        if material is not None:
            material.processing_status = "failed"
            material.processing_error = str(exc)
            db.commit()

        raise

    except Exception:
        db.rollback()

        material = db.get(StudyMaterial, material.id)

        if material is not None:
            material.processing_status = "failed"
            material.processing_error = (
                "An unexpected error occurred while processing the PDF."
            )
            db.commit()

        raise
