import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn
from rich.table import Table
from rich.text import Text

from .config import default_db_path
from .embedder import LocalEmbedder
from .indexer import SearchEngine
from .store import VectorStore

app = typer.Typer(help="Index and search local documents.", no_args_is_help=True)
console = Console(markup=False, emoji=False)
Database = Annotated[
    Path,
    typer.Option(
        "--db",
        default_factory=default_db_path,
        dir_okay=False,
        help="SQLite index path (default ~/.notefind/index.db).",
    ),
]
Offline = Annotated[
    bool, typer.Option("--offline", help="Only use cached model files.")
]


@app.command("app")
def desktop(db: Database, offline: Offline = False) -> None:
    """Launch the desktop application."""
    from .gui.app import launch

    raise typer.Exit(launch(db, offline))


@contextmanager
def _open_store(db: Path) -> Iterator[VectorStore]:
    try:
        with closing(VectorStore(db)) as store:
            yield store
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def index(
    path: Annotated[Path, typer.Argument(exists=True, readable=True)],
    db: Database,
    offline: Offline = False,
) -> None:
    """Index a document or recursively scan a folder."""
    with (
        _open_store(db) as store,
        Progress(
            TextColumn("{task.description}", markup=False),
            BarColumn(),
            MofNCompleteColumn(),
            console=console,
        ) as progress,
    ):
        engine = SearchEngine(store, LocalEmbedder(local_files_only=offline))
        task = progress.add_task("Scanning", total=None)

        def update(current: int, total: int, file: Path) -> None:
            progress.update(
                task, description=file.name, completed=current - 1, total=total
            )

        run = engine.index_directory if path.is_dir() else engine.index_file
        stats = run(path, progress=update)
        count = stats.files_indexed + stats.files_skipped
        progress.update(task, description="Processed", total=count, completed=count)

    table = Table("Index summary", "Count")
    table.add_row("Files indexed", str(stats.files_indexed))
    table.add_row("Files skipped", str(stats.files_skipped))
    table.add_row("Files removed", str(stats.files_removed))
    table.add_row("Chunks stored", str(stats.chunks_stored))
    console.print(table)


@app.command()
def search(
    query: str,
    db: Database,
    top_k: Annotated[int, typer.Option(min=1)] = 5,
    file_types: Annotated[
        list[str] | None,
        typer.Option(
            "--type", help="Repeat or comma-separate file types, e.g. pdf,md."
        ),
    ] = None,
    min_score: Annotated[float, typer.Option(min=-1, max=1)] = 0.0,
    offline: Offline = False,
    as_json: Annotated[
        bool, typer.Option("--json", help="Print a JSON array.")
    ] = False,
) -> None:
    """Find passages matching a query, ranked by similarity."""
    filters = [
        kind.strip().lower().lstrip(".")
        for group in file_types or []
        for kind in group.split(",")
        if kind.strip()
    ]
    with _open_store(db) as store:
        if not store.stats().total_chunks:
            typer.echo(
                "Index is empty. Run notefind index <folder> first.", err=as_json
            )
            if as_json:
                typer.echo("[]")
            return
        engine = SearchEngine(store, LocalEmbedder(local_files_only=offline))
        results = engine.search(query, top_k, filters or None, min_score)

    if as_json:
        typer.echo(json.dumps([asdict(hit) for hit in results], ensure_ascii=False))
        return
    if not results:
        typer.echo("No matching passages.")
    for rank, hit in enumerate(results, 1):
        title = Text(f"#{rank}  {hit.score:.1%}  {hit.location}")
        body = Text(Path(hit.source_path).name, style="bold")
        body.append("\n" + hit.source_path, style="dim not bold")
        body.append("\n\n" + hit.text, style="not bold")
        console.print(Panel(body, title=title, title_align="left", border_style="cyan"))


@app.command()
def stats(db: Database) -> None:
    """Show index totals and file counts by type."""
    with _open_store(db) as store:
        totals = store.stats()
    table = Table("Index")
    table.add_column("Value", overflow="fold")
    table.add_row("Database", Text(str(db.resolve())))
    table.add_row("Total files", str(totals.total_files))
    table.add_row("Total chunks", str(totals.total_chunks))
    if totals.file_type_counts:
        table.add_section()
        for kind, count in sorted(totals.file_type_counts.items()):
            table.add_row(kind.upper(), str(count))
    console.print(table)


@app.command()
def clear(
    db: Database,
    yes: Annotated[bool, typer.Option("--yes", help="Skip confirmation.")] = False,
) -> None:
    """Remove all indexed data without changing source documents."""
    if not yes:
        typer.confirm(f"Clear the index at {db}?", abort=True)
    with _open_store(db) as store:
        store.clear()
    typer.echo("Index cleared.")
