import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ..config import default_db_path
from .main_window import MainWindow


def launch(db: Path | None = None, offline: bool = False) -> int:
    app = QApplication(sys.argv[:1])
    app.setApplicationName("notefind")
    app.setStyle("Fusion")
    window = MainWindow(db or default_db_path(), offline)
    window.show()
    return app.exec()
