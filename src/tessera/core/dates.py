from __future__ import annotations

import re
import struct
from datetime import datetime

from .imaging import ensure_heif
from .models import MediaFile
from .scanner import MP4_EXT

_NAME_RE = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")
_EXIF_RE = re.compile(r"(\d{4})\D(\d\d)\D(\d\d)(?:\D+(\d\d)\D(\d\d)\D(\d\d))?")
_EPOCH_1904 = 2082844800


def _plausible(d: datetime) -> bool:
    return 1990 <= d.year <= datetime.now().year + 1


def _parse_exif(v) -> datetime | None:
    if isinstance(v, bytes):
        v = v.decode("ascii", "ignore")
    m = _EXIF_RE.match(str(v).strip("\x00 "))
    if not m:
        return None
    try:
        y, mo, d, h, mi, s = (int(x or 0) for x in m.groups())
        return datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None


def _exif_date(path) -> datetime | None:
    try:
        from PIL import Image
        ensure_heif()
        with Image.open(path) as im:
            ex = im.getexif()
            sub = ex.get_ifd(0x8769)
            for src, tag in ((sub, 36867), (sub, 36868), (ex, 306)):   # Original, Digitized, DateTime
                v = src.get(tag)
                if v:
                    d = _parse_exif(v)
                    if d and _plausible(d):
                        return d
    except Exception:
        pass
    return None


def _read_mvhd(f, pos: int, end: int) -> datetime | None:
    while pos + 8 <= end:
        f.seek(pos)
        size, typ = struct.unpack(">I4s", f.read(8))
        if size < 8:
            return None
        if typ == b"mvhd":
            body = f.read(12)
            created = struct.unpack(">Q", body[4:12])[0] if body[0] == 1 else struct.unpack(">I", body[4:8])[0]
            ts = created - _EPOCH_1904
            return datetime.fromtimestamp(ts) if created and ts > 0 else None
        pos += size
    return None


def _mp4_date(path) -> datetime | None:
    """Creation time from the 'moov/mvhd' atom (mp4, mov, m4v, 3gp)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            end = f.tell()
            pos = 0
            while pos + 8 <= end:
                f.seek(pos)
                size, typ = struct.unpack(">I4s", f.read(8))
                head = 8
                if size == 1:
                    size, head = struct.unpack(">Q", f.read(8))[0], 16
                elif size == 0:
                    size = end - pos
                if size < head:
                    return None
                if typ == b"moov":
                    d = _read_mvhd(f, pos + head, min(pos + size, end))
                    return d if d and _plausible(d) else None
                pos += size
    except Exception:
        pass
    return None


def _name_date(stem: str) -> datetime | None:
    m = _NAME_RE.search(stem)
    if m:
        try:
            d = datetime(int(m[1]), int(m[2]), int(m[3]))
            return d if _plausible(d) else None
        except ValueError:
            return None
    return None


def extract_date(f: MediaFile, fallback_mtime: bool = True) -> tuple[datetime | None, str]:
    """Best available date: metadata -> file name -> modified time."""
    if f.kind == "photo":
        d, src = _exif_date(f.path), "exif"
    elif f.path.suffix.lower() in MP4_EXT:
        d, src = _mp4_date(f.path), "container"
    else:
        d, src = None, ""
    if d:
        return d, src
    d = _name_date(f.path.stem)
    if d:
        return d, "name"
    if fallback_mtime:
        try:
            d = datetime.fromtimestamp(f.mtime)
            if _plausible(d):
                return d, "mtime"
        except (OSError, OverflowError, ValueError):
            pass
    return None, "none"
