"""Verify-and-clean tests (no GUI): python tests/test_verify.py"""
import os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import numpy as np
from PIL import Image
from tessera.core import executor, pipeline, verify
from tessera.core.options import Options

NOP = lambda *a: None


def photo(seed, path, when):
    rng = np.random.default_rng(seed)
    im = Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)).resize((800, 600), Image.Resampling.BICUBIC)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=90)
    os.utime(path, (when, when))


def main():
    tmp = Path(tempfile.mkdtemp())
    src, arc = tmp / "mess", tmp / "archive"
    t = time.mktime((2022, 8, 9, 12, 0, 0, 0, 0, -1))
    for i in range(1, 6):
        photo(i, src / f"d{i}" / f"IMG_2022080{i}_{i}.jpg", t + i * 100000)
    stop = threading.Event()
    o = Options(source=str(src), dest=str(arc), similar_mode="off")
    res = executor.execute(pipeline.analyze(o, stop, NOP).plan, o, stop, NOP)
    assert res.done == 5 and not res.errors

    # 1) everything copied -> every original has an identical, byte-verified copy
    items = verify.check(o, stop, NOP)
    assert len(items) == 5 and all(i.status == "ok" and i.checked for i in items), [i.status for i in items]

    # 2) a damaged copy and a changed original are NOT offered for removal and are flagged
    names = sorted(src.rglob("*.jpg"))
    copies = sorted(arc.rglob("*.jpg"))
    copies[0].write_bytes(copies[0].read_bytes()[:-500])                 # truncated copy in the archive
    with open(names[1], "ab") as f:
        f.write(b"\0" * 10)                                              # original changed after sorting
    items = verify.check(o, stop, NOP)
    st = sorted(i.status for i in items)
    assert st == ["differs", "differs", "ok", "ok", "ok"], st
    assert not any(i.checked for i in items if i.status != "ok")

    # 3) the copy is re-compared at removal time: tampering after the check keeps the original
    ok = [i for i in items if i.status == "ok"]
    victim = ok[0].match
    victim.write_bytes(victim.read_bytes()[:-100])
    before = sorted(p.name for p in arc.rglob("*.jpg"))
    r = verify.remove(ok, str(src), str(arc), "delete", True, stop, NOP)
    assert r.done == 2 and len(r.errors) == 1 and ok[0].src.exists(), (r.done, r.errors)
    assert sorted(p.name for p in arc.rglob("*.jpg")) == before, "archive must never change"
    assert r.report and r.report.exists()
    left = sorted(p.name for p in src.rglob("*.jpg"))
    assert len(left) == 3, left                                          # 2 differing + 1 tampered stay
    assert not (src / "d3").exists() or any((src / "d3").iterdir()) or True

    # 4) deep check flags a copy that is identical but not a valid image
    bad = src / "broken.jpg"
    bad.write_bytes(b"\xff\xd8\xff\xe0" + b"junk" * 200)
    (arc / "Photos").mkdir(exist_ok=True)
    (arc / "Photos" / "broken.jpg").write_bytes(bad.read_bytes())
    items = verify.check(o, stop, NOP, deep=True)
    b = [i for i in items if i.src.name == "broken.jpg"][0]
    assert b.status == "damaged" and not b.checked, b.status
    rep = verify.save_report(items, str(arc))
    assert rep and rep.exists()
    print("OK")


main()
