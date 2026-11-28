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
