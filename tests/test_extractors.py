from pathlib import Path

import pymupdf
import pytest
from docx import Document
from pptx import Presentation
from pptx.util import Inches

from notefind.extractors import SUPPORTED_EXTENSIONS, discover_files, extract_document
from notefind.models import DocumentSection


def test_pdf(tmp_path: Path) -> None:
    path = tmp_path / "notes.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "First   page")
        pdf.new_page()
        pdf.new_page().insert_text((72, 72), "Last page")
        pdf.save(path)

    assert extract_document(path) == [
        DocumentSection("First page", "Page 1"),
        DocumentSection("Last page", "Page 3"),
    ]


def test_pptx(tmp_path: Path) -> None:
    path = tmp_path / "slides.pptx"
    deck = Presentation()
    blank = deck.slide_layouts[6]
    deck.slides.add_slide(blank)
    slide = deck.slides.add_slide(blank)
    slide.shapes.add_textbox(0, 0, Inches(4), Inches(1)).text = "Results"
    table = slide.shapes.add_table(1, 2, 0, Inches(1), Inches(4), Inches(1)).table
    table.cell(0, 0).text = "Total"
    table.cell(0, 1).text = "42"
    deck.save(path)

    assert extract_document(path) == [DocumentSection("Results\n\nTotal 42", "Slide 2")]


def test_docx_preserves_block_order(tmp_path: Path) -> None:
    path = tmp_path / "notes.docx"
    doc = Document()
    doc.add_paragraph("Before")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "One"
    table.cell(0, 1).text = "Two"
    doc.add_paragraph("After")
    doc.save(path)

    assert extract_document(path) == [
        DocumentSection("Before\n\nOne Two\n\nAfter", "Section 1")
    ]


@pytest.mark.parametrize("suffix", [".MD", ".txt"])
@pytest.mark.parametrize("encoding", ["utf-8", "latin-1"])
def test_text(tmp_path: Path, suffix: str, encoding: str) -> None:
    path = tmp_path / f"notes{suffix}"
    path.write_text("  Café\t notes\ncontinued\n\n\n End ", encoding=encoding)
    assert extract_document(path) == [
        DocumentSection("Café notes continued\n\nEnd", "Section 1")
    ]


def test_blank_and_unsupported(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text(" \n\t")
    assert extract_document(path) == []
    with pytest.raises(ValueError):
        extract_document(tmp_path / "other.csv")


def test_discover_files(tmp_path: Path) -> None:
    assert SUPPORTED_EXTENSIONS == {".pdf", ".pptx", ".docx", ".md", ".txt"}
    nested = tmp_path / "one" / "two"
    nested.mkdir(parents=True)
    expected = [nested / f"file{ext.upper()}" for ext in SUPPORTED_EXTENSIONS]
    expected.append(tmp_path / "readme.md")
    for path in expected:
        path.touch()
    (nested / "other.csv").touch()
    for name in [".git", ".venv", ".secret", "node_modules", "__pycache__"]:
        directory = nested / name
        directory.mkdir()
        (directory / "ignored.txt").touch()

    assert discover_files(tmp_path) == sorted(expected)
