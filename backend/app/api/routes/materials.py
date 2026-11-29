import logging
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
from sqlalchemy import select

from app.api.dependencies.auth import get_current_user
from app.core.database import get_db, SessionLocal
from app.models import User, StudyMaterial
from app.schemas.material import MaterialResponse
from app.schemas.rag import AskQuestionRequest, AskQuestionResponse
from app.services.upload_service import save_uploaded_pdf
from app.services.material_processing_service import process_study_material
from app.services.rag_service import answer_material_question, RAGAnswerError


router = APIRouter(prefix="/api/materials", tags=["Study Materials"])

logger = logging.getLogger(__name__)

@router.get("", response_model=list[MaterialResponse])
def list_study_materials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    materials = db.scalars(
        select(StudyMaterial)
        .where(StudyMaterial.user_id == current_user.id)
        .order_by(
            StudyMaterial.uploaded_at.desc(),
            StudyMaterial.id.desc(),
        )
    ).all()

    return materials



def process_material_in_background(material_id: int):
    db = SessionLocal()

    try:
        material = db.get(StudyMaterial, material_id)

        if material is None:
            return

        process_study_material(material, db)

    except Exception:
        logger.exception(
            "Background processing failed for material_id=%s",
            material_id,
        )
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


@router.post(
    "/{material_id}/ask",
    response_model=AskQuestionResponse,
)
def ask_question_about_material(
    material_id: int,
    question_data: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    material = db.scalar(
        select(StudyMaterial).where(
            StudyMaterial.id == material_id,
            StudyMaterial.user_id == current_user.id,
        )
    )

    if material is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study material not found.",
        )

    if material.processing_status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Study material is not ready for questions yet.",
        )

    try:
        result = answer_material_question(
            user_id=str(current_user.id),
            material_id=str(material.id),
            question=question_data.question,
        )

        return AskQuestionResponse(**result)

    except RAGAnswerError as exc:
        error_message = str(exc)

        error_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "API key is not configured" in error_message
            else status.HTTP_502_BAD_GATEWAY
        )

        raise HTTPException(
            status_code=error_status,
            detail=error_message,
        ) from exc
