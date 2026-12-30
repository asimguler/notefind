import pytest

from notefind.chunker import chunk_sections
from notefind.models import DocumentSection, TextChunk


def test_overlap_and_metadata() -> None:
    sections = [
        DocumentSection("one two three four five", "Page 1"),
        DocumentSection("  ", "Page 2"),
        DocumentSection("six", "Page 3"),
    ]
    assert chunk_sections("a.pdf", "pdf", sections, 13, 5) == [
        TextChunk("a.pdf", "pdf", "Page 1", 0, "one two three"),
        TextChunk("a.pdf", "pdf", "Page 1", 1, "three four"),
        TextChunk("a.pdf", "pdf", "Page 1", 2, "four five"),
        TextChunk("a.pdf", "pdf", "Page 3", 3, "six"),
    ]


@pytest.mark.parametrize("separator", [". ", "! ", "? ", "\n\n"])
def test_natural_boundaries(separator: str) -> None:
    text = f"First line{separator}Next line"
    chunks = chunk_sections("a.txt", "txt", [DocumentSection(text, "Section 1")], 17, 0)
    assert [c.text for c in chunks] == [f"First line{separator}".strip(), "Next line"]


def test_overlap_yields_to_complete_words() -> None:
    section = DocumentSection("one two three", "Section 1")
    chunks = chunk_sections("a.md", "md", [section], 7, 3)
    assert [c.text for c in chunks] == ["one two", "three"]


def test_long_word() -> None:
    section = DocumentSection("abcdefghij", "Section 1")
    chunks = chunk_sections("a.md", "md", [section], 5, 2)
    assert [c.text for c in chunks] == ["abcde", "defgh", "ghij"]


@pytest.mark.parametrize("size, overlap", [(0, 0), (5, -1), (5, 5), (5, 6)])
def test_invalid_parameters(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_sections("a.md", "md", [], size, overlap)
