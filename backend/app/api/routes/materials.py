from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.core.database import get_db, SessionLocal
from app.models import User, StudyMaterial
from app.schemas.material import MaterialResponse
from app.services.upload_service import save_uploaded_pdf
from app.services.material_processing_service import process_study_material


router = APIRouter(prefix="/api/materials", tags=["Study Materials"])


def process_material_in_background(material_id: int):
    db = SessionLocal()

    try:
        material = db.get(StudyMaterial, material_id)

        if material is None:
            return

        process_study_material(material, db)

    except Exception:
        db.rollback()

    finally:
        db.close()


@router.post(
    "/upload",
    response_model=MaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_study_material(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    upload_data = await save_uploaded_pdf(file)

    material = StudyMaterial(
        user_id=current_user.id,
        original_filename=upload_data["original_filename"],
        stored_filename=upload_data["stored_filename"],
        file_type=upload_data["file_type"],
        file_size=upload_data["file_size"],
        sha256_hash=upload_data["sha256_hash"],
        processing_status="pending",
    )

    try:
        db.add(material)
        db.commit()
        db.refresh(material)

    except Exception:
        db.rollback()
        upload_data["file_path"].unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the uploaded study material.",
        )

    background_tasks.add_task(
        process_material_in_background,
        material.id,
    )

    return material
