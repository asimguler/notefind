import json
import re
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from notefind import cli
from notefind.store import VectorStore

runner = CliRunner()


@pytest.fixture
def modes(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    calls = []

    class FakeEmbedder:
        def __init__(self, *, local_files_only: bool) -> None:
            calls.append(local_files_only)

        def embed_query(self, text: str) -> np.ndarray:
            return np.array([1, 0] if "cat" in text else [0, 1], dtype=np.float32)

        def embed_passages(self, texts: list[str]) -> np.ndarray:
            return np.stack([self.embed_query(text) for text in texts])

    monkeypatch.setattr(cli, "LocalEmbedder", FakeEmbedder)
    return calls


@pytest.fixture
def db(tmp_path: Path, modes: list[bool]) -> Path:
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "cat.txt").write_text("cat [bold]kedi[/bold]")
    (folder / "nested").mkdir()
    (folder / "nested" / "dog.md").write_text("köpek")
    path = tmp_path / "index.db"
    result = runner.invoke(cli.app, ["index", str(folder), "--db", str(path)])
    assert result.exit_code == 0, result.output
    assert re.search(r"Files indexed\D+2", result.stdout)
    assert re.search(r"Chunks stored\D+2", result.stdout)
    return path


def test_single_file(tmp_path: Path, modes: list[bool]) -> None:
    note = tmp_path / "one.txt"
    note.write_text("cat")
    (tmp_path / "other.md").write_text("dog")
    db = tmp_path / "test.db"
    args = ["index", str(note), "--offline", "--db", str(db)]
    assert runner.invoke(cli.app, args).exit_code == 0
    result = runner.invoke(cli.app, args)
    assert re.search(r"Files skipped\D+1", result.stdout)
    assert modes == [True, True]
    store = VectorStore(db)
    assert list(store.file_hashes()) == [str(note)]
    store.close()


def test_search(db: Path, modes: list[bool]) -> None:
    result = runner.invoke(
        cli.app, ["search", "cat", "--db", str(db), "--offline", "--top-k", "1"]
    )
    assert result.exit_code == 0, result.output
    assert modes == [False, True]
    for value in ("#1", "100.0%", "cat.txt", "Section 1", "cat [bold]kedi[/bold]"):
        assert value in result.stdout
    assert "dog.md" not in result.stdout


@pytest.mark.parametrize(
    "options",
    [
        ["--type", "md"],
        ["--type", "pdf,md"],
        ["--type", "pdf", "--type", "md"],
    ],
)
def test_json_filter(db: Path, options: list[str]) -> None:
    result = runner.invoke(
        cli.app, ["search", "cat", "--db", str(db), "--json", *options]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == [
        {
            "source_path": str(db.parent / "notes" / "nested" / "dog.md"),
            "file_type": "md",
            "location": "Section 1",
            "text": "köpek",
            "score": 0.0,
        }
    ]


def test_min_score(db: Path) -> None:
    result = runner.invoke(
        cli.app, ["search", "cat", "--db", str(db), "--json", "--min-score", "0.5"]
    )
    assert [hit["file_type"] for hit in json.loads(result.stdout)] == ["txt"]


def test_empty_index(tmp_path: Path, modes: list[bool]) -> None:
    args = ["search", "cat", "--db", str(tmp_path / "empty.db")]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0
    assert "notefind index <folder>" in result.stdout
    result = runner.invoke(cli.app, [*args, "--json"])
    assert json.loads(result.stdout) == []
    assert "notefind index <folder>" in result.stderr
    assert modes == []


def test_stats_and_clear(db: Path) -> None:
    args = ["--db", str(db)]
    declined = runner.invoke(cli.app, ["clear", *args], input="n\n")
    assert declined.exit_code != 0
    stats = runner.invoke(cli.app, ["stats", *args])
    assert stats.exit_code == 0
    assert str(db) in re.sub(r"[\s│]", "", stats.stdout)
    for label, count in [
        ("Total files", 2),
        ("Total chunks", 2),
        ("TXT", 1),
        ("MD", 1),
    ]:
        assert re.search(rf"{label}\D+{count}", stats.stdout)
    cleared = runner.invoke(cli.app, ["clear", "--yes", *args])
    assert cleared.exit_code == 0
    assert "Index cleared" in cleared.stdout
    stats = runner.invoke(cli.app, ["stats", *args])
    assert re.search(r"Total files\D+0", stats.stdout)
    assert re.search(r"Total chunks\D+0", stats.stdout)
    assert (db.parent / "notes" / "cat.txt").exists()


def test_default_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    result = runner.invoke(cli.app, ["stats"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / ".notefind" / "index.db").is_file()
