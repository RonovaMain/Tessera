"""Turns analysed files into a concrete, reviewable plan (nothing touches the disk here)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .models import Group, MediaFile, PlanItem
from .options import Options
from .quality import file_digest

_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_PREFIXED = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_")


def safe_name(s: str, default: str) -> str:
    s = _BAD.sub("_", (s or "").strip()).strip(". ")
    return s or default


def _roles(groups: list[Group], mode: str) -> dict[Path, tuple[str, int]]:
    roles: dict[Path, tuple[str, int]] = {}
    for g in groups:
        best = g.members[g.best]
        roles[best.file.path] = ("best", g.id)
        seen = {best.digest} if best.digest else set()
        for i, m in enumerate(g.members):
            if i == g.best:
                continue
            dup = bool(m.digest) and m.digest in seen
            if m.digest:
                seen.add(m.digest)
            roles[m.file.path] = ("duplicate" if dup else "similar", g.id)
    return roles


def _folder(o: Options, dest: Path, f: MediaFile, folder_role: str, months: list[str]) -> Path:
    base = dest / safe_name(o.photos_dir if f.kind == "photo" else o.videos_dir,
                            "Photos" if f.kind == "photo" else "Videos")
    if f.date:
        y, m = f"{f.date.year:04d}", f.date.month
        label = {"name": f"{m:02d} - {months[m - 1]}", "iso": f"{y}-{m:02d}"}.get(o.month_format, f"{m:02d}")
        base = base / y / safe_name(label, f"{m:02d}")
    else:
        base = base / safe_name(o.unknown_dir, "Unknown date")
    if folder_role == "similar":
        base /= "_Similar"
    elif folder_role == "duplicate":
        base /= "_Duplicates"
    return base


def _file_name(o: Options, f: MediaFile) -> str:
    name = f.path.name
    if o.date_prefix and f.date and not _PREFIXED.match(name):
        name = f.date.strftime("%Y-%m-%d_%H-%M-%S_") + name
    return name


def _unique(dst: Path, taken: set[str]) -> Path:
    n = 1
    while True:
        cand = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
        if os.path.normcase(str(cand)) not in taken and not cand.exists():
            return cand
        n += 1


def _same_content(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and file_digest(a) == file_digest(b)
    except OSError:
        return False


def build_plan(files: list[MediaFile], groups: list[Group], o: Options, months: list[str]) -> list[PlanItem]:
    dest = Path(o.dest)
    roles = _roles(groups, o.similar_mode)
    taken: set[str] = set()
    plan: list[PlanItem] = []
    for f in files:
        role, gid = roles.get(f.path, ("", 0))
        folder_role = role if o.similar_mode == "separate" and role in ("similar", "duplicate") else ""
        dst = _folder(o, dest, f, folder_role, months) / _file_name(o, f)
        item = PlanItem(f.path, dst, f.kind, f.size, f.date, f.date_source, role, gid, o.operation)
        key = os.path.normcase(str(dst))
        if key in taken or dst.exists():
            if key not in taken and _same_content(f.path, dst):
                item.action = "skip"           # already sorted here on a previous run
            else:
                item.dst, item.renamed = _unique(dst, taken), True
        taken.add(os.path.normcase(str(item.dst)))
        plan.append(item)
    plan.sort(key=lambda p: (p.kind, str(p.dst).lower()))
    return plan


def summarize(plan: list[PlanItem], groups: list[Group]) -> dict:
    work = [p for p in plan if p.action != "skip"]
    return {
        "photos": sum(p.kind == "photo" for p in plan),
        "videos": sum(p.kind == "video" for p in plan),
        "groups": len(groups),
        "nodate": sum(p.date_source in ("mtime", "none") for p in plan),
        "size": sum(p.size for p in work),
        "need": sum(p.size for p in work if p.action == "copy"),
        "skipped": sum(p.action == "skip" for p in plan),
        "renamed": sum(p.renamed for p in plan),
    }
