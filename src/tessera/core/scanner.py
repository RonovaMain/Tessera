from __future__ import annotations

import os
import threading
from pathlib import Path

from .models import MediaFile
from .options import Options

PHOTO_EXT = {".jpg", ".jpeg", ".jpe", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp", ".gif", ".avif",
             ".dng", ".cr2", ".cr3", ".nef", ".arw", ".orf", ".rw2", ".raf", ".srw", ".pef"}
VIDEO_EXT = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".3gp", ".3g2", ".mts", ".m2ts", ".mpg",
             ".mpeg", ".flv"}
MP4_EXT = {".mp4", ".m4v", ".mov", ".3gp", ".3g2"}          # ISO base media: creation date is readable
SYSTEM_DIRS = {"$recycle.bin", "system volume information", "@eadir", ".trash", ".trash-1000", "lost+found"}


def _norm(p: str) -> str:
    return os.path.normcase(os.path.abspath(p))


def scan(opts: Options, stop: threading.Event, progress) -> list[MediaFile]:
    excluded = {n.strip().lower() for n in opts.exclude_names.split(",") if n.strip()}
    dest = _norm(opts.dest) if opts.dest else ""
    min_size = max(0, opts.min_size_kb) * 1024
    out: list[MediaFile] = []
    stack = [opts.source]
    while stack:
        if stop.is_set():
            break
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    name = e.name
                    low = name.lower()
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if low in SYSTEM_DIRS or low in excluded or name == ".tessera":
                                continue
                            if opts.skip_hidden and name.startswith("."):
                                continue
                            if dest and _norm(e.path) == dest:
                                continue
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            if opts.skip_hidden and name.startswith("."):
                                continue
                            ext = os.path.splitext(low)[1]
                            kind = "photo" if ext in PHOTO_EXT else "video" if ext in VIDEO_EXT else ""
                            if not kind or (kind == "photo" and not opts.include_photos) \
                                    or (kind == "video" and not opts.include_videos):
                                continue
                            st = e.stat()
                            if st.st_size < max(min_size, 1):
                                continue
                            out.append(MediaFile(Path(e.path), kind, st.st_size, st.st_mtime))
                    except OSError:
                        continue
        except OSError:
            continue
        progress("scan", len(out), 0, cur)
    out.sort(key=lambda f: str(f.path).lower())
    return out
