import os
import re
from collections.abc import Iterator
from pathlib import Path

import pymupdf
from docx import Document
from docx.text.paragraph import Paragraph
from pptx import Presentation
from pptx.shapes.group import GroupShape
from pptx.shapes.shapetree import GroupShapes, SlideShapes

from .models import DocumentSection

_SPACED_WORD = re.compile(r"(?<!\w)[^\W\d_](?: [^\W\d_]){3,}(?!\w)")


def _join_letters(match: re.Match[str]) -> str:
    letters = match.group().split()
    # Keep a pronoun or article before a capitalized name or identifier.
    word = "".join(letters)
    if letters[0] in {"I", "a", "A"} and word[1:].istitle() and len(word) >= 5:
        return word[0] + " " + word[1:]
    return word


def _pdf_text(page: pymupdf.Page) -> str:
    text = page.get_text()
    if not _SPACED_WORD.search(text):
        return text

    # Only suppress inferred spaces on affected lines. Other lines may rely
    # on positioning alone to separate ordinary words.
    flags = pymupdf.TEXTFLAGS_TEXT | pymupdf.TEXT_INHIBIT_SPACES
    compact = page.get_text(flags=flags).splitlines()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not _SPACED_WORD.search(line):
            continue
        if i < len(compact) and compact[i].replace(" ", "") == line.replace(" ", ""):
            line = compact[i]
        # Some PDFs encode the extra spaces literally. Keep wider word gaps.
        lines[i] = _SPACED_WORD.sub(_join_letters, line)
    return "\n".join(lines)


def _pdf(path: Path) -> Iterator[tuple[str, str]]:
    with pymupdf.open(path) as document:
        for number, page in enumerate(document, 1):
            yield f"Page {number}", _pdf_text(page)


def _shape_text(shapes: SlideShapes | GroupShapes) -> Iterator[str]:
    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _shape_text(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text
        elif shape.has_table:
            for row in shape.table.rows:
                yield " ".join(cell.text for cell in row.cells)


def _pptx(path: Path) -> Iterator[tuple[str, str]]:
    for number, slide in enumerate(Presentation(path).slides, 1):
        yield f"Slide {number}", "\n\n".join(_shape_text(slide.shapes))


def _docx(path: Path) -> Iterator[tuple[str, str]]:
    blocks = []
    for block in Document(path).iter_inner_content():
        if isinstance(block, Paragraph):
            blocks.append(block.text)
        else:
            for row in block.rows:
                blocks.append(" ".join(cell.text for cell in row.cells))
    yield "Section 1", "\n\n".join(blocks)


def _plain_text(path: Path) -> Iterator[tuple[str, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="latin-1")
    yield "Section 1", text


_EXTRACTORS = {
    ".pdf": _pdf,
    ".pptx": _pptx,
    ".docx": _docx,
    ".md": _plain_text,
    ".txt": _plain_text,
}
SUPPORTED_EXTENSIONS = frozenset(_EXTRACTORS)


def extract_document(path: Path) -> list[DocumentSection]:
    extractor = _EXTRACTORS.get(path.suffix.lower())
    if extractor is None:
        raise ValueError(f"Unsupported file extension: {path.suffix}")

    sections = []
    for location, raw in extractor(path):
        paragraphs = re.split(r"\n\s*\n", raw.strip())
        text = "\n\n".join(" ".join(p.split()) for p in paragraphs)
        if text:
            sections.append(DocumentSection(text, location))
    return sections


def discover_files(root: Path) -> list[Path]:
    files = []
    for directory, dirs, names in os.walk(root):
        dirs[:] = [
            name
            for name in dirs
            if not name.startswith(".") and name not in {"node_modules", "__pycache__"}
        ]
        for name in names:
            path = Path(directory) / name
            if path.suffix.lower() in SUPPORTED_EXTENSIONS and path.is_file():
                files.append(path)
    return sorted(files)
