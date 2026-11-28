from unittest.mock import patch

import pytest

from app.services import vector_store_service


@pytest.fixture
def isolated_collection(tmp_path, monkeypatch):
    import chromadb

    monkeypatch.setattr(
        vector_store_service,
        "VECTOR_STORE_PATH",
        tmp_path / "chroma",
    )

    vector_store_service.get_chroma_collection.cache_clear()

    yield vector_store_service.get_chroma_collection()

    vector_store_service.get_chroma_collection.cache_clear()


def test_index_material_chunks_stores_chunks(isolated_collection):
    chunks = [
        {
            "text": "Photosynthesis converts light energy into chemical energy.",
            "page_number": 1,
            "chunk_index": 0,
        },
        {
            "text": "Chlorophyll absorbs light during photosynthesis.",
            "page_number": 2,
            "chunk_index": 0,
        },
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
    ):
        count = vector_store_service.index_material_chunks(
            "student-1",
            "material-1",
            chunks,
        )

    assert count == 2
    assert isolated_collection.count() == 2


def test_reindexing_same_chunks_does_not_create_duplicates(isolated_collection):
    chunk = [
        {
            "text": "Photosynthesis is a biological process.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunk
        )
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunk
        )

    assert isolated_collection.count() == 1


def test_student_cannot_retrieve_another_students_chunks(isolated_collection):
    chunks = [
        {
            "text": "Photosynthesis converts sunlight into chemical energy.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunks
        )

        results = vector_store_service.search_material_chunks(
            "student-2",
            "material-1",
            "Explain photosynthesis",
        )

    assert results == []


def test_search_returns_only_requested_material(isolated_collection):
    chunks = [
        {
            "text": "Photosynthesis converts sunlight into chemical energy.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunks
        )

        vector_store_service.index_material_chunks(
            "student-1",
            "material-2",
            [
                {
                    "text": "Cellular respiration releases energy.",
                    "page_number": 3,
                    "chunk_index": 0,
                }
            ],
        )

        results = vector_store_service.search_material_chunks(
            "student-1",
            "material-1",
            "Explain photosynthesis",
        )

    assert len(results) == 1
    assert results[0]["page_number"] == 1


def test_empty_chunks_do_not_create_records(isolated_collection):
    count = vector_store_service.index_material_chunks(
        "student-1",
        "material-1",
        [],
    )

    assert count == 0
    assert isolated_collection.count() == 0


@pytest.mark.parametrize(
    "chunk",
    [
        {"text": "", "page_number": 1, "chunk_index": 0},
        {"text": "Valid text", "page_number": 0, "chunk_index": 0},
        {"text": "Valid text", "page_number": 1, "chunk_index": -1},
    ],
)
def test_invalid_chunks_are_rejected(isolated_collection, chunk):
    with pytest.raises(ValueError):
        vector_store_service.index_material_chunks(
            "student-1",
            "material-1",
            [chunk],
        )


def test_invalid_search_query_is_rejected(isolated_collection):
    with pytest.raises(ValueError):
        vector_store_service.search_material_chunks(
            "student-1",
            "material-1",
            "",
        )


def test_invalid_top_k_is_rejected(isolated_collection):
    with pytest.raises(ValueError):
        vector_store_service.search_material_chunks(
            "student-1",
            "material-1",
            "Photosynthesis",
            top_k=0,
        )


def test_delete_material_chunks_removes_only_requested_material(isolated_collection):
    chunks = [
        {
            "text": "Photosynthesis converts sunlight into energy.",
            "page_number": 1,
            "chunk_index": 0,
        },
        {
            "text": "Cellular respiration releases energy.",
            "page_number": 2,
            "chunk_index": 0,
        },
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunks
        )
        vector_store_service.index_material_chunks(
            "student-1", "material-2", chunks
        )
        vector_store_service.index_material_chunks(
            "student-2", "material-1", chunks
        )

    deleted_count = vector_store_service.delete_material_chunks(
        "student-1",
        "material-1",
    )

    assert deleted_count == 2
    assert isolated_collection.count() == 4

    remaining = isolated_collection.get(
        include=["metadatas"],
    )

    remaining_pairs = {
        (metadata["user_id"], metadata["material_id"])
        for metadata in remaining["metadatas"]
    }

    assert remaining_pairs == {
        ("student-1", "material-2"),
        ("student-2", "material-1"),
    }


def test_delete_nonexistent_material_chunks_returns_zero(isolated_collection):
    deleted_count = vector_store_service.delete_material_chunks(
        "student-1",
        "material-999",
    )

    assert deleted_count == 0


@pytest.mark.parametrize(
    "user_id, material_id",
    [
        ("", "material-1"),
        ("student-1", ""),
    ],
)
def test_delete_material_chunks_rejects_missing_ids(
    isolated_collection,
    user_id,
    material_id,
):
    with pytest.raises(ValueError):
        vector_store_service.delete_material_chunks(
            user_id,
            material_id,
        )


def test_replace_material_chunks_removes_stale_chunks(isolated_collection):
    original_chunks = [
        {
            "text": "Old biology content.",
            "page_number": 1,
            "chunk_index": 0,
        },
        {
            "text": "Old chemistry content.",
            "page_number": 2,
            "chunk_index": 0,
        },
    ]

    updated_chunks = [
        {
            "text": "Updated biology content.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", original_chunks
        )

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.7, 0.8, 0.9]],
    ):
        count = vector_store_service.replace_material_chunks(
            "student-1",
            "material-1",
            updated_chunks,
        )

    assert count == 1
    assert isolated_collection.count() == 1

    saved = isolated_collection.get(
        include=["documents", "metadatas"],
    )

    assert saved["documents"] == ["Updated biology content."]
    assert saved["metadatas"][0]["page_number"] == 1


def test_replace_material_chunks_with_empty_list_removes_old_chunks(
    isolated_collection,
):
    chunks = [
        {
            "text": "Old biology content.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunks
        )

    count = vector_store_service.replace_material_chunks(
        "student-1",
        "material-1",
        [],
    )

    assert count == 0
    assert isolated_collection.count() == 0


def test_replace_material_chunks_preserves_old_chunks_if_indexing_fails(
    isolated_collection,
):
    chunks = [
        {
            "text": "Original biology content.",
            "page_number": 1,
            "chunk_index": 0,
        }
    ]

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        vector_store_service.index_material_chunks(
            "student-1", "material-1", chunks
        )

    with patch.object(
        vector_store_service,
        "generate_embeddings",
        side_effect=RuntimeError("Embedding service unavailable."),
    ):
        with pytest.raises(RuntimeError):
            vector_store_service.replace_material_chunks(
                "student-1",
                "material-1",
                [
                    {
                        "text": "Updated biology content.",
                        "page_number": 1,
                        "chunk_index": 0,
                    }
                ],
            )

    assert isolated_collection.count() == 1

    saved = isolated_collection.get(include=["documents"])
    assert saved["documents"] == ["Original biology content."]
