# M4B Library Player

A lightweight local Linux audiobook player for `.m4b` files. It scans folders into a SQLite library, plays with native GStreamer, and remembers playback position for each book.

## Why this stack

- **Python + Tkinter UI**: already available on many Linux installs and simple to move between Kali/Ubuntu.
- **GStreamer playback**: native Linux multimedia stack; handles `.m4b` when the libav plugin is installed.
- **SQLite library**: no server required; stores file path, title, duration, and progress.

## Install dependencies

### Kali / Debian / Ubuntu

```bash
sudo apt update
sudo apt install -y \
  python3 python3-tk python3-gi gir1.2-gstreamer-1.0 \
  gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad
```

Optional but useful for troubleshooting media support:

```bash
sudo apt install -y gstreamer1.0-tools
```

## Run

```bash
cd ~/m4b-library-player
./run.sh
```

Install a desktop/app-menu launcher:

```bash
cd ~/m4b-library-player
./install-desktop-launcher.sh
```

Scan a folder at startup:

```bash
./run.sh ~/Audiobooks
```

Use a custom library database:

```bash
./run.sh --db ~/Audiobooks/library.sqlite3 ~/Audiobooks
```

Default database location:

```text
~/.local/share/m4b-library-player/library.sqlite3
```

## Features now

- Recursively scans folders for `.m4b`, `.m4a`, `.mp3`, and `.aac` files.
- Builds a local library list.
- Search by title/path.
- Double-click or press Enter to play.
- Play, pause, stop.
- Jump back/forward 30 seconds.
- Seek bar.
- Saves progress while playing and when paused/stopped/closed.
- Remove missing files from the library.

## Transfer to another Linux distro

Copy the whole folder:

```bash
cp -a ~/m4b-library-player /path/to/usb/
```

On the new machine, install the dependencies above, then run:

```bash
cd /path/to/m4b-library-player
./run.sh
```

If you also want to transfer the saved library/progress database, copy:

```bash
~/.local/share/m4b-library-player/library.sqlite3
```

Note: if audiobook file paths change on the new machine, rescan the folder. Progress is currently tied to full file paths.

## Test

```bash
cd ~/m4b-library-player
python3 -m pytest -q
```

If `pytest` is not installed:

```bash
python3 -m unittest discover -p 'test_*.py'
```

## Troubleshooting

If the app starts but a file will not play, verify GStreamer can decode it:

```bash
gst-discoverer-1.0 "YourBook.m4b"
```

If `gst-discoverer-1.0` is missing:

```bash
sudo apt install -y gstreamer1.0-tools
```

If decoding fails, install the full plugin set:

```bash
sudo apt install -y gstreamer1.0-libav gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly
```
