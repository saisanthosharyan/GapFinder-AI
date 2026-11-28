from unittest.mock import Mock

import pytest

from app.services import embedding_service


def test_empty_text_list_returns_empty_embeddings():
    assert embedding_service.generate_embeddings([]) == []


def test_generate_embeddings_returns_vectors(monkeypatch):
    mock_model = Mock()
    mock_model.encode.return_value.tolist.return_value = [
        [0.1, 0.2, 0.3],
        [0.4, 0.5, 0.6],
    ]

    monkeypatch.setattr(
        embedding_service,
        "get_embedding_model",
        lambda: mock_model,
    )

    result = embedding_service.generate_embeddings(
        ["Photosynthesis", "Respiration"]
    )

    assert len(result) == 2
    assert len(result[0]) == 3
    assert result[0] == [0.1, 0.2, 0.3]

    mock_model.encode.assert_called_once()


@pytest.mark.parametrize(
    "texts",
    [
        "not a list",
        [""],
        ["   "],
        ["valid text", ""],
        [None],
    ],
)
def test_invalid_text_input_is_rejected(texts):
    with pytest.raises(ValueError):
        embedding_service.generate_embeddings(texts)
