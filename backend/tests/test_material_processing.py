import pymupdf
import pytest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import MaterialPage, StudyMaterial, Topic, User
from app.services import material_processing_service as processing


@pytest.fixture
def processing_context(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    Base.metadata.create_all(bind=engine)

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()

    monkeypatch.setattr(processing, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(
        processing,
        "replace_material_chunks",
        lambda **kwargs: len(kwargs["chunks"]),
    )

    db = TestingSessionLocal()

    user = User(
        name="Processing Student",
        email="processing@example.com",
        hashed_password="test-hash",
    )
    db.add(user)
    db.flush()

    material = StudyMaterial(
        user_id=user.id,
        original_filename="biology.pdf",
        stored_filename="test-material.pdf",
        file_type="application/pdf",
        file_size=100,
        sha256_hash="a" * 64,
        processing_status="pending",
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    yield db, material, upload_dir

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def create_pdf(path, page_texts):
    document = pymupdf.open()

    for text in page_texts:
        page = document.new_page()
        page.insert_text((72, 72), text)

    document.save(path)
    document.close()


def test_successful_material_processing(processing_context, monkeypatch):
    db, material, upload_dir = processing_context

    create_pdf(
        upload_dir / material.stored_filename,
        [
            "Biology is the study of life.",
            "Photosynthesis converts light energy into chemical energy.",
        ],
    )

    monkeypatch.setattr(
        processing,
        "extract_topics_from_pages",
        lambda pages: [
            {
                "title": "Biology",
                "description": "Biology is the study of life.",
                "normalized_name": "biology",
                "source_page": 1,
            },
            {
                "title": "Photosynthesis",
                "description": "Photosynthesis converts light energy into chemical energy.",
                "normalized_name": "photosynthesis",
                "source_page": 2,
            },
        ],
    )

    page_count = processing.process_study_material(material, db)

    db.refresh(material)

    pages = db.scalars(
        select(MaterialPage)
        .where(MaterialPage.material_id == material.id)
        .order_by(MaterialPage.page_number)
    ).all()

    topics = db.scalars(
        select(Topic)
        .where(Topic.material_id == material.id)
        .order_by(Topic.order_index)
    ).all()

    assert page_count == 2
    assert material.processing_status == "completed"
    assert material.processing_error is None

    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "Biology" in pages[0].extracted_text
    assert pages[1].page_number == 2
    assert "Photosynthesis" in pages[1].extracted_text

    assert len(topics) == 2
    assert topics[0].title == "Biology"
    assert topics[0].source_page == 1
    assert topics[1].title == "Photosynthesis"
    assert topics[1].source_page == 2

def test_failed_processing_updates_material_status(processing_context):
    db, material, upload_dir = processing_context

    (upload_dir / material.stored_filename).write_bytes(
        b"This is not a valid PDF."
    )

    with pytest.raises(processing.PDFExtractionError):
        processing.process_study_material(material, db)

    db.refresh(material)

    pages = db.scalars(
        select(MaterialPage).where(
            MaterialPage.material_id == material.id
        )
    ).all()

    assert material.processing_status == "failed"
    assert material.processing_error is not None
    assert len(pages) == 0

def test_processing_can_retry_after_topic_extraction_failure(
    processing_context,
    monkeypatch,
):
    db, material, upload_dir = processing_context

    create_pdf(
        upload_dir / material.stored_filename,
        ["Biology is the study of living organisms."],
    )

    def fail_extraction(pages):
        raise processing.TopicExtractionError(
            "Temporary Gemini failure."
        )

    monkeypatch.setattr(
        processing,
        "extract_topics_from_pages",
        fail_extraction,
    )

    with pytest.raises(processing.TopicExtractionError):
        processing.process_study_material(material, db)

    db.refresh(material)

    assert material.processing_status == "failed"

    saved_pages = db.scalars(
        select(MaterialPage).where(
            MaterialPage.material_id == material.id
        )
    ).all()

    assert len(saved_pages) == 1

    # Second attempt succeeds.
    monkeypatch.setattr(
        processing,
        "extract_topics_from_pages",
        lambda pages: [
            {
                "title": "Biology",
                "description": "The study of living organisms.",
                "normalized_name": "biology",
                "source_page": 1,
            }
        ],
    )

    page_count = processing.process_study_material(material, db)

    db.refresh(material)

    saved_pages = db.scalars(
        select(MaterialPage).where(
            MaterialPage.material_id == material.id
        )
    ).all()

    saved_topics = db.scalars(
        select(Topic).where(
            Topic.material_id == material.id
        )
    ).all()

    assert page_count == 1
    assert material.processing_status == "completed"
    assert material.processing_error is None
    assert len(saved_pages) == 1
    assert len(saved_topics) == 1
    assert saved_topics[0].title == "Biology"

def test_successful_processing_indexes_chunks_for_correct_student_and_material(
    processing_context,
    monkeypatch,
):
    db, material, upload_dir = processing_context

    create_pdf(
        upload_dir / material.stored_filename,
        [
            "Biology is the study of living organisms.",
            "Photosynthesis converts sunlight into chemical energy.",
        ],
    )

    monkeypatch.setattr(
        processing,
        "extract_topics_from_pages",
        lambda pages: [],
    )

    indexing_calls = []

    def capture_indexing(**kwargs):
        indexing_calls.append(kwargs)
        return len(kwargs["chunks"])

    monkeypatch.setattr(
        processing,
        "replace_material_chunks",
        capture_indexing,
    )

    page_count = processing.process_study_material(material, db)

    assert page_count == 2
    assert len(indexing_calls) == 1

    indexed_call = indexing_calls[0]

    assert indexed_call["user_id"] == str(material.user_id)
    assert indexed_call["material_id"] == str(material.id)

    chunks = indexed_call["chunks"]

    assert len(chunks) == 2
    assert [chunk["page_number"] for chunk in chunks] == [1, 2]
    assert all(chunk["chunk_index"] == 0 for chunk in chunks)
    assert "Biology" in chunks[0]["text"]
    assert "Photosynthesis" in chunks[1]["text"]


def test_vector_indexing_failure_does_not_fail_material_processing(
    processing_context,
    monkeypatch,
):
    db, material, upload_dir = processing_context

    create_pdf(
        upload_dir / material.stored_filename,
        ["Biology is the study of living organisms."],
    )

    monkeypatch.setattr(
        processing,
        "extract_topics_from_pages",
        lambda pages: [],
    )

    def fail_indexing(**kwargs):
        raise RuntimeError("Temporary vector database failure.")

    monkeypatch.setattr(
        processing,
        "replace_material_chunks",
        fail_indexing,
    )

    page_count = processing.process_study_material(material, db)

    db.refresh(material)

    saved_pages = db.scalars(
        select(MaterialPage).where(
            MaterialPage.material_id == material.id
        )
    ).all()

    assert page_count == 1
    assert material.processing_status == "completed"
    assert material.processing_error is None
    assert len(saved_pages) == 1
