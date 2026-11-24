"""Verify-and-clean: remove from the ORIGINAL folder only files that have a byte-identical copy in the archive.

The archive is only ever read. Before every removal the copy is compared again, byte by byte.
"""
from __future__ import annotations

import csv
import os
import re
import struct
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .executor import META, _hide, same_bytes
from .options import Options
from .pipeline import Cancelled, _pmap
from .quality import file_digest
from .scanner import MP4_EXT, scan

_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_")
_SUFFIX = re.compile(r" \(\d+\)$")
_DECODABLE = {".jpg", ".jpeg", ".jpe", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif"}


@dataclass
class VerifyItem:
    src: Path
    size: int
    match: Path | None = None       # byte-identical copy in the archive
    suspect: Path | None = None     # same name in the archive but different content
    problem: str = ""               # deep check: the copy looks damaged
    digest: str = ""
    checked: bool = False           # selected for removal

    @property
    def status(self) -> str:
        if self.match:
            return "damaged" if self.problem else "ok"
        return "differs" if self.suspect else "none"


@dataclass
class RemoveResult:
    done: int = 0
    bytes: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False
    report: Path | None = None
    seconds: float = 0.0


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _name_key(name: str) -> str:
    stem, ext = os.path.splitext(name.lower())
    return _SUFFIX.sub("", _PREFIX.sub("", stem)) + ext


def _mp4_problem(path: Path) -> str:
    size, pos, kinds = path.stat().st_size, 0, set()
    with open(path, "rb") as f:
        while pos < size:
            f.seek(pos)
            hdr = f.read(8)
            if len(hdr) < 8:
                return "truncated"
            sz, typ = struct.unpack(">I4s", hdr)
            head = 8
            if sz == 1:
                sz, head = struct.unpack(">Q", f.read(8))[0], 16
            elif sz == 0:
                sz = size - pos
            if sz < head or pos + sz > size:
                return "truncated"
            kinds.add(typ)
            pos += sz
    return "" if b"moov" in kinds else "no moov atom"


def integrity_problem(path: Path) -> str:
    """'' if the file looks intact (or its format can't be checked here), otherwise a short reason."""
    ext = path.suffix.lower()
    try:
        if ext in _DECODABLE or ext in (".heic", ".heif"):
            from PIL import Image
            from .imaging import ensure_heif
            ensure_heif()
            if ext in (".heic", ".heif"):
                import pillow_heif  # noqa: F401  (skip when the decoder isn't available)
            with Image.open(path) as im:
                try:
                    im.draft("RGB", (1024, 1024))
                except Exception:
                    pass
                im.load()
        elif ext in MP4_EXT:
            return _mp4_problem(path)
    except ImportError:
        return ""
    except Exception as e:
        return f"cannot be decoded ({type(e).__name__})"
    return ""


def check(o: Options, stop: threading.Event, progress, deep: bool = False) -> list[VerifyItem]:
    """o.source = original folder, o.dest = archive. Nothing is modified."""
    arc_opts = Options(source=o.dest, dest="", include_photos=True, include_videos=True, skip_hidden=False)
    arc_files = scan(arc_opts, stop, lambda s, d, t, x: progress("vindex", d, t, x))
    by_size: dict[int, list[Path]] = {}
    by_name: dict[str, list[Path]] = {}
    for f in arc_files:
        by_size.setdefault(f.size, []).append(f.path)
        by_name.setdefault(_name_key(f.path.name), []).append(f.path)
    src_opts = Options(source=o.source, dest=o.dest, include_photos=o.include_photos,
                       include_videos=o.include_videos, skip_hidden=True)
    src_files = scan(src_opts, stop, progress)
    if stop.is_set():
        raise Cancelled()

    cand = [f for f in src_files if f.size in by_size]            # only same-size files can be identical
    need = sorted({p for f in cand for p in by_size[f.size]}, key=str)
    jobs = [("s", f.path) for f in cand] + [("a", p) for p in need]
    digests = _pmap(lambda j: file_digest(j[1]), jobs, "vhash", stop, progress, lambda j: j[1].name)
    dmap = dict(zip(jobs, digests))

    items = []
    for f in src_files:
        it = VerifyItem(f.path, f.size)
        ds = dmap.get(("s", f.path))
        if ds:
            for p in by_size.get(f.size, ()):
                if dmap.get(("a", p)) == ds and not _same_file(f.path, p):
                    it.match, it.digest = p, ds
                    break
        if not it.match:
            same_name = [p for p in by_name.get(_name_key(f.path.name), ()) if not _same_file(f.path, p)]
            it.suspect = same_name[0] if same_name else None
        it.checked = it.match is not None
        items.append(it)

    if deep:
        matched = [it for it in items if it.match]
        probs = _pmap(lambda it: integrity_problem(it.match), matched, "vdeep", stop, progress,
                      lambda it: it.match.name)
        for it, pr in zip(matched, probs):
            if pr:
                it.problem, it.checked = pr, False
    return items


def _write_csv(path: Path, header: list[str], rows) -> Path | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _hide(path.parent.parent)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(header)
            w.writerows(rows)
        return path
    except OSError:
        return None


def save_report(items: list[VerifyItem], archive: str) -> Path | None:
    """Integrity report of a check (works without removing anything)."""
    p = Path(archive) / META / "reports" / f"verify-{time.strftime('%Y%m%d-%H%M%S')}.csv"
    return _write_csv(p, ["original", "size", "status", "archive_copy", "other_file_with_same_name",
                          "blake2b_16", "problem"],
                      [(i.src, i.size, i.status, i.match or "", i.suspect or "", i.digest, i.problem) for i in items])


def _prune_empty(source: str, archive: str) -> None:
    arc = os.path.normcase(os.path.abspath(archive))
    src = os.path.normcase(os.path.abspath(source))
    for root, _dirs, _files in os.walk(source, topdown=False):
        n = os.path.normcase(os.path.abspath(root))
        if n == src or n == arc or n.startswith(arc + os.sep):
            continue
        try:
            os.rmdir(root)            # succeeds only if the folder is really empty
        except OSError:
            pass


def remove(items: list[VerifyItem], source: str, archive: str, mode: str, remove_empty: bool,
           stop: threading.Event, progress) -> RemoveResult:
    """mode: 'trash' (Recycle Bin / Trash, restorable) or 'delete' (permanent)."""
    res = RemoveResult()
    t0 = time.monotonic()
    trash = None
    if mode == "trash":
        from send2trash import send2trash as trash
    rows = []
    for i, it in enumerate(items, 1):
        if stop.is_set():
            res.cancelled = True
            break
        status = "removed"
        try:
            m = it.match
            if m is None or not m.is_file():
                raise OSError("archive copy is missing")
            if not it.src.is_file():
                status = "already gone"
            elif _same_file(it.src, m):
                raise OSError("original and copy are the same file")
            elif it.src.stat().st_size != m.stat().st_size or not same_bytes(it.src, m):
                raise OSError("archive copy does not match anymore")
            else:
                (trash or os.remove)(str(it.src))
                res.done += 1
                res.bytes += it.size
        except Exception as e:                 # anything unexpected -> keep the original
            status = f"kept: {e}"
            res.errors.append((str(it.src), str(e)))
        rows.append((it.src, it.match, it.size, mode, status))
        progress("vremove", i, len(items), it.src.name)
    if remove_empty and not res.cancelled:
        _prune_empty(source, archive)
    res.report = _write_csv(Path(archive) / META / "reports" / f"cleanup-{time.strftime('%Y%m%d-%H%M%S')}.csv",
                            ["original", "archive_copy", "size", "mode", "status"], rows)
    res.seconds = time.monotonic() - t0
    return res
