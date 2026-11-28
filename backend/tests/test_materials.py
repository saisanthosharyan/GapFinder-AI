from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.upload_config import UPLOAD_DIR
from app.main import app
from app.models import StudyMaterial, User


@pytest.fixture
def client(monkeypatch):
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

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    from app.api.routes import materials as materials_routes
    monkeypatch.setattr(materials_routes, "SessionLocal", TestingSessionLocal)

    try:
        with TestClient(app) as test_client:
            yield test_client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_authenticated_student(client):
    client.post(
        "/api/auth/register",
        json={
            "name": "Upload Student",
            "email": "upload@example.com",
            "password": "SecurePass@123",
        },
    )

    login = client.post(
        "/api/auth/login",
        json={
            "email": "upload@example.com",
            "password": "SecurePass@123",
        },
    )

    return {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


def test_authenticated_pdf_upload(client):
    test_client, _ = client
    headers = create_authenticated_student(test_client)

    response = test_client.post(
        "/api/materials/upload",
        headers=headers,
        files={
            "file": (
                "biology-notes.pdf",
                BytesIO(b"%PDF-1.4\nStudy material\n%%EOF"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201
    assert response.json()["original_filename"] == "biology-notes.pdf"
    assert response.json()["processing_status"] == "pending"
    assert "stored_filename" not in response.json()
    assert "file_path" not in response.json()

    stored_filename = None

    db = None
    try:
        _, TestingSessionLocal = client
        db = TestingSessionLocal()

        material = db.scalar(
            select(StudyMaterial).where(
                StudyMaterial.id == response.json()["id"]
            )
        )

        assert material is not None
        assert material.user_id == 1

        stored_filename = material.stored_filename
        assert (UPLOAD_DIR / stored_filename).exists()

    finally:
        if db is not None:
            db.close()

        if stored_filename:
            (UPLOAD_DIR / stored_filename).unlink(missing_ok=True)


def test_upload_rejected_without_authentication(client):
    test_client, _ = client

    response = test_client.post(
        "/api/materials/upload",
        files={
            "file": (
                "notes.pdf",
                BytesIO(b"%PDF-1.4\nStudy material\n%%EOF"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 401


def test_invalid_pdf_rejected(client):
    test_client, _ = client
    headers = create_authenticated_student(test_client)

    response = test_client.post(
        "/api/materials/upload",
        headers=headers,
        files={
            "file": (
                "fake.pdf",
                BytesIO(b"This is not a PDF"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 415


def test_non_pdf_extension_rejected(client):
    test_client, _ = client
    headers = create_authenticated_student(test_client)

    response = test_client.post(
        "/api/materials/upload",
        headers=headers,
        files={
            "file": (
                "notes.txt",
                BytesIO(b"%PDF-1.4\nFake extension\n"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 415


def test_upload_triggers_background_pdf_processing(
    client,
    tmp_path,
    monkeypatch,
):
    import pymupdf

    from app.models import MaterialPage
    from app.services import upload_service
    from app.services import material_processing_service

    test_client, TestingSessionLocal = client

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()

    monkeypatch.setattr(upload_service, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(
        material_processing_service,
        "UPLOAD_DIR",
        upload_dir,
    )

    # Mock Gemini so this integration test does not require an API key.
    monkeypatch.setattr(
        material_processing_service,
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

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Biology is the study of living organisms.",
    )
    pdf_content = document.tobytes()
    document.close()

    headers = create_authenticated_student(test_client)

    response = test_client.post(
        "/api/materials/upload",
        headers=headers,
        files={
            "file": (
                "biology-notes.pdf",
                BytesIO(pdf_content),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 201
    material_id = response.json()["id"]

    db = TestingSessionLocal()

    try:
        material = db.get(StudyMaterial, material_id)

        assert material is not None
        assert material.processing_status == "completed"

        extracted_page = db.scalar(
            select(MaterialPage).where(
                MaterialPage.material_id == material_id
            )
        )

        assert extracted_page is not None
        assert extracted_page.page_number == 1
        assert "Biology" in extracted_page.extracted_text

    finally:
        db.close()

def create_test_material(TestingSessionLocal, owner_email, processing_status="completed"):
    db = TestingSessionLocal()

    try:
        owner = db.scalar(
            select(User).where(User.email == owner_email)
        )

        assert owner is not None

        material = StudyMaterial(
            user_id=owner.id,
            original_filename="biology-notes.pdf",
            stored_filename="test-biology-notes.pdf",
            file_type="application/pdf",
            file_size=100,
            sha256_hash="a" * 64,
            processing_status=processing_status,
        )

        db.add(material)
        db.commit()
        db.refresh(material)

        return material.id

    finally:
        db.close()


def register_second_student(test_client):
    test_client.post(
        "/api/auth/register",
        json={
            "name": "Second Student",
            "email": "second@example.com",
            "password": "SecurePass@123",
        },
    )

    login = test_client.post(
        "/api/auth/login",
        json={
            "email": "second@example.com",
            "password": "SecurePass@123",
        },
    )

    return {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


def test_ask_question_rejected_without_authentication(client):
    test_client, TestingSessionLocal = client

    create_authenticated_student(test_client)

    material_id = create_test_material(
        TestingSessionLocal,
        "upload@example.com",
    )

    response = test_client.post(
        f"/api/materials/{material_id}/ask",
        json={"question": "What is biology?"},
    )

    assert response.status_code == 401


def test_student_cannot_ask_about_another_students_material(
    client,
    monkeypatch,
):
    test_client, TestingSessionLocal = client

    first_student_headers = create_authenticated_student(test_client)
    register_second_student(test_client)

    material_id = create_test_material(
        TestingSessionLocal,
        "second@example.com",
    )

    from app.api.routes import materials as materials_routes

    def unexpected_vector_search(**kwargs):
        pytest.fail("Vector search must not run for another student's material.")

    monkeypatch.setattr(
        materials_routes,
        "answer_material_question",
        unexpected_vector_search,
    )

    response = test_client.post(
        f"/api/materials/{material_id}/ask",
        headers=first_student_headers,
        json={"question": "What is biology?"},
    )

    assert response.status_code == 404


def test_question_rejected_while_material_is_processing(
    client,
    monkeypatch,
):
    test_client, TestingSessionLocal = client
    headers = create_authenticated_student(test_client)

    material_id = create_test_material(
        TestingSessionLocal,
        "upload@example.com",
        processing_status="processing",
    )

    from app.api.routes import materials as materials_routes

    def unexpected_answer(**kwargs):
        pytest.fail("Answer generation must not run before processing completes.")

    monkeypatch.setattr(
        materials_routes,
        "answer_material_question",
        unexpected_answer,
    )

    response = test_client.post(
        f"/api/materials/{material_id}/ask",
        headers=headers,
        json={"question": "What is biology?"},
    )

    assert response.status_code == 409


def test_completed_material_returns_grounded_answer_and_sources(
    client,
    monkeypatch,
):
    test_client, TestingSessionLocal = client
    headers = create_authenticated_student(test_client)

    material_id = create_test_material(
        TestingSessionLocal,
        "upload@example.com",
    )

    from app.api.routes import materials as materials_routes

    expected_material_id = material_id

    def mock_answer(user_id, material_id, question):
        assert user_id == "1"
        assert material_id == str(expected_material_id)
        assert question == "What is biology?"

        return {
            "answer": "Biology is the study of living organisms.",
            "sources": [{"page_number": 2}],
        }

    monkeypatch.setattr(
        materials_routes,
        "answer_material_question",
        mock_answer,
    )

    response = test_client.post(
        f"/api/materials/{material_id}/ask",
        headers=headers,
        json={"question": "What is biology?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Biology is the study of living organisms.",
        "sources": [{"page_number": 2}],
    }


def test_list_materials_requires_authentication(client):
    test_client, _ = client

    response = test_client.get("/api/materials")

    assert response.status_code == 401


def test_student_can_list_only_their_own_materials(client):
    test_client, TestingSessionLocal = client

    first_student_headers = create_authenticated_student(test_client)
    register_second_student(test_client)

    first_material_id = create_test_material(
        TestingSessionLocal,
        "upload@example.com",
    )
    create_test_material(
        TestingSessionLocal,
        "second@example.com",
    )

    response = test_client.get(
        "/api/materials",
        headers=first_student_headers,
    )

    assert response.status_code == 200

    materials = response.json()

    assert len(materials) == 1
    assert materials[0]["id"] == first_material_id
    assert materials[0]["original_filename"] == "biology-notes.pdf"
    assert materials[0]["processing_status"] == "completed"
    assert "stored_filename" not in materials[0]
    assert "file_path" not in materials[0]
