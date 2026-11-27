from sqlalchemy import create_engine, event, select, func
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import (
    User,
    StudyMaterial,
    Topic,
    Question,
    Attempt,
    TopicProgress,
)


def test_complete_student_learning_workflow():
    # Create an isolated in-memory SQLite database.
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=test_engine)

    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    try:
        # 1. Create a student.
        student = User(
            name="Test Student",
            email="student@example.test",
            hashed_password="test-only-hash",
        )

        # 2. Attach uploaded study material.
        material = StudyMaterial(
            original_filename="python-basics.pdf",
            stored_filename="test-python-basics.pdf",
            file_type="application/pdf",
            file_size=1024,
        )
        student.materials.append(material)

        # 3. Create a topic.
        topic = Topic(
            title="Python Variables",
            normalized_name="python variables",
            description="Introduction to Python variables",
        )
        material.topics.append(topic)

        # 4. Create a quiz question.
        question = Question(
            question_text="Which keyword defines a function in Python?",
            question_type="multiple_choice",
            difficulty="easy",
            options=["func", "def", "function", "method"],
            correct_answer="def",
            explanation="Python uses the def keyword.",
            source_page=2,
            source_excerpt="Functions are defined using def.",
        )
        topic.questions.append(question)

        # 5. Record the student's answer.
        attempt = Attempt(
            question=question,
            answer_text="def",
            is_correct=True,
            score=100.0,
            feedback="Correct answer!",
        )
        student.attempts.append(attempt)

        # 6. Update topic progress.
        progress = TopicProgress(
            topic=topic,
            total_attempts=1,
            correct_attempts=1,
            mastery_score=100.0,
            proficiency="strong",
        )
        student.topic_progress.append(progress)

        session.add(student)
        session.flush()

        # Verify IDs and relationships.
        assert student.id is not None
        assert material.id is not None
        assert topic.id is not None
        assert question.id is not None
        assert attempt.id is not None
        assert progress.id is not None

        assert material.owner is student
        assert topic.material is material
        assert question.topic is topic
        assert attempt.user is student
        assert attempt.question is question
        assert progress.user is student
        assert progress.topic is topic

        # Verify records exist in the database.
        assert session.scalar(select(func.count()).select_from(User)) == 1
        assert session.scalar(select(func.count()).select_from(StudyMaterial)) == 1
        assert session.scalar(select(func.count()).select_from(Topic)) == 1
        assert session.scalar(select(func.count()).select_from(Question)) == 1
        assert session.scalar(select(func.count()).select_from(Attempt)) == 1
        assert session.scalar(select(func.count()).select_from(TopicProgress)) == 1

        print("STUDENT WORKFLOW: PASSED")
        print("All six models inserted and connected successfully.")

    finally:
        session.close()
        transaction.rollback()
        connection.close()
        test_engine.dispose()

def create_isolated_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return engine, Session(engine)


def test_duplicate_student_email_is_rejected():
    from sqlalchemy.exc import IntegrityError

    engine, session = create_isolated_session()

    try:
        first_student = User(
            name="Student One",
            email="duplicate@example.test",
            hashed_password="test-hash",
        )
        session.add(first_student)
        session.commit()

        second_student = User(
            name="Student Two",
            email="duplicate@example.test",
            hashed_password="test-hash",
        )
        session.add(second_student)

        try:
            session.flush()
            assert False, "Duplicate email should have been rejected"
        except IntegrityError:
            session.rollback()
            print("DUPLICATE EMAIL: CORRECTLY REJECTED")

    finally:
        session.rollback()
        session.close()
        engine.dispose()


def test_invalid_question_difficulty_is_rejected():
    from sqlalchemy.exc import IntegrityError

    engine, session = create_isolated_session()

    try:
        student = User(
            name="Constraint Test",
            email="constraint@example.test",
            hashed_password="test-hash",
        )

        material = StudyMaterial(
            original_filename="test.pdf",
            stored_filename="test.pdf",
            file_type="application/pdf",
            file_size=100,
        )
        student.materials.append(material)

        topic = Topic(
            title="Test Topic",
            normalized_name="test topic",
        )
        material.topics.append(topic)

        session.add(student)
        session.flush()

        invalid_question = Question(
            topic_id=topic.id,
            question_text="Test question?",
            question_type="multiple_choice",
            difficulty="impossible",
            correct_answer="Test answer",
        )

        session.add(invalid_question)

        try:
            session.flush()
            assert False, "Invalid difficulty should have been rejected"
        except IntegrityError:
            session.rollback()
            print("INVALID QUESTION DIFFICULTY: CORRECTLY REJECTED")

    finally:
        session.rollback()
        session.close()
        engine.dispose()
