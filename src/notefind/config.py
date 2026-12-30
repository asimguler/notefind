from pathlib import Path


def default_db_path() -> Path:
    path = Path.home() / ".notefind" / "index.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
