import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models import User


@pytest.fixture
def client():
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

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def register_student(client):
    return client.post(
        "/api/auth/register",
        json={
            "name": "Test Student",
            "email": "student@example.com",
            "password": "SecurePass@123",
        },
    )


def login_student(client):
    return client.post(
        "/api/auth/login",
        json={
            "email": "student@example.com",
            "password": "SecurePass@123",
        },
    )


def test_student_registration(client):
    response = register_student(client)

    assert response.status_code == 201
    assert response.json()["email"] == "student@example.com"
    assert "hashed_password" not in response.json()


def test_duplicate_email_rejected(client):
    first = register_student(client)
    second = register_student(client)

    assert first.status_code == 201
    assert second.status_code == 409


def test_successful_login_returns_token(client):
    register_student(client)
    response = login_student(client)

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_wrong_password_rejected(client):
    register_student(client)

    response = client.post(
        "/api/auth/login",
        json={
            "email": "student@example.com",
            "password": "WrongPassword@123",
        },
    )

    assert response.status_code == 401


def test_authenticated_profile(client):
    register_student(client)
    login = login_student(client)
    token = login.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Test Student"
    assert "hashed_password" not in response.json()


def test_profile_rejects_missing_token(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_profile_rejects_invalid_token(client):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401


def test_inactive_user_cannot_login(client):
    register_student(client)

    from app.core.database import get_db

    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)

    try:
        user = db.query(User).filter(
            User.email == "student@example.com"
        ).first()

        user.is_active = False
        db.commit()
    finally:
        db.close()
        try:
            next(db_generator)
        except StopIteration:
            pass

    response = login_student(client)

    assert response.status_code == 403
