#!/usr/bin/env python3
"""Core database and library scanning for M4B Library Player."""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

SUPPORTED_EXTENSIONS = {".m4b", ".m4a", ".mp3", ".aac"}


@dataclass(frozen=True)
class Book:
    id: int | None
    path: str
    title: str
    author: str = ""
    duration_ns: int = 0
    progress_ns: int = 0


class LibraryDB:
    def __init__(self, db_path: str | os.PathLike[str]) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.init_schema()

    def init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                author TEXT DEFAULT '',
                duration_ns INTEGER DEFAULT 0,
                progress_ns INTEGER DEFAULT 0,
                mtime REAL DEFAULT 0,
                added_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_books_title ON books(title)")
        self.conn.commit()

    def upsert_book(self, path: str | os.PathLike[str], title: str | None = None, author: str = "", duration_ns: int = 0) -> None:
        p = Path(path).expanduser().resolve()
        stat = p.stat()
        clean_title = title or title_from_path(p)
        self.conn.execute(
            """
            INSERT INTO books(path, title, author, duration_ns, mtime)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                title=excluded.title,
                author=excluded.author,
                duration_ns=CASE WHEN excluded.duration_ns > 0 THEN excluded.duration_ns ELSE books.duration_ns END,
                mtime=excluded.mtime,
                updated_at=CURRENT_TIMESTAMP
            """,
            (str(p), clean_title, author, int(duration_ns), stat.st_mtime),
        )
        self.conn.commit()

    def list_books(self, search: str = "") -> list[Book]:
        if search.strip():
            needle = f"%{search.strip()}%"
            rows = self.conn.execute(
                "SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR path LIKE ? ORDER BY title COLLATE NOCASE",
                (needle, needle, needle),
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM books ORDER BY title COLLATE NOCASE").fetchall()
        return [Book(row["id"], row["path"], row["title"], row["author"] or "", row["duration_ns"] or 0, row["progress_ns"] or 0) for row in rows]

    def get_book(self, book_id: int) -> Book | None:
        row = self.conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
        if not row:
            return None
        return Book(row["id"], row["path"], row["title"], row["author"] or "", row["duration_ns"] or 0, row["progress_ns"] or 0)

    def save_progress(self, path: str | os.PathLike[str], progress_ns: int, duration_ns: int = 0) -> None:
        if duration_ns > 0:
            self.conn.execute("UPDATE books SET progress_ns=?, duration_ns=?, updated_at=CURRENT_TIMESTAMP WHERE path=?", (int(progress_ns), int(duration_ns), str(Path(path).resolve())))
        else:
            self.conn.execute("UPDATE books SET progress_ns=?, updated_at=CURRENT_TIMESTAMP WHERE path=?", (int(progress_ns), str(Path(path).resolve())))
        self.conn.commit()

    def remove_missing(self) -> int:
        rows = self.conn.execute("SELECT id, path FROM books").fetchall()
        removed = 0
        for row in rows:
            if not Path(row["path"]).exists():
                self.conn.execute("DELETE FROM books WHERE id=?", (row["id"],))
                removed += 1
        self.conn.commit()
        return removed

    def close(self) -> None:
        self.conn.close()


def title_from_path(path: Path) -> str:
    return path.stem.replace("_", " ").replace("-", " ").strip() or path.name


def iter_audio_files(roots: Iterable[str | os.PathLike[str]]) -> Iterable[Path]:
    for root in roots:
        base = Path(root).expanduser()
        if base.is_file() and base.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield base.resolve()
            continue
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for filename in filenames:
                p = Path(dirpath) / filename
                if p.suffix.lower() in SUPPORTED_EXTENSIONS:
                    yield p.resolve()


def scan_into_library(db: LibraryDB, roots: Iterable[str | os.PathLike[str]]) -> int:
    count = 0
    seen: set[str] = set()
    for audio_path in iter_audio_files(roots):
        spath = str(audio_path)
        if spath in seen:
            continue
        seen.add(spath)
        db.upsert_book(audio_path)
        count += 1
    return count


def format_time(ns: int) -> str:
    seconds = max(0, int(ns / 1_000_000_000))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:d}:{s:02d}"


def app_data_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "m4b-library-player"


def default_db_path() -> Path:
    return app_data_dir() / "library.sqlite3"
