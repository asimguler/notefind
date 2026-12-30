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
