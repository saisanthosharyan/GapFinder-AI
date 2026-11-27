import pymupdf
import pytest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import MaterialPage, StudyMaterial, User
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


def test_successful_material_processing(processing_context):
    db, material, upload_dir = processing_context

    create_pdf(
        upload_dir / material.stored_filename,
        [
            "Biology is the study of life.",
            "Photosynthesis converts light energy into chemical energy.",
        ],
    )

    page_count = processing.process_study_material(material, db)

    db.refresh(material)

    pages = db.scalars(
        select(MaterialPage)
        .where(MaterialPage.material_id == material.id)
        .order_by(MaterialPage.page_number)
    ).all()

    assert page_count == 2
    assert material.processing_status == "completed"
    assert material.processing_error is None
    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "Biology" in pages[0].extracted_text
    assert pages[1].page_number == 2
    assert "Photosynthesis" in pages[1].extracted_text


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
