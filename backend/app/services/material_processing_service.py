import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.upload_config import UPLOAD_DIR
from app.models import MaterialPage, StudyMaterial, Topic
from app.services.pdf_service import (
    PDFExtractionError,
    extract_pdf_pages,
)
from app.services.topic_extraction_service import (
    TopicExtractionError,
    extract_topics_from_pages,
)
from app.services.rag_service import chunk_page_text
from app.services.vector_store_service import replace_material_chunks


logger = logging.getLogger(__name__)


def process_study_material(
    material: StudyMaterial,
    db: Session,
) -> int:
    material_id = material.id

    material.processing_status = "processing"
    material.processing_error = None
    db.commit()

    pdf_path = UPLOAD_DIR / material.stored_filename

    try:
        # Step 1: Extract PDF text.
        extracted_pages = extract_pdf_pages(pdf_path)

        # Step 2: Update, insert, or remove page records.
        existing_pages = {
            page.page_number: page
            for page in db.scalars(
                select(MaterialPage).where(
                    MaterialPage.material_id == material_id
                )
            ).all()
        }

        new_page_numbers = {
            page["page_number"] for page in extracted_pages
        }

        for page in extracted_pages:
            page_number = page["page_number"]
            existing_page = existing_pages.get(page_number)

            if existing_page is not None:
                existing_page.extracted_text = page["text"]
            else:
                db.add(
                    MaterialPage(
                        material_id=material_id,
                        page_number=page_number,
                        extracted_text=page["text"],
                    )
                )

        # Remove pages that no longer exist in the updated PDF.
        for page_number, existing_page in existing_pages.items():
            if page_number not in new_page_numbers:
                db.delete(existing_page)

        db.commit()

        # Step 3: Extract topics using Gemini.
        extracted_topics = extract_topics_from_pages(extracted_pages)

        # Step 4: Update existing topics or insert missing topics.
        existing_topics = {
            topic.normalized_name: topic
            for topic in db.scalars(
                select(Topic).where(
                    Topic.material_id == material_id
                )
            ).all()
        }

        for index, topic_data in enumerate(extracted_topics):
            normalized_name = topic_data["normalized_name"]
            existing_topic = existing_topics.get(normalized_name)

            if existing_topic is not None:
                existing_topic.title = topic_data["title"]
                existing_topic.description = topic_data["description"]
                existing_topic.source_page = topic_data["source_page"]
                existing_topic.order_index = index
            else:
                db.add(
                    Topic(
                        material_id=material_id,
                        title=topic_data["title"],
                        description=topic_data["description"],
                        normalized_name=normalized_name,
                        source_page=topic_data["source_page"],
                        order_index=index,
                    )
                )

        # Step 5: Save topics and mark processing completed.
        material = db.get(StudyMaterial, material_id)
        material.processing_status = "completed"
        material.processing_error = None

        db.commit()

        # Step 6: Build chunks and update the vector index.
        # Vector indexing failure must not undo successful PDF processing.
        try:
            saved_pages = db.scalars(
                select(MaterialPage)
                .where(MaterialPage.material_id == material_id)
                .order_by(MaterialPage.page_number)
            ).all()

            all_chunks = []

            for page in saved_pages:
                page_chunks = chunk_page_text(
                    page.extracted_text,
                    page.page_number,
                )
                all_chunks.extend(page_chunks)

            replace_material_chunks(
                user_id=str(material.user_id),
                material_id=str(material_id),
                chunks=all_chunks,
            )

        except Exception:
            logger.exception(
                "Vector indexing failed for material %s. "
                "PDF processing remains completed.",
                material_id,
            )

        return len(extracted_pages)

    except PDFExtractionError as exc:
        db.rollback()

        material = db.get(StudyMaterial, material_id)

        if material is not None:
            material.processing_status = "failed"
            material.processing_error = str(exc)
            db.commit()

        raise

    except TopicExtractionError as exc:
        db.rollback()

        material = db.get(StudyMaterial, material_id)

        if material is not None:
            material.processing_status = "failed"
            material.processing_error = str(exc)
            db.commit()

        raise

    except Exception:
        db.rollback()

        material = db.get(StudyMaterial, material_id)

        if material is not None:
            material.processing_status = "failed"
            material.processing_error = (
                "An unexpected error occurred while processing the study material."
            )
            db.commit()

        raise
