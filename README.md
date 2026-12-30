# notefind

Search local documents by meaning and exact terms from a terminal or a native desktop app.

[![CI](https://github.com/asimguler/notefind/actions/workflows/ci.yml/badge.svg)](https://github.com/asimguler/notefind/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)](pyproject.toml)
[![License MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

## Features

- Search English notes with a Turkish question, or vice versa. [Multilingual E5 Small](https://huggingface.co/intfloat/multilingual-e5-small) runs locally through FastEmbed and ONNX Runtime.
- Index PDF, PowerPoint, Word, Markdown and plain text files (`.pdf`, `.pptx`, `.docx`, `.md`, `.txt`). Results include the source path and page or slide number where available.
- Repair artificial letter spacing in PDF prose and code. PDFs need a text layer. Image-only scans require OCR before indexing.
- Re-index a folder incrementally. SHA-256 checks skip unchanged files, changed files replace their old chunks, and deleted files drop out of that folder's index.
- Rank passages by cosine similarity with a bounded boost for exact query terms such as `Comparable` and `sort`.
- Use the same SQLite index from the `notefind` CLI and the PySide6 desktop app.

## Screenshots

![Desktop search for how to create a custom exception class](docs/assets/gui-search2.png)

*Ranked passages show the source file, page, score and matching text. Open File launches the system viewer.*

| Before indexing | Indexing a folder |
| --- | --- |
| ![Empty index with offline mode selected](docs/assets/gui-search.png) | ![Progress bar showing the thirteenth file of thirteen](docs/assets/gui-search1.png) |
| Choose a folder and set offline mode. | Follow the current file and progress. |

![Offline CLI search with a Turkish query and English PDF results](docs/assets/cli-search.png)

*A Turkish query retrieves English lecture notes with page references.*

## Installation

Use Python 3.11 or newer. Clone the repository, then run the commands for your platform from the directory containing `pyproject.toml`.

```sh
git clone https://github.com/asimguler/notefind.git
cd notefind
```

### Linux

On Ubuntu or Debian, install the virtual environment tools if needed.

```sh
sudo apt update
sudo apt install python3 python3-venv python3-pip
```

On Arch Linux, install Python and pip.

```sh
sudo pacman -S python python-pip
```

On either distribution, check the interpreter version and create a virtual environment.

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
pip install .
```

For user-wide access to both launchers from any directory, you can use [pipx](https://pipx.pypa.io/) instead of a project environment. With pipx installed, run these commands in a fresh shell from the repository root.

```sh
pipx install .
pipx ensurepath
```

Restart the shell if pipx updated your `PATH`.

### Windows (PowerShell)

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install .
```

### macOS

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
pip install .
```

### First run and offline mode

The first operation that embeds text downloads and caches `intfloat/multilingual-e5-small`. Allow about **470 MB** for [the configured ONNX model](https://huggingface.co/intfloat/multilingual-e5-small/tree/main/onnx), plus tokenizer and configuration files. The roughly 120 MB quantized variant in that repository is a different file.

Index a folder containing searchable text while online once. Afterward, pass `--offline` to `index`, `search` or `app` to use only cached model files. In the desktop app, the **Offline mode** checkbox controls the same setting. If the cache is missing, offline embedding fails until the model is downloaded again.

## Usage

Activate your virtual environment in each new terminal unless you installed with pipx. Run `notefind --help` or `notefind search --help` for command details.

### Index and search

Replace `./notes` with a folder containing your documents. The first command scans subfolders. You can also index an individual file.

```sh
notefind index ./notes
notefind stats
notefind search "how to create a custom exception class" --offline
notefind search "alt sınıf üst sınıfın metodunu nasıl ezer" --top-k 3 --offline
notefind index ./notes/lecture.pdf --offline
```

Re-run `notefind index ./notes --offline` after adding, editing or removing files. A single-file update leaves neighboring files alone.

### Filter and export results

```sh
notefind search "Comparable sort" --type pdf,pptx --top-k 8
notefind search "exception handling" --type pdf --type md --min-score 0.8
notefind search "inheritance" --offline --json > results.json
```

| Search option | Behavior |
| --- | --- |
| `--type` | Repeat the flag or separate extensions with commas. Omit it to search all formats. |
| `--top-k` | Maximum number of passages, default 5. |
| `--min-score` | Minimum hybrid score from -1 to 1, default 0.0. Use `0.8` for 80%. Scores express ranking strength, not probabilities. |
| `--json` | Write an array of results with `source_path`, `file_type`, `location`, `text` and numeric `score`. An empty search result produces `[]`. |

### Desktop app

Choose one launcher.

```sh
notefind app
notefind app --offline
notefind-gui
```

Use **Select Folder & Index**, then enter a query and press Enter or click **Search**. Leave all file types unchecked to search every format. **Max results** defaults to 8. Use **Open File** to inspect the source document.

### Manage the index

The default database is `~/.notefind/index.db` on Linux and macOS, or `%USERPROFILE%\.notefind\index.db` on Windows. It contains extracted text, paths and embeddings. Use the same `--db` path on each command to keep a separate collection.

```sh
notefind index ./notes --db ./course.db
notefind search "polymorphism" --db ./course.db --offline
notefind app --db ./course.db --offline
notefind stats --db ./course.db
```

`notefind clear` prompts before removing all entries from the default index. To clear a specific collection, run `notefind clear --db ./course.db`. Add `--yes` to skip confirmation. Clearing the index leaves source documents and cached model files intact.

## Architecture

```text
Extractors (PDF, PPTX, DOCX, Markdown, text)
    -> Sentence-aware overlapping chunker
    -> Local ONNX E5 embedder
    -> SQLite + NumPy vector store and hybrid ranking
    -> Typer/Rich CLI and PySide6 desktop UI (QThread workers)
```

- **Indexing** keeps sections separate and prefers sentence or word boundaries. Chunks default to 500 characters with a target overlap of 80.
- **Embedding** prefixes passages with `passage: ` and queries with `query: `. SQLite stores normalized float32 vectors alongside the text.
- **Search** filters by file type, computes vectorized dot products in NumPy and adds up to 0.12 for query term overlap before applying the score threshold and result limit.
- **Desktop workers** use the same search engine as the CLI. Each worker opens its own SQLite connection and reports progress or results through Qt signals.

## Development and testing

From the repository root, activate a virtual environment and install the editable package with the development extras.

```sh
pip install -e ".[dev]"
ruff check src tests
QT_QPA_PLATFORM=offscreen pytest -v
```

In PowerShell, use the following commands for the test step.

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
pytest -v
Remove-Item Env:QT_QPA_PLATFORM
```

Tests generate temporary documents and use fake embeddings, so they run without downloading model weights. [CI](.github/workflows/ci.yml) runs lint and offscreen tests on Ubuntu with Python 3.11 and 3.12.

## License

[MIT](LICENSE) © 2026 Hasan Asım Güler.
