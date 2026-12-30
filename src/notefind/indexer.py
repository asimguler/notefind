import hashlib
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .chunker import chunk_sections
from .embedder import Embedder, LocalEmbedder
from .extractors import SUPPORTED_EXTENSIONS, discover_files, extract_document
from .models import IndexStats, SearchResult
from .store import VectorStore

ProgressCallback = Callable[[int, int, Path], None]


class SearchEngine:
    def __init__(self, store: VectorStore, embedder: Embedder | None = None) -> None:
        self.store = store
        self.embedder = embedder if embedder is not None else LocalEmbedder()

    def index_directory(
        self,
        root: Path,
        progress: ProgressCallback | None = None,
    ) -> IndexStats:
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(root)

        return self._index_paths(discover_files(root), progress, root)

    def index_file(
        self, path: Path, progress: ProgressCallback | None = None
    ) -> IndexStats:
        path = path.parent.resolve(strict=True) / path.name
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file: {path}")
        return self._index_paths([path], progress)

    def _index_paths(
        self,
        paths: list[Path],
        progress: ProgressCallback | None,
        root: Path | None = None,
    ) -> IndexStats:
        previous = self.store.file_hashes()
        stats = IndexStats()
        for current, path in enumerate(paths, 1):
            if progress is not None:
                progress(current, len(paths), path)
            source = str(path)
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()

            if previous.pop(source, None) == digest:
                stats.files_skipped += 1
            else:
                file_type = path.suffix.lower().lstrip(".")
                chunks = chunk_sections(source, file_type, extract_document(path))
                embeddings = (
                    self.embedder.embed_passages([chunk.text for chunk in chunks])
                    if chunks
                    else np.empty((0, 0), dtype=np.float32)
                )
                self.store.replace_file(
                    source, file_type, digest, path.stat().st_mtime, chunks, embeddings
                )
                stats.files_indexed += 1
                stats.chunks_stored += len(chunks)

        if root is None:
            return stats
        deleted = [
            name
            for name in previous
            if Path(name).is_relative_to(root) and not Path(name).is_file()
        ]
        stats.files_removed = self.store.remove_files(deleted)
        return stats

    def search(
        self,
        query: str,
        top_k: int = 5,
        file_types: list[str] | None = None,
        min_score: float = 0.0,
    ) -> list[SearchResult]:
        vector = self.embedder.embed_query(query)
        return self.store.search(vector, top_k, file_types, min_score, query_text=query)
