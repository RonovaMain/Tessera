"""Analysis pipeline: scan -> dates -> perceptual hashes -> groups -> best pick -> plan."""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from . import quality, similarity
from .dates import extract_date
from .models import Group, MediaFile, Member, PlanItem
from .options import Options
from .planner import build_plan, summarize
from .scanner import scan

EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December"]


class Cancelled(Exception):
    pass


@dataclass
class Analysis:
    files: list[MediaFile] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    plan: list[PlanItem] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    unreadable: int = 0


def _pmap(fn, items, stage, stop, progress, label=lambda x: ""):
    results = [None] * len(items)
    if not items:
        return results
    workers = max(2, min(8, os.cpu_count() or 2))
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn, it): i for i, it in enumerate(items)}
        done = 0
        for fut in as_completed(futs):
            if stop.is_set():
                for f in futs:
                    f.cancel()
                raise Cancelled()
            i = futs[fut]
            try:
                results[i] = fut.result()
            except Exception:
                results[i] = None
            done += 1
            progress(stage, done, len(items), label(items[i]))
    return results


def replan(a: Analysis, o: Options, months: list[str] | None = None) -> None:
    a.plan = build_plan(a.files, a.groups, o, months or EN_MONTHS)
    a.stats = summarize(a.plan, a.groups)


def analyze(o: Options, stop: threading.Event, progress, months: list[str] | None = None) -> Analysis:
    a = Analysis()
    a.files = scan(o, stop, progress)
    if stop.is_set():
        raise Cancelled()

    def _date(f: MediaFile):
        f.date, f.date_source = extract_date(f, o.date_fallback_mtime)
    _pmap(_date, a.files, "dates", stop, progress, lambda f: f.path.name)

    photos = [f for f in a.files if f.kind == "photo"] if o.similar_mode != "off" else []
    hashed = _pmap(lambda f: similarity.compute_hashes(f.path), photos, "hash", stop, progress,
                   lambda f: f.path.name)
    items = [(f, h[0], h[1]) for f, h in zip(photos, hashed) if h]
    a.unreadable = len(photos) - len(items)
    raw = similarity.find_groups(items, o.similar_level, o.similar_window_h, stop, progress)
    if stop.is_set():
        raise Cancelled()

    flat = [f for g in raw for f in g]
    qs = _pmap(lambda f: quality.measure(f.path, o.use_faces), flat, "rank", stop, progress, lambda f: f.path.name)
    qmap = {id(f): (q or quality.Quality()) for f, q in zip(flat, qs)}
    for gid, g in enumerate(raw, 1):
        gq = [qmap[id(f)] for f in g]
        sc = quality.score(gq)
        max_s = max((q.sharp for q in gq), default=0.0) or 1.0
        order = sorted(range(len(g)), key=lambda i: (-sc[i], -gq[i].pixels, -g[i].size, str(g[i].path)))
        a.groups.append(Group(gid, [
            Member(g[i], sc[i], round(100 * gq[i].sharp / max_s), gq[i].faces, gq[i].eyes,
                   gq[i].pixels / 1e6, gq[i].digest) for i in order]))
    a.groups.sort(key=lambda g: g.members[0].file.date.timestamp() if g.members[0].file.date else 0)
    for n, g in enumerate(a.groups, 1):
        g.id = n

    progress("plan", 0, 0, "")
    replan(a, o, months)
    return a
