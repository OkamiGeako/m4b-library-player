#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from audiobook_core import LibraryDB, format_time, iter_audio_files, scan_into_library, title_from_path


def test_title_from_path():
    assert title_from_path(Path("The-Hobbit_book-1.m4b")) == "The Hobbit book 1"


def test_format_time():
    assert format_time(0) == "0:00"
    assert format_time(65 * 1_000_000_000) == "1:05"
    assert format_time(3661 * 1_000_000_000) == "1:01:01"


def test_scan_and_progress(tmp_path):
    folder = tmp_path / "Books"
    folder.mkdir()
    book = folder / "My_Book.m4b"
    book.write_bytes(b"not real audio, just a scanner test")
    ignored = folder / "notes.txt"
    ignored.write_text("ignore me")

    db = LibraryDB(tmp_path / "library.sqlite3")
    assert list(iter_audio_files([folder])) == [book.resolve()]
    assert scan_into_library(db, [folder]) == 1
    books = db.list_books()
    assert len(books) == 1
    assert books[0].title == "My Book"

    db.save_progress(book, 12_000_000_000, 100_000_000_000)
    updated = db.list_books()[0]
    assert updated.progress_ns == 12_000_000_000
    assert updated.duration_ns == 100_000_000_000

    book.unlink()
    assert db.remove_missing() == 1
    assert db.list_books() == []
    db.close()
