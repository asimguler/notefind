import hashlib
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from notefind.embedder import DEFAULT_MODEL, LocalEmbedder
from notefind.indexer import SearchEngine
from notefind.models import IndexStats, StoreStats
from notefind.store import VectorStore


class FakeEmbedder:
    def __init__(self) -> None:
        self.passages: list[str] = []

    def embed_query(self, text: str) -> np.ndarray:
        return np.array([1, 0] if "cat" in text else [0, 1], dtype=np.float32)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        self.passages.extend(texts)
        return np.stack([self.embed_query(text) for text in texts])


def test_search_uses_query_terms(tmp_path: Path) -> None:
    store = VectorStore(":memory:")
    engine = SearchEngine(store, FakeEmbedder())
    (tmp_path / "a.txt").write_text("General lecture notes")
    (tmp_path / "b.txt").write_text("Implement Comparable")
    engine.index_directory(tmp_path)
    assert engine.search("cat Comparable", top_k=1)[0].text == "Implement Comparable"
    store.close()


def test_incremental_index(tmp_path: Path) -> None:
    store = VectorStore(tmp_path / ".notefind" / "index.db")
    embedder = FakeEmbedder()
    engine = SearchEngine(store, embedder)
    a = tmp_path / "a.TXT"
    b = tmp_path / "b.md"
    a.write_text("cat")
    b.write_text("dog")
    events = []

    def progress(current: int, total: int, path: Path) -> None:
        events.append((current, total, path))

    assert engine.index_directory(tmp_path, progress) == IndexStats(2, 0, 0, 2)
    assert events == [(1, 2, a), (2, 2, b)]
    assert store.file_hashes()[str(a)] == hashlib.sha256(b"cat").hexdigest()
    assert engine.search("cat")[0].source_path == str(a)
    assert engine.search("cat", file_types=["md"])[0].text == "dog"

    events.clear()
    a.touch()
    assert engine.index_directory(tmp_path, progress) == IndexStats(0, 2, 0, 0)
    assert events == [(1, 2, a), (2, 2, b)]
    assert embedder.passages == ["cat", "dog"]

    timestamp = a.stat().st_mtime_ns
    a.write_text("fox")
    os.utime(a, ns=(timestamp, timestamp))
    assert engine.index_directory(tmp_path) == IndexStats(1, 1, 0, 1)
    assert embedder.passages == ["cat", "dog", "fox"]
    assert engine.search("cat", min_score=0.5) == []
    assert store.stats() == StoreStats(2, 2, {"txt": 1, "md": 1})

    b.unlink()
    assert engine.index_directory(tmp_path) == IndexStats(0, 1, 1, 0)
    assert store.stats() == StoreStats(1, 1, {"txt": 1})
    a.write_text(" ")
    assert engine.index_directory(tmp_path) == IndexStats(1, 0, 0, 0)
    assert store.stats() == StoreStats(1, 0, {"txt": 1})
    store.close()


def test_cleanup_is_scoped_to_root(tmp_path: Path) -> None:
    store = VectorStore(":memory:")
    engine = SearchEngine(store, FakeEmbedder())
    first = tmp_path / "notes"
    second = tmp_path / "notes-other"
    for root in (first, second):
        root.mkdir()
        note = root / "a.md"
        note.write_text("cat")
        engine.index_directory(root)
        note.unlink()
    assert engine.index_directory(first).files_removed == 1
    assert engine.search("cat")[0].source_path == str(second / "a.md")
    store.close()


def test_lazy_e5_prefixes_and_normalization() -> None:
    with patch("fastembed.TextEmbedding") as model:
        embedder = LocalEmbedder()
        model.assert_not_called()
        model.return_value.embed.side_effect = [[[3, 4], [0, 2]], [[4, 3]]]
        passages = embedder.embed_passages(["kedi", "cat"])
        model.assert_called_once_with(model_name=DEFAULT_MODEL, local_files_only=True)
        model.return_value.embed.assert_called_once_with(
            ["passage: kedi", "passage: cat"]
        )
        query = embedder.embed_query("kedi")
        model.return_value.embed.assert_called_with(["query: kedi"])
        assert passages.dtype == query.dtype == np.float32
        np.testing.assert_allclose(passages, [[0.6, 0.8], [0, 1]])
        np.testing.assert_allclose(query, [0.8, 0.6])
