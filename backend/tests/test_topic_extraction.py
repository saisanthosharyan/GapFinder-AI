import json

import pytest

from app.core.config import settings
from app.services import topic_extraction_service as service


def test_topic_name_normalization():
    assert (
        service.normalize_topic_name("  Cell   Biology  ")
        == "cell biology"
    )


def test_missing_api_key_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)

    with pytest.raises(service.TopicExtractionError):
        service.extract_topics_from_pages(
            [{"page_number": 1, "text": "Cell Biology"}]
        )


def test_empty_pages_are_rejected(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    with pytest.raises(service.TopicExtractionError):
        service.extract_topics_from_pages([])


def test_successful_topic_extraction(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class FakeResponse:
        text = json.dumps({
            "topics": [
                {
                    "title": "Cell Biology",
                    "description": "Study of cells.",
                    "source_page": 1,
                },
                {
                    "title": "Genetics",
                    "description": "Study of heredity.",
                    "source_page": 2,
                },
            ]
        })

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(service.genai, "Client", FakeClient)

    result = service.extract_topics_from_pages([
        {"page_number": 1, "text": "Cells are basic units of life."},
        {"page_number": 2, "text": "Genes carry hereditary information."},
    ])

    assert len(result) == 2
    assert result[0]["title"] == "Cell Biology"
    assert result[0]["normalized_name"] == "cell biology"
    assert result[0]["source_page"] == 1
    assert result[1]["title"] == "Genetics"


def test_duplicate_topics_are_removed(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class FakeResponse:
        text = json.dumps({
            "topics": [
                {
                    "title": "Cell Biology",
                    "description": "Cells.",
                    "source_page": 1,
                },
                {
                    "title": "  CELL   BIOLOGY ",
                    "description": "Duplicate.",
                    "source_page": 2,
                },
            ]
        })

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(
        service.genai,
        "Client",
        FakeClient,
    )

    result = service.extract_topics_from_pages([
        {"page_number": 1, "text": "Cell structure and function."}
    ])

    assert len(result) == 1
    assert result[0]["normalized_name"] == "cell biology"


def test_malformed_ai_response_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class FakeResponse:
        text = "This is not valid JSON"

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(
        service.genai,
        "Client",
        FakeClient,
    )

    with pytest.raises(service.TopicExtractionError):
        service.extract_topics_from_pages([
            {"page_number": 1, "text": "Study material"}
        ])


def test_invalid_topic_entries_are_ignored(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class FakeResponse:
        text = json.dumps({
            "topics": [
                {
                    "title": "",
                    "description": "Invalid title",
                    "source_page": 1,
                },
                {
                    "title": "Valid Topic",
                    "description": "Valid description",
                    "source_page": 0,
                },
            ]
        })

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(
        service.genai,
        "Client",
        FakeClient,
    )

    with pytest.raises(service.TopicExtractionError):
        service.extract_topics_from_pages([
            {"page_number": 1, "text": "Study material"}
        ])


def test_nonexistent_source_page_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    class FakeResponse:
        text = json.dumps({
            "topics": [
                {
                    "title": "Cell Biology",
                    "description": "Study of cells.",
                    "source_page": 99,
                }
            ]
        })

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(service.genai, "Client", FakeClient)

    with pytest.raises(service.TopicExtractionError):
        service.extract_topics_from_pages([
            {"page_number": 1, "text": "Study of cells."}
        ])
