from dataclasses import dataclass


@dataclass
class DocumentSection:
    text: str
    location: str


@dataclass
class TextChunk:
    source_path: str
    file_type: str
    location: str
    chunk_index: int
    text: str


@dataclass
class SearchResult:
    source_path: str
    file_type: str
    location: str
    text: str
    score: float


@dataclass
class IndexStats:
    files_indexed: int = 0
    files_skipped: int = 0
    files_removed: int = 0
    chunks_stored: int = 0


@dataclass
class StoreStats:
    total_files: int
    total_chunks: int
    file_type_counts: dict[str, int]
