from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(slots=True)
class MediaFile:
    path: Path
    kind: str                    # "photo" | "video"
    size: int
    mtime: float
    date: datetime | None = None
    date_source: str = "none"    # exif | container | name | mtime | none


@dataclass(slots=True)
class Member:
    file: MediaFile
    score: float = 0.0
    sharp: int = 0               # 0..100, relative to the group
    faces: int = 0
    eyes: float = 0.0            # faces with open eyes (partial credit allowed)
    mp: float = 0.0              # megapixels
    digest: str = ""             # content hash, to spot byte-identical copies


@dataclass
class Group:
    id: int
    members: list[Member]        # ranked: best guess first
    best: int = 0                # index into members (user may override)


@dataclass(slots=True)
class PlanItem:
    src: Path
    dst: Path
    kind: str
    size: int
    date: datetime | None
    date_source: str
    role: str = ""               # "" | best | similar | duplicate
    group: int = 0
    action: str = "copy"         # copy | move | skip
    renamed: bool = False
