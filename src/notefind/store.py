import re
import sqlite3
from pathlib import Path

import numpy as np

from .models import SearchResult, StoreStats, TextChunk

_TOKEN = re.compile(r"[^\W_]+")
_COMMON_WORDS = {
    "the",
    "and",
    "for",
    "how",
    "what",
    "with",
    "bir",
    "için",
    "nasıl",
    "nedir",
}


def _terms(text: str) -> set[str]:
    # Casefolding capital dotted I introduces a combining dot.
    words = _TOKEN.findall(text.casefold().replace("i\u0307", "i"))
    return {word for word in words if len(word) >= 3 and word not in _COMMON_WORDS}


class VectorStore:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY,
                path TEXT NOT NULL UNIQUE,
                file_type TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                mtime REAL NOT NULL,
                indexed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY,
                file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                location TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                embedding BLOB NOT NULL,
                UNIQUE(file_id, chunk_index)
            );
        """)

    def close(self) -> None:
        self._db.close()

    def file_hashes(self) -> dict[str, str]:
        return dict(self._db.execute("SELECT path, sha256 FROM files"))

    def replace_file(
        self,
        path: str,
        file_type: str,
        sha256: str,
        mtime: float,
        chunks: list[TextChunk],
        embeddings: np.ndarray,
    ) -> None:
        vectors = np.asarray(embeddings, dtype=np.float32)
        if vectors.ndim != 2 or len(vectors) != len(chunks):
            raise ValueError("Expected one embedding per chunk")
        if chunks:
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            if not np.isfinite(norms).all() or (norms == 0).any():
                raise ValueError("Embeddings must be finite, nonzero vectors")
            vectors = vectors / norms

        with self._db:
            # Deleting the old file also removes its chunks in this transaction.
            self._db.execute("DELETE FROM files WHERE path = ?", (path,))
            if chunks:
                row = self._db.execute(
                    "SELECT length(embedding) FROM chunks LIMIT 1"
                ).fetchone()
                if row and row[0] != vectors[0].nbytes:
                    raise ValueError("Embedding dimension differs from the index")
            cursor = self._db.execute(
                "INSERT INTO files(path, file_type, sha256, mtime) VALUES (?, ?, ?, ?)",
                (path, file_type, sha256, mtime),
            )
            self._db.executemany(
                """INSERT INTO chunks(file_id, location, chunk_index, text, embedding)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    (
                        cursor.lastrowid,
                        chunk.location,
                        chunk.chunk_index,
                        chunk.text,
                        vector.tobytes(),
                    )
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ),
            )

    def remove_files(self, paths: list[str]) -> int:
        with self._db:
            return self._db.executemany(
                "DELETE FROM files WHERE path = ?", ((path,) for path in paths)
            ).rowcount

    def clear(self) -> None:
        with self._db:
            self._db.execute("DELETE FROM files")

    def stats(self) -> StoreStats:
        counts = dict(
            self._db.execute("SELECT file_type, count(*) FROM files GROUP BY file_type")
        )
        chunks = self._db.execute("SELECT count(*) FROM chunks").fetchone()[0]
        return StoreStats(sum(counts.values()), chunks, counts)

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 5,
        file_types: list[str] | None = None,
        min_score: float = 0.0,
        *,
        query_text: str = "",
    ) -> list[SearchResult]:
        if top_k <= 0 or file_types == []:
            return []
        query = np.asarray(query_vector, dtype=np.float32)
        norm = np.linalg.norm(query)
        if query.ndim != 1 or not np.isfinite(norm) or norm == 0:
            raise ValueError("Expected a finite, nonzero query vector")

        sql = """SELECT path, file_type, location, text, embedding
                 FROM chunks JOIN files ON files.id = chunks.file_id"""
        params = []
        if file_types:
            params = [kind.lower().lstrip(".") for kind in file_types]
            sql += " WHERE file_type IN (" + ",".join("?" for _ in params) + ")"
        rows = self._db.execute(sql + " ORDER BY chunks.id", params).fetchall()
        if not rows:
            return []
        matrix = np.frombuffer(b"".join(row[4] for row in rows), dtype=np.float32)
        scores = matrix.reshape(len(rows), -1) @ (query / norm)
        np.clip(scores, -1, 1, out=scores)
        terms = _terms(query_text)
        if terms:
            coverage = np.fromiter(
                (len(terms & _terms(row[3])) / len(terms) for row in rows),
                dtype=np.float32,
                count=len(rows),
            )
            # Limit the lift for weak semantic matches and taper it near 1.
            scores += coverage * np.minimum(0.12, 0.6 * (1 - scores))
        matches = np.flatnonzero(scores >= min_score)
        ranked = matches[np.argsort(-scores[matches], kind="stable")[:top_k]]
        return [SearchResult(*rows[i][:4], float(scores[i])) for i in ranked]
