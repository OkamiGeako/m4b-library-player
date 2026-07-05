#!/usr/bin/env python3
"""Tk/GStreamer local audiobook player for .m4b files."""
from __future__ import annotations

import argparse
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from audiobook_core import Book, LibraryDB, default_db_path, format_time, scan_into_library

try:
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst, GLib
except Exception as exc:  # pragma: no cover - user-facing import failure
    Gst = None
    GLib = None
    GI_IMPORT_ERROR = exc
else:
    GI_IMPORT_ERROR = None


class GstPlayer:
    def __init__(self) -> None:
        if Gst is None:
            raise RuntimeError(f"GStreamer Python bindings are unavailable: {GI_IMPORT_ERROR}")
        Gst.init(None)
        self.player = Gst.ElementFactory.make("playbin", "player")
        if self.player is None:
            raise RuntimeError("Could not create GStreamer playbin. Install gstreamer1.0 packages.")
        self.current_path: str | None = None

    def load(self, path: str) -> None:
        self.stop()
        self.current_path = str(Path(path).resolve())
        self.player.set_property("uri", Path(self.current_path).as_uri())

    def play(self) -> None:
        self.player.set_state(Gst.State.PLAYING)

    def pause(self) -> None:
        self.player.set_state(Gst.State.PAUSED)

    def stop(self) -> None:
        self.player.set_state(Gst.State.NULL)

    def seek_ns(self, position_ns: int) -> None:
        self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, max(0, int(position_ns)))

    def query_position(self) -> int:
        ok, pos = self.player.query_position(Gst.Format.TIME)
        return int(pos) if ok else 0

    def query_duration(self) -> int:
        ok, dur = self.player.query_duration(Gst.Format.TIME)
        return int(dur) if ok else 0

    def is_playing(self) -> bool:
        _ret, state, _pending = self.player.get_state(0)
        return state == Gst.State.PLAYING


class AudiobookApp(tk.Tk):
    def __init__(self, db_path: Path, scan_roots: list[str] | None = None) -> None:
        super().__init__()
        self.title("M4B Library Player")
        self.geometry("920x560")
        self.minsize(760, 420)
        self.db = LibraryDB(db_path)
        self.player = GstPlayer()
        self.current_book: Book | None = None
        self._dragging_seek = False

        self._build_ui()
        if scan_roots:
            self.scan_paths(scan_roots)
        self.refresh_library()
        self.after(500, self.tick)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=10)
        root.pack(fill=tk.BOTH, expand=True)

        top = ttk.Frame(root)
        top.pack(fill=tk.X)
        ttk.Button(top, text="Scan Folder", command=self.choose_and_scan).pack(side=tk.LEFT)
        ttk.Button(top, text="Remove Missing", command=self.remove_missing).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(top, text="Search:").pack(side=tk.LEFT, padx=(18, 4))
        self.search_var = tk.StringVar()
        search = ttk.Entry(top, textvariable=self.search_var)
        search.pack(side=tk.LEFT, fill=tk.X, expand=True)
        search.bind("<KeyRelease>", lambda _e: self.refresh_library())

        body = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True, pady=10)

        left = ttk.Frame(body)
        body.add(left, weight=2)
        cols = ("title", "progress", "duration", "path")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("title", text="Book")
        self.tree.heading("progress", text="Progress")
        self.tree.heading("duration", text="Duration")
        self.tree.heading("path", text="File")
        self.tree.column("title", width=260)
        self.tree.column("progress", width=90, anchor=tk.CENTER)
        self.tree.column("duration", width=90, anchor=tk.CENTER)
        self.tree.column("path", width=360)
        yscroll = ttk.Scrollbar(left, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<Double-1>", lambda _e: self.play_selected())
        self.tree.bind("<Return>", lambda _e: self.play_selected())

        right = ttk.Frame(body, padding=(10, 0, 0, 0))
        body.add(right, weight=1)
        self.now_var = tk.StringVar(value="No book loaded")
        ttk.Label(right, textvariable=self.now_var, font=("TkDefaultFont", 13, "bold"), wraplength=300).pack(anchor=tk.W, pady=(0, 8))
        self.path_var = tk.StringVar(value="")
        ttk.Label(right, textvariable=self.path_var, wraplength=320).pack(anchor=tk.W, pady=(0, 14))

        controls = ttk.Frame(right)
        controls.pack(anchor=tk.W, pady=4)
        ttk.Button(controls, text="▶ Play", command=self.play_selected_or_current).grid(row=0, column=0, padx=2, pady=2)
        ttk.Button(controls, text="⏸ Pause", command=self.pause).grid(row=0, column=1, padx=2, pady=2)
        ttk.Button(controls, text="⏹ Stop", command=self.stop).grid(row=0, column=2, padx=2, pady=2)
        ttk.Button(controls, text="-30s", command=lambda: self.jump_seconds(-30)).grid(row=1, column=0, padx=2, pady=2)
        ttk.Button(controls, text="+30s", command=lambda: self.jump_seconds(30)).grid(row=1, column=1, padx=2, pady=2)
        ttk.Button(controls, text="Bookmark", command=self.save_current_progress).grid(row=1, column=2, padx=2, pady=2)

        self.time_var = tk.StringVar(value="0:00 / 0:00")
        ttk.Label(right, textvariable=self.time_var).pack(anchor=tk.W, pady=(18, 2))
        self.seek = ttk.Scale(right, from_=0, to=100, orient=tk.HORIZONTAL, command=self.on_seek_drag)
        self.seek.pack(fill=tk.X, pady=4)
        self.seek.bind("<ButtonPress-1>", lambda _e: setattr(self, "_dragging_seek", True))
        self.seek.bind("<ButtonRelease-1>", self.on_seek_release)

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(root, textvariable=self.status_var).pack(anchor=tk.W)

    def refresh_library(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for book in self.db.list_books(self.search_var.get()):
            progress = ""
            if book.progress_ns:
                progress = format_time(book.progress_ns)
            self.tree.insert("", tk.END, iid=str(book.id), values=(book.title, progress, format_time(book.duration_ns), book.path))

    def choose_and_scan(self) -> None:
        folder = filedialog.askdirectory(title="Choose audiobook folder to scan")
        if folder:
            self.scan_paths([folder])

    def scan_paths(self, paths: list[str]) -> None:
        count = scan_into_library(self.db, paths)
        self.status_var.set(f"Scanned {count} audiobook file(s).")
        self.refresh_library()

    def remove_missing(self) -> None:
        removed = self.db.remove_missing()
        self.status_var.set(f"Removed {removed} missing file(s).")
        self.refresh_library()

    def selected_book(self) -> Book | None:
        selected = self.tree.selection()
        if not selected:
            return None
        return self.db.get_book(int(selected[0]))

    def play_selected_or_current(self) -> None:
        book = self.selected_book() or self.current_book
        if book is None:
            messagebox.showinfo("M4B Library Player", "Select a book first, or scan a folder.")
            return
        self.play_book(book)

    def play_selected(self) -> None:
        book = self.selected_book()
        if book:
            self.play_book(book)

    def play_book(self, book: Book) -> None:
        if not Path(book.path).exists():
            messagebox.showerror("Missing file", f"File not found:\n{book.path}")
            return
        if self.current_book is None or self.current_book.path != book.path:
            self.save_current_progress()
            self.current_book = book
            self.player.load(book.path)
            self.now_var.set(book.title)
            self.path_var.set(book.path)
            if book.progress_ns:
                self.player.seek_ns(book.progress_ns)
        self.player.play()
        self.status_var.set(f"Playing: {book.title}")

    def pause(self) -> None:
        self.save_current_progress()
        self.player.pause()
        self.status_var.set("Paused")

    def stop(self) -> None:
        self.save_current_progress()
        self.player.stop()
        self.status_var.set("Stopped")

    def jump_seconds(self, seconds: int) -> None:
        pos = self.player.query_position()
        self.player.seek_ns(pos + seconds * 1_000_000_000)
        self.save_current_progress()

    def on_seek_drag(self, _value: str) -> None:
        pass

    def on_seek_release(self, _event: tk.Event) -> None:
        self._dragging_seek = False
        duration = self.player.query_duration()
        if duration > 0:
            pct = float(self.seek.get()) / 100.0
            self.player.seek_ns(int(duration * pct))
            self.save_current_progress()

    def save_current_progress(self) -> None:
        if self.current_book is None:
            return
        pos = self.player.query_position()
        dur = self.player.query_duration()
        self.db.save_progress(self.current_book.path, pos, dur)
        self.current_book = Book(self.current_book.id, self.current_book.path, self.current_book.title, self.current_book.author, dur or self.current_book.duration_ns, pos)

    def tick(self) -> None:
        try:
            pos = self.player.query_position()
            dur = self.player.query_duration()
            self.time_var.set(f"{format_time(pos)} / {format_time(dur)}")
            if dur > 0 and not self._dragging_seek:
                self.seek.set((pos / dur) * 100)
            if self.current_book and self.player.is_playing():
                self.db.save_progress(self.current_book.path, pos, dur)
        finally:
            self.after(1000, self.tick)

    def on_close(self) -> None:
        self.save_current_progress()
        self.player.stop()
        self.db.close()
        self.destroy()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Local Linux M4B audiobook library player")
    parser.add_argument("paths", nargs="*", help="Optional audiobook files/folders to scan on startup")
    parser.add_argument("--db", default=str(default_db_path()), help="SQLite library path")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if Gst is None:
        print(f"ERROR: {GI_IMPORT_ERROR}", file=sys.stderr)
        print("Install dependencies, e.g. sudo apt install python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad", file=sys.stderr)
        return 2
    app = AudiobookApp(Path(args.db).expanduser(), args.paths)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
