import sqlite3
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from notefind.models import StoreStats, TextChunk
from notefind.store import VectorStore


@pytest.fixture
def store(tmp_path: Path) -> Iterator[VectorStore]:
    db = VectorStore(tmp_path / "index.db")
    try:
        yield db
    finally:
        db.close()


def test_cosine_ranking_and_filters(store: VectorStore) -> None:
    chunks = [
        TextChunk("a.pdf", "pdf", "Page 1", 0, "partial"),
        TextChunk("a.pdf", "pdf", "Page 2", 1, "opposite"),
    ]
    store.replace_file(
        "a.pdf", "pdf", "first", 1, chunks, np.array([[30, 40], [-1, 0]])
    )
    note = TextChunk("b.md", "md", "Section 1", 0, "closest")
    store.replace_file("b.md", "md", "second", 2, [note], np.array([[1, 0]]))
    assert store.stats() == StoreStats(2, 3, {"md": 1, "pdf": 1})

    query = np.array([2, 0])
    hits = store.search(query)
    assert [hit.text for hit in hits] == ["closest", "partial"]
    assert [hit.score for hit in hits] == pytest.approx([1, 0.6])
    assert hits[1].location == "Page 1"
    assert store.search(query, top_k=1) == hits[:1]
    assert store.search(query, min_score=0.7) == hits[:1]
    assert store.search(query, file_types=["pdf"], top_k=1) == hits[1:]
    assert store.search(query, file_types=[]) == []
    assert store.search(query, min_score=-1)[-1].text == "opposite"

    store.clear()
    assert store.stats() == StoreStats(0, 0, {})
    assert store.search(query) == []


def test_hybrid_ranking(store: VectorStore) -> None:
    texts = [
        "Lecture notes: assorted examples and exceptional cases",
        "Sıralama ve karşılaştırma işlemleri",
        "Collections.sort(items) requires Comparable. Handle Exception here.",
    ]
    chunks = [
        TextChunk("java.pdf", "pdf", f"Page {i + 1}", i, text)
        for i, text in enumerate(texts)
    ]
    cosine = np.array([0.88, 0.85, 0.78])
    vectors = np.column_stack((cosine, np.sqrt(1 - cosine**2)))
    store.replace_file("java.pdf", "pdf", "hash", 1, chunks, vectors)
    vector = np.array([1, 0])
    assert store.search(vector, top_k=1)[0].text == texts[0]

    query = "comparable SORT exception"
    hits = store.search(vector, query_text=query)
    assert [hit.text for hit in hits] == [texts[2], texts[0], texts[1]]
    assert 1 >= hits[0].score > hits[1].score > hits[2].score
    assert [hit.score for hit in hits[1:]] == pytest.approx([0.88, 0.85])
    assert store.search(vector, query_text=query, top_k=1, min_score=0.89) == hits[:1]
    assert store.search(vector, query_text="İŞLEMLERİ")[0].text == texts[1]


def test_failed_replacement_rolls_back(store: VectorStore) -> None:
    original = TextChunk("a.txt", "txt", "Section 1", 0, "original")
    store.replace_file("a.txt", "txt", "old", 1, [original], np.array([[1, 0]]))
    duplicate = TextChunk("a.txt", "txt", "Section 1", 0, "changed")
    with pytest.raises(sqlite3.IntegrityError):
        store.replace_file("a.txt", "txt", "new", 2, [duplicate, duplicate], np.eye(2))
    assert store.file_hashes() == {"a.txt": "old"}
    assert store.search(np.array([1, 0]))[0].text == "original"


def test_persistent_float32_vectors(tmp_path: Path) -> None:
    path = tmp_path / "index.db"
    store = VectorStore(path)
    chunk = TextChunk("a.txt", "txt", "Section 1", 0, "note")
    store.replace_file("a.txt", "txt", "hash", 1, [chunk], np.array([[3, 4]]))
    store.close()
    db = sqlite3.connect(path)
    blob = db.execute("SELECT embedding FROM chunks").fetchone()[0]
    db.close()
    np.testing.assert_allclose(np.frombuffer(blob, dtype=np.float32), [0.6, 0.8])
    reopened = VectorStore(path)
    assert reopened.search(np.array([3, 4]))[0].text == "note"
    reopened.close()
