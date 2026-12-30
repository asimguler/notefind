from contextlib import closing
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Slot
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QDesktopServices,
    QIcon,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..embedder import Embedder
from ..models import IndexStats, SearchResult
from ..store import VectorStore
from .styles import THEME
from .workers import IndexWorker, SearchWorker


def _label(text: str, style: str = "") -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    label.setObjectName(style)
    return label


def _logo() -> QPixmap:
    image = QPixmap()
    image.loadFromData(b"""
    <svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 40 40">
      <rect width="40" height="40" rx="11" fill="#71e0c2"/>
      <g stroke="#0f302b" stroke-width="2.6" stroke-linecap="round" fill="none">
        <path d="M10 11h19M10 18h8M10 25h5"/>
        <circle cx="24" cy="23" r="5.5"/><path d="m28 27 4 4"/>
      </g>
    </svg>""")
    image.setDevicePixelRatio(2)
    return image


class ResultCard(QFrame):
    def __init__(self, rank: int, hit: SearchResult) -> None:
        super().__init__()
        self.setObjectName("card")
        self.path = hit.source_path
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(9)
        row = QHBoxLayout()
        row.addWidget(_label(f"{rank:02}", "muted"))
        name = _label(Path(self.path).name, "metric")
        name.setWordWrap(True)
        row.addWidget(name, 1)
        row.addWidget(_label(hit.location, "muted"))
        row.addWidget(_label(f"{hit.score:.1%}", "badge"))
        button = QPushButton("Open File")
        button.clicked.connect(self.open_file)
        row.addWidget(button)
        layout.addLayout(row)
        path = _label(self.path, "muted")
        snippet = _label(hit.text)
        for label in (path, snippet):
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(label)

    @Slot()
    def open_file(self) -> None:
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(self.path)):
            QMessageBox.warning(self, "Cannot open file", self.path)


class MainWindow(QMainWindow):
    def __init__(self, db: Path, offline: bool = False) -> None:
        super().__init__()
        self.db = db.resolve()
        self.worker: IndexWorker | SearchWorker | None = None
        self.embedder: Embedder | None = None
        self.setWindowTitle("notefind")
        self.setStyleSheet(THEME)
        self.resize(1020, 740)
        base = QWidget(objectName="base")
        self.setCentralWidget(base)
        layout = QVBoxLayout(base)
        layout.setContentsMargins(32, 26, 32, 20)
        layout.setSpacing(18)
        layout.addLayout(self._header(offline))
        layout.addWidget(self._summary())
        self.controls = self._search_controls()
        layout.addWidget(self.controls)

        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = _label("", "muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        self.refresh_stats()
        self._show_results([])
        self.query.setFocus()

    def _header(self, offline: bool) -> QHBoxLayout:
        header = QHBoxLayout()
        logo = _logo()
        self.setWindowIcon(QIcon(logo))
        mark = QLabel()
        mark.setPixmap(logo)
        header.addWidget(mark)
        header.addWidget(_label("notefind", "brand"))
        header.addStretch()
        self.offline = QCheckBox("Offline mode")
        self.offline.setToolTip("Use only cached model files")
        self.offline.setChecked(offline)
        self.offline.toggled.connect(self._reset_embedder)
        header.addWidget(self.offline)
        header.addSpacing(12)
        self.index_button = QPushButton("Select Folder && Index")
        self.index_button.clicked.connect(self.select_folder)
        header.addWidget(self.index_button)
        return header

    def _summary(self) -> QFrame:
        summary = QFrame(objectName="summary")
        row = QHBoxLayout(summary)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(20)
        self.files = _label("", "metric")
        self.chunks = _label("", "metric")
        row.addWidget(self.files)
        row.addWidget(self.chunks)
        self.db_path = _label(str(self.db), "muted")
        self.db_path.setWordWrap(True)
        self.db_path.setToolTip(str(self.db))
        self.db_path.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self.db_path, 1)
        self.clear_button = QPushButton("Clear Index", objectName="clear")
        self.clear_button.clicked.connect(self.clear_index)
        row.addWidget(self.clear_button)
        return summary

    def _search_controls(self) -> QWidget:
        panel = QWidget()
        controls = QVBoxLayout(panel)
        controls.setContentsMargins(0, 4, 0, 0)
        controls.setSpacing(14)
        search = QHBoxLayout()
        self.query = QLineEdit(placeholderText="Search your documents…")
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self.search)
        search.addWidget(self.query, 1)
        self.search_button = QPushButton("Search", objectName="primary")
        self.search_button.setMinimumWidth(112)
        self.search_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding
        )
        self.search_button.clicked.connect(self.search)
        search.addWidget(self.search_button)
        controls.addLayout(search)

        filters = QHBoxLayout()
        filters.setSpacing(16)
        filters.addWidget(_label("File types", "muted"))
        self.filters = {}
        for kind in ("pdf", "pptx", "docx", "md", "txt"):
            check = QCheckBox(kind.upper())
            self.filters[kind] = check
            filters.addWidget(check)
        filters.addStretch()
        filters.addWidget(_label("Max results", "muted"))
        self.top_k = QSpinBox()
        palette = self.top_k.palette()
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e9eef6"))
        self.top_k.setPalette(palette)
        self.top_k.setButtonSymbols(QSpinBox.ButtonSymbols.PlusMinus)
        self.top_k.setRange(1, 100)
        self.top_k.setValue(8)
        filters.addWidget(self.top_k)
        controls.addLayout(filters)
        return panel

    def refresh_stats(self) -> None:
        with closing(VectorStore(self.db)) as store:
            stats = store.stats()
        self.files.setText(
            "1 indexed file"
            if stats.total_files == 1
            else f"{stats.total_files:,} indexed files"
        )
        self.chunks.setText(
            "1 chunk" if stats.total_chunks == 1 else f"{stats.total_chunks:,} chunks"
        )
        self.has_files = bool(stats.total_files)
        self.has_chunks = bool(stats.total_chunks)
        self.clear_button.setEnabled(self.has_files and self.worker is None)

    @Slot()
    def _reset_embedder(self) -> None:
        self.embedder = None

    @Slot()
    def select_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select a folder to index")
        if folder:
            self.status.setText("Scanning folder…")
            self._start(
                IndexWorker(
                    self.db, Path(folder), self.offline.isChecked(), self.embedder
                )
            )

    @Slot()
    def clear_index(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear index",
            "Remove all indexed data? Your original files will be kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            with closing(VectorStore(self.db)) as store:
                store.clear()
            self.refresh_stats()
            self._show_results([])
            self.status.setText("Index cleared.")

    def selected_types(self) -> list[str] | None:
        return [key for key, box in self.filters.items() if box.isChecked()] or None

    @Slot()
    def search(self) -> None:
        query = self.query.text().strip()
        if not self.has_chunks:
            self._show_results([])
            return
        if not query:
            self.query.setFocus()
            return
        self.status.setText("Searching…")
        self._start(
            SearchWorker(
                self.db,
                query,
                self.top_k.value(),
                self.selected_types(),
                self.offline.isChecked(),
                self.embedder,
            )
        )

    def _start(self, worker: IndexWorker | SearchWorker) -> None:
        self.worker = worker
        for control in (
            self.index_button,
            self.clear_button,
            self.offline,
            self.controls,
        ):
            control.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        worker.progress.connect(self._progress)
        worker.finished.connect(self._finished)
        worker.failed.connect(self._failed)
        worker.start()

    @Slot(int, int, str)
    def _progress(self, current: int, total: int, path: str) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(current - 1)
        self.status.setText(f"Indexing {current} of {total}   ·   {Path(path).name}")

    @Slot(object)
    def _finished(self, result: IndexStats | list[SearchResult]) -> None:
        self.embedder = self.worker.embedder
        if isinstance(result, IndexStats):
            self.refresh_stats()
            self._show_results([])
            self.status.setText(
                f"{result.files_indexed} indexed   ·   {result.files_skipped} unchanged"
                f"   ·   {result.files_removed} removed   ·   {result.chunks_stored} chunks stored"
            )
        else:
            self._show_results(result, searched=True)
            self.status.setText(
                "1 result" if len(result) == 1 else f"{len(result)} results"
            )
        self._release_worker()

    @Slot(str)
    def _failed(self, message: str) -> None:
        if isinstance(self.worker, IndexWorker):
            self.refresh_stats()
            self._show_results([])
        self.status.setText(f"Error: {message}")
        self._release_worker()

    def _release_worker(self) -> None:
        # The result signal can arrive just before QThread.run returns.
        if self.worker.isRunning():
            QTimer.singleShot(10, self._release_worker)
            return
        self.worker.deleteLater()
        self.worker = None
        self.progress.hide()
        self.index_button.setEnabled(True)
        self.clear_button.setEnabled(self.has_files)
        self.controls.setEnabled(True)
        self.offline.setEnabled(True)
        self.query.setFocus()

    def _show_results(self, hits: list[SearchResult], searched: bool = False) -> None:
        page = QWidget(objectName="results")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(12)
        if not hits:
            if searched:
                title, message = (
                    "No matches",
                    "Try another phrase or clear the file type filters.",
                )
            elif not self.has_files:
                title, message = (
                    "No documents indexed yet",
                    "Select a folder to start searching your documents.",
                )
            elif not self.has_chunks:
                title, message = (
                    "No searchable text",
                    "Choose a folder with documents that contain text.",
                )
            else:
                title, message = (
                    "Ready to search",
                    "Enter a question or a few keywords above.",
                )
            layout.addStretch()
            layout.addWidget(_label(title, "heading"), 0, Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(_label(message, "muted"), 0, Qt.AlignmentFlag.AlignCenter)
        for rank, hit in enumerate(hits, 1):
            layout.addWidget(ResultCard(rank, hit))
        layout.addStretch()
        self.scroll.setWidget(page)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker is not None:
            self.status.setText(
                "Wait for the current operation to finish before closing."
            )
            event.ignore()
        else:
            event.accept()
