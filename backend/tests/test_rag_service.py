import pytest

from app.services.rag_service import chunk_page_text


def test_short_page_creates_one_chunk():
    chunks = chunk_page_text(
        "Photosynthesis converts light energy into chemical energy.",
        page_number=3,
    )

    assert len(chunks) == 1
    assert chunks[0]["page_number"] == 3
    assert chunks[0]["chunk_index"] == 0
    assert "Photosynthesis" in chunks[0]["text"]


def test_long_page_creates_overlapping_chunks():
    words = [f"word{i}" for i in range(400)]
    text = " ".join(words)

    chunks = chunk_page_text(
        text,
        page_number=2,
        chunk_size=180,
        overlap=30,
    )

    assert len(chunks) == 3
    assert all(chunk["page_number"] == 2 for chunk in chunks)

    first_words = chunks[0]["text"].split()
    second_words = chunks[1]["text"].split()

    assert len(first_words) == 180
    assert first_words[-30:] == second_words[:30]


def test_empty_page_returns_no_chunks():
    assert chunk_page_text("   ", page_number=1) == []


@pytest.mark.parametrize(
    "page_number",
    [0, -1, True, "1"],
)
def test_invalid_page_number_is_rejected(page_number):
    with pytest.raises(ValueError):
        chunk_page_text("Some text", page_number=page_number)


def test_invalid_chunk_settings_are_rejected():
    with pytest.raises(ValueError):
        chunk_page_text("Some text", page_number=1, chunk_size=0)

    with pytest.raises(ValueError):
        chunk_page_text("Some text", page_number=1, chunk_size=10, overlap=10)

# --------------------------------------------------
# RAG ANSWER GENERATION TESTS
# --------------------------------------------------

def test_answer_material_question_generates_grounded_answer(monkeypatch):
    from app.services import rag_service

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_API_KEY",
        "test-api-key",
    )

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_MODEL",
        "gemini-test-model",
    )

    retrieved_chunks = [
        {
            "text": "Biology is the study of living organisms.",
            "page_number": 2,
            "chunk_index": 0,
        },
        {
            "text": "Living organisms perform essential life processes.",
            "page_number": 3,
            "chunk_index": 0,
        },
    ]

    def mock_search(**kwargs):
        assert kwargs["user_id"] == "10"
        assert kwargs["material_id"] == "25"
        assert kwargs["query"] == "What is biology?"
        assert kwargs["top_k"] == 5
        return retrieved_chunks

    monkeypatch.setattr(
        rag_service,
        "search_material_chunks",
        mock_search,
    )

    class FakeClient:
        def __init__(self, api_key):
            assert api_key == "test-api-key"
            self.models = self

        def generate_content(self, **kwargs):
            assert kwargs["model"] == "gemini-test-model"
            assert "Biology is the study of living organisms." in kwargs["contents"]
            assert "What is biology?" in kwargs["contents"]

            return type(
                "FakeResponse",
                (),
                {"text": "Biology is the study of living organisms."},
            )()

    monkeypatch.setattr(
        rag_service.genai,
        "Client",
        FakeClient,
    )

    result = rag_service.answer_material_question(
        user_id="10",
        material_id="25",
        question="What is biology?",
    )

    assert result == {
        "answer": "Biology is the study of living organisms.",
        "sources": [
            {"page_number": 2},
            {"page_number": 3},
        ],
    }


def test_answer_material_question_returns_fallback_without_chunks(monkeypatch):
    from app.services import rag_service

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_API_KEY",
        "test-api-key",
    )

    monkeypatch.setattr(
        rag_service,
        "search_material_chunks",
        lambda **kwargs: [],
    )

    def unexpected_gemini_call(**kwargs):
        raise AssertionError("Gemini should not be called without context.")

    monkeypatch.setattr(
        rag_service.genai,
        "Client",
        unexpected_gemini_call,
    )

    result = rag_service.answer_material_question(
        user_id="10",
        material_id="25",
        question="Explain quantum physics.",
    )

    assert "couldn't find enough information" in result["answer"]
    assert result["sources"] == []


def test_answer_material_question_rejects_missing_api_key(monkeypatch):
    from app.services import rag_service

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_API_KEY",
        None,
    )

    with pytest.raises(
        rag_service.RAGAnswerError,
        match="API key is not configured",
    ):
        rag_service.answer_material_question(
            user_id="10",
            material_id="25",
            question="What is biology?",
        )


def test_answer_material_question_handles_retrieval_failure(monkeypatch):
    from app.services import rag_service

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_API_KEY",
        "test-api-key",
    )

    def mock_search(**kwargs):
        raise RuntimeError("Vector database unavailable.")

    monkeypatch.setattr(
        rag_service,
        "search_material_chunks",
        mock_search,
    )

    with pytest.raises(
        rag_service.RAGAnswerError,
        match="Could not retrieve relevant study material",
    ):
        rag_service.answer_material_question(
            user_id="10",
            material_id="25",
            question="What is biology?",
        )


def test_answer_material_question_rejects_blank_question(monkeypatch):
    from app.services import rag_service

    monkeypatch.setattr(
        rag_service.settings,
        "GEMINI_API_KEY",
        "test-api-key",
    )

    with pytest.raises(
        rag_service.RAGAnswerError,
        match="Question cannot be empty",
    ):
        rag_service.answer_material_question(
            user_id="10",
            material_id="25",
            question="   ",
        )
