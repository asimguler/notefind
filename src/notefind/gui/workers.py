from contextlib import closing
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..embedder import Embedder, LocalEmbedder
from ..indexer import SearchEngine
from ..models import IndexStats, SearchResult
from ..store import VectorStore


class _Worker(QThread):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, db: Path, offline: bool, embedder: Embedder | None) -> None:
        super().__init__()
        self.db = db
        self.offline = offline
        self.embedder = embedder

    def run(self) -> None:
        try:
            with closing(VectorStore(self.db)) as store:
                if self.embedder is None:
                    self.embedder = LocalEmbedder(local_files_only=self.offline)
                result = self.execute(SearchEngine(store, self.embedder))
        except Exception as exc:  # noqa: BLE001 - report third-party failures across the thread boundary
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.finished.emit(result)

    def execute(self, engine: SearchEngine) -> IndexStats | list[SearchResult]:
        raise NotImplementedError


class IndexWorker(_Worker):
    def __init__(
        self,
        db: Path,
        folder: Path,
        offline: bool = False,
        embedder: Embedder | None = None,
    ) -> None:
        super().__init__(db, offline, embedder)
        self.folder = folder

    def execute(self, engine: SearchEngine) -> IndexStats:
        def update(current: int, total: int, path: Path) -> None:
            self.progress.emit(current, total, str(path))

        return engine.index_directory(self.folder, progress=update)


class SearchWorker(_Worker):
    def __init__(
        self,
        db: Path,
        query: str,
        top_k: int = 8,
        file_types: list[str] | None = None,
        offline: bool = False,
        embedder: Embedder | None = None,
    ) -> None:
        super().__init__(db, offline, embedder)
        self.query = query
        self.top_k = top_k
        self.file_types = file_types

    def execute(self, engine: SearchEngine) -> list[SearchResult]:
        return engine.search(self.query, self.top_k, self.file_types)
