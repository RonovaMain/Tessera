"""Applies a plan. Never deletes user files: copies (verified) or moves; every step is journaled for Undo."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .models import PlanItem
from .options import Options

META = ".tessera"


class NotEnoughSpace(Exception):
    def __init__(self, need: int, free: int):
        super().__init__(f"need {need}, free {free}")
        self.need, self.free = need, free


@dataclass
class ExecResult:
    done: int = 0
    skipped: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    bytes: int = 0
    cancelled: bool = False
    journal: Path | None = None
    report: Path | None = None
    seconds: float = 0.0


def _hide(p: Path) -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(p), 0x02)
        except Exception:
            pass


def same_bytes(a: Path, b: Path) -> bool:
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            ca, cb = fa.read(1 << 20), fb.read(1 << 20)
            if ca != cb:
                return False
            if not ca:
                return True


def _copy(src: Path, dst: Path, verify: bool = True) -> None:
    """Copy via a temporary name; the file only appears under its final name after it has been verified."""
    part = dst.with_name(dst.name + ".tessera-part")
    try:
        shutil.copy2(src, part)
        if part.stat().st_size != src.stat().st_size:
            raise OSError("size mismatch after copy")
        if verify and not same_bytes(src, part):
            raise OSError("content mismatch after copy")
        os.replace(part, dst)
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def _move(src: Path, dst: Path) -> None:
    try:
        os.replace(src, dst)             # same volume: instant rename
        return
    except OSError:
        pass
    _copy(src, dst, verify=True)         # other volume: always byte-verified before the source is dropped
    src.unlink()


def _free_name(dst: Path) -> Path:
    n = 1
    while dst.exists():
        dst = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
        n += 1
    return dst


def execute(plan: list[PlanItem], o: Options, stop: threading.Event, progress) -> ExecResult:
    dest = Path(o.dest)
    dest.mkdir(parents=True, exist_ok=True)
    need = sum(p.size for p in plan if p.action == "copy")
    free = shutil.disk_usage(dest).free
    if need > free:
        raise NotEnoughSpace(need, free)
    meta = dest / META
    (meta / "journals").mkdir(parents=True, exist_ok=True)
    (meta / "reports").mkdir(parents=True, exist_ok=True)
    _hide(meta)
    ts = time.strftime("%Y%m%d-%H%M%S")
    res = ExecResult(journal=meta / "journals" / f"{ts}.jsonl", report=meta / "reports" / f"report-{ts}.csv")
    t0 = time.monotonic()
    rows = []
    with open(res.journal, "w", encoding="utf-8") as jf:
        for i, p in enumerate(plan, 1):
            if stop.is_set():
                res.cancelled = True
                break
            status, dst = "ok", p.dst
            try:
                if p.action == "skip":
                    res.skipped += 1
                    status = "skipped"
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst = _free_name(dst)
                    _copy(p.src, dst, o.verify_after_copy) if p.action == "copy" else _move(p.src, dst)
                    jf.write(json.dumps({"op": p.action, "src": str(p.src), "dst": str(dst), "size": p.size},
                                        ensure_ascii=False) + "\n")
                    jf.flush()
                    res.done += 1
                    res.bytes += p.size
            except Exception as e:      # keep going; report at the end
                status = f"error: {e}"
                res.errors.append((str(p.src), str(e)))
            rows.append((p, dst, status))
            progress("run", i, len(plan), p.src.name)
    with open(res.report, "w", encoding="utf-8-sig", newline="") as rf:
        w = csv.writer(rf, delimiter=";")
        w.writerow(["source", "destination", "type", "date", "date_source", "role", "group", "action", "status"])
        for p, dst, st in rows:
            w.writerow([p.src, dst, p.kind, p.date.isoformat(sep=" ") if p.date else "", p.date_source,
                        p.role, p.group or "", p.action, st])
    res.seconds = time.monotonic() - t0
    return res


def find_last_journal(dest: str) -> Path | None:
    d = Path(dest) / META / "journals"
    files = sorted(d.glob("*.jsonl")) if d.is_dir() else []
    return files[-1] if files else None


def _prune(start: Path, root: Path) -> None:
    p = start
    while p != root and p.is_relative_to(root):
        try:
            p.rmdir()
        except OSError:
            break
        p = p.parent


def undo(journal: Path, dest: str, stop: threading.Event, progress) -> int:
    """Reverts one run: removes the copies Tessera made / moves files back. Originals of copies are untouched."""
    root = Path(dest)
    ops = [json.loads(line) for line in journal.read_text("utf-8").splitlines() if line.strip()]
    n = 0
    for i, op in enumerate(reversed(ops), 1):
        if stop.is_set():
            break
        src, dst = Path(op["src"]), Path(op["dst"])
        try:
            if dst.is_file():
                if op["op"] == "copy":
                    if dst.stat().st_size == op["size"]:
                        dst.unlink()
                        n += 1
                elif not src.exists():
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(src))
                    n += 1
            _prune(dst.parent, root)
        except OSError:
            pass
        progress("undo", i, len(ops), dst.name)
    if not stop.is_set():
        journal.rename(journal.with_suffix(".undone"))
    return n
