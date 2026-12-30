import hashlib
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .chunker import chunk_sections
from .embedder import Embedder, LocalEmbedder
from .extractors import discover_files, extract_document
from .models import IndexStats, SearchResult
from .store import VectorStore


class SearchEngine:
    def __init__(self, store: VectorStore, embedder: Embedder | None = None) -> None:
        self.store = store
        self.embedder = embedder if embedder is not None else LocalEmbedder()

    def index_directory(
        self,
        root: Path,
        progress: Callable[[int, int, Path], None] | None = None,
    ) -> IndexStats:
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(root)

        paths = discover_files(root)
        previous = self.store.file_hashes()
        stats = IndexStats()
        for current, path in enumerate(paths, 1):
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
            if progress is not None:
                progress(current, len(paths), path)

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
        return self.store.search(vector, top_k, file_types, min_score)
