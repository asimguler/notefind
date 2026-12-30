import os
from collections.abc import Iterator
from pathlib import Path
from threading import current_thread, main_thread
from time import monotonic
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMessageBox,
    QPushButton,
)
from typer.testing import CliRunner

from notefind.cli import app
from notefind.gui import workers
from notefind.gui.main_window import MainWindow, ResultCard


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def modes(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    calls = []

    class FakeEmbedder:
        def __init__(self, *, local_files_only: bool) -> None:
            assert current_thread() is not main_thread()
            calls.append(local_files_only)

        def embed_passages(self, texts: list[str]) -> np.ndarray:
            assert current_thread() is not main_thread()
            return np.array([[1, 0] for _ in texts], dtype=np.float32)

        def embed_query(self, text: str) -> np.ndarray:
            assert current_thread() is not main_thread()
            if text == "fail":
                raise RuntimeError("Model unavailable")
            return np.array([1, 0], dtype=np.float32)

    monkeypatch.setattr(workers, "LocalEmbedder", FakeEmbedder)
    return calls


def wait_until_idle(window: MainWindow) -> None:
    deadline = monotonic() + 5
    while window.worker is not None and monotonic() < deadline:
        QTest.qWait(10)
    assert window.worker is None
    assert window.search_button.isEnabled()
    assert window.progress.isHidden()


@pytest.fixture
def window(
    qt_app: QApplication, tmp_path: Path, modes: list[bool]
) -> Iterator[MainWindow]:
    view = MainWindow(tmp_path / "index.db", offline=True)
    view.show()
    qt_app.processEvents()
    yield view
    wait_until_idle(view)
    view.close()
    view.deleteLater()


def labels(window: MainWindow) -> list[str]:
    return [label.text() for label in window.scroll.findChildren(QLabel)]


def test_empty_window(window: MainWindow, tmp_path: Path, modes: list[bool]) -> None:
    assert window.files.text() == "0 indexed files"
    assert window.chunks.text() == "0 chunks"
    assert window.db_path.text() == str(tmp_path / "index.db")
    assert window.offline.isChecked()
    assert window.top_k.value() == 8
    assert window.selected_types() is None
    window.filters["pdf"].click()
    window.filters["md"].click()
    assert window.selected_types() == ["pdf", "md"]
    window.query.setText("notes")
    window.search_button.click()
    assert "No documents indexed yet" in labels(window)
    assert modes == []


@pytest.fixture
def indexed(window: MainWindow, tmp_path: Path) -> MainWindow:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "one.txt").write_text("First lecture")
    (notes / "two.md").write_text("Comparable<T> and sort")
    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(notes)):
        window.index_button.click()
    assert window.progress.isVisible()
    assert not window.search_button.isEnabled()
    wait_until_idle(window)
    assert window.files.text() == "2 indexed files", window.status.text()
    assert window.chunks.text() == "2 chunks"
    assert window.progress.maximum() == 2
    return window


def test_search_and_open(
    indexed: MainWindow, tmp_path: Path, modes: list[bool]
) -> None:
    indexed.filters["md"].click()
    indexed.query.setText("sort")
    QTest.keyClick(indexed.query, Qt.Key.Key_Return)
    wait_until_idle(indexed)
    assert modes == [True]
    assert "Comparable<T> and sort" in labels(indexed)
    assert "Section 1" in labels(indexed)
    assert "100.0%" in labels(indexed)
    path = tmp_path / "notes" / "two.md"
    assert str(path) in labels(indexed)
    cards = indexed.scroll.findChildren(ResultCard)
    assert len(cards) == 1
    with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
        cards[0].findChild(QPushButton).click()
        opened.assert_called_once_with(QUrl.fromLocalFile(str(path)))

    indexed.offline.click()
    indexed.filters["md"].click()
    indexed.filters["pdf"].click()
    indexed.search_button.click()
    wait_until_idle(indexed)
    assert "No matches" in labels(indexed)
    assert modes == [True, False]


def test_error_recovery_and_clear(indexed: MainWindow) -> None:
    indexed.query.setText("fail")
    indexed.search_button.click()
    wait_until_idle(indexed)
    assert "Model unavailable" in indexed.status.text()
    indexed.query.setText("lecture")
    indexed.top_k.setValue(1)
    indexed.search_button.click()
    wait_until_idle(indexed)
    assert len(indexed.scroll.findChildren(ResultCard)) == 1
    with patch.object(
        QMessageBox, "question", return_value=QMessageBox.StandardButton.No
    ):
        indexed.clear_button.click()
    assert indexed.files.text() == "2 indexed files"
    with patch.object(
        QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
    ):
        indexed.clear_button.click()
    assert indexed.files.text() == "0 indexed files"
    assert indexed.chunks.text() == "0 chunks"
    assert "No documents indexed yet" in labels(indexed)


def test_app_command(tmp_path: Path) -> None:
    db = tmp_path / "notes.db"
    with patch("notefind.gui.app.launch", return_value=0) as launch:
        result = CliRunner().invoke(app, ["app", "--db", str(db), "--offline"])
    assert result.exit_code == 0
    launch.assert_called_once_with(db, True)
