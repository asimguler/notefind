import re

from .models import DocumentSection, TextChunk


def _chunk_end(text: str, start: int, limit: int, previous_end: int) -> int:
    if limit >= len(text):
        return len(text)

    word_end = sentence_end = None
    for match in re.finditer(r"\s+", text[start : limit + 1]):
        end = start + match.start()
        if end <= max(start, previous_end):
            continue
        word_end = end
        if text[end - 1] in ".!?" or "\n\n" in match.group():
            sentence_end = end
    if sentence_end and sentence_end >= (start + limit) // 2:
        return sentence_end
    return word_end or limit


def _next_start(text: str, start: int, end: int, size: int, overlap: int) -> int:
    target = max(start + 1, end - overlap)
    if not text[end].isspace():
        # A single word exceeds the window.
        return target

    next_word = end
    while text[next_word].isspace():
        next_word += 1
    if not overlap:
        return next_word

    # Reduce overlap if necessary to fit the next word in full.
    word_end = next_word
    while word_end < len(text) and not text[word_end].isspace():
        word_end += 1
    candidates = (
        start + match.end()
        for match in re.finditer(r"\s+", text[start:end])
        if start + match.end() + size >= word_end
    )
    return min(candidates, key=lambda pos: abs(pos - target), default=next_word)


def chunk_sections(
    source_path: str,
    file_type: str,
    sections: list[DocumentSection],
    chunk_size: int = 500,
    overlap: int = 80,
) -> list[TextChunk]:
    """Split each section independently, measuring size and target overlap in characters."""
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("Expected chunk_size > 0 and 0 <= overlap < chunk_size")

    chunks = []
    for section in sections:
        text = section.text.strip()
        start = end = 0
        while end < len(text):
            end = _chunk_end(text, start, start + chunk_size, end)
            part = text[start:end].strip()
            if part:
                chunks.append(
                    TextChunk(
                        source_path, file_type, section.location, len(chunks), part
                    )
                )
            if end == len(text):
                break

            start = _next_start(text, start, end, chunk_size, overlap)
    return chunks
