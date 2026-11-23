"""Smoke test of the core pipeline on synthetic photos: python tests/test_core.py"""
import os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import numpy as np
from PIL import Image, ImageFilter
from tessera.core import executor, pipeline
from tessera.core.options import Options


def scene(seed):
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)
    return Image.fromarray(base).resize((1200, 900), Image.Resampling.BICUBIC)


def save(im, path, when):
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=92)
    os.utime(path, (when, when))


def main():
    tmp = Path(tempfile.mkdtemp())
    src, dst = tmp / "mess", tmp / "sorted"
    t = time.mktime((2023, 5, 14, 10, 0, 0, 0, 0, -1))
    a = scene(1)
    save(a, src / "a" / "IMG_20230514_100000.jpg", t)
    save(a.filter(ImageFilter.GaussianBlur(4)), src / "a" / "IMG_20230514_100001.jpg", t + 1)   # blurry retake
    save(a, src / "b" / "copy_of_best.jpg", t + 2)                                              # identical bytes? re-encoded
    save(scene(2), src / "other" / "2021-12-31 party.jpg", t)
    save(scene(3), src / "other" / "no_date_name.jpg", time.mktime((2019, 7, 1, 12, 0, 0, 0, 0, -1)))
    (src / "videos").mkdir(parents=True)
    (src / "videos" / "VID_20220102_101010.mp4").write_bytes(b"\0" * 2048)
    (src / "notes.txt").write_text("ignore me")

    o = Options(source=str(src), dest=str(dst))
    stop, log = threading.Event(), []
    an = pipeline.analyze(o, stop, lambda *x: log.append(x))
    print("files", len(an.files), "groups", [[m.file.path.name for m in g.members] for g in an.groups])
    assert len(an.files) == 6 and len(an.groups) == 1 and len(an.groups[0].members) == 3
    best = an.groups[0].members[an.groups[0].best].file.path.name
    assert best != "IMG_20230514_100001.jpg", "blurry shot must not win"
    for p in an.plan:
        print(" ", p.role or "-", p.src.name, "->", p.dst.relative_to(dst))
    res = executor.execute(an.plan, o, stop, lambda *x: None)
    print("done", res.done, "errors", res.errors)
    assert res.done == 6 and not res.errors and len(list(src.rglob("*.jpg"))) == 5   # originals intact
    assert (dst / "Videos" / "2022" / "01" / "VID_20220102_101010.mp4").exists()
    an2 = pipeline.analyze(Options(source=str(src), dest=str(dst)), stop, lambda *x: None)
    assert all(p.action == "skip" for p in an2.plan), "second run must be a no-op"
    n = executor.undo(executor.find_last_journal(str(dst)), str(dst), stop, lambda *x: None)
    print("undone", n)
    assert n == 6 and not any(dst.rglob("*.jpg"))
    print("OK")


main()
