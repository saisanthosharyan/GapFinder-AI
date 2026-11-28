def chunk_page_text(
    text: str,
    page_number: int,
    chunk_size: int = 180,
    overlap: int = 30,
) -> list[dict]:
    """
    Split one PDF page into overlapping text chunks.

    Each chunk retains its original PDF page number.
    """

    if not isinstance(text, str):
        raise ValueError("Page text must be a string.")

    if not isinstance(page_number, int) or isinstance(page_number, bool) or page_number < 1:
        raise ValueError("Page number must be a positive integer.")

    if chunk_size < 1:
        raise ValueError("Chunk size must be positive.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Overlap must be non-negative and smaller than chunk size.")

    words = text.split()

    if not words:
        return []

    chunks = []
    start = 0
    chunk_index = 0
    step = chunk_size - overlap

    while start < len(words):
        chunk_words = words[start:start + chunk_size]

        chunks.append(
            {
                "text": " ".join(chunk_words),
                "page_number": page_number,
                "chunk_index": chunk_index,
            }
        )

        chunk_index += 1
        start += step

    return chunks
