"""Near-duplicate detection with perceptual hashes (pHash + dHash), fully local."""
from __future__ import annotations

import threading

import numpy as np
from PIL import Image

from .imaging import open_gray
from .models import MediaFile

# Average Hamming distance (of 64 bits) below which two photos count as "similar".
THRESHOLDS = {"strict": 5, "normal": 9, "loose": 13}
_POP8 = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def _dct_matrix(n: int = 32) -> np.ndarray:
    k, i = np.arange(n)[:, None], np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * np.sqrt(2.0 / n)
    m[0, :] = np.sqrt(1.0 / n)
    return m.astype(np.float32)


_DCT = _dct_matrix()


def _to_int(bits: np.ndarray) -> int:
    return int(np.packbits(bits.astype(np.uint8)).view(">u8")[0])


def compute_hashes(path) -> tuple[int, int] | None:
    try:
        im, _ = open_gray(path, 256)
        a = np.asarray(im.resize((32, 32), Image.Resampling.LANCZOS), dtype=np.float32)
        low = (_DCT @ a @ _DCT.T)[:8, :8].ravel()
        phash = _to_int(low > np.median(low[1:]))
        b = np.asarray(im.resize((9, 8), Image.Resampling.LANCZOS), dtype=np.float32)
        dhash = _to_int((b[:, 1:] > b[:, :-1]).ravel())
        return phash, dhash
    except Exception:
        return None


def _popcount(x: np.ndarray) -> np.ndarray:
    return _POP8[np.ascontiguousarray(x).view(np.uint8).reshape(-1, 8)].sum(axis=1, dtype=np.int16)


def find_groups(items: list[tuple[MediaFile, int, int]], level: str, window_hours: int,
                stop: threading.Event, progress) -> list[list[MediaFile]]:
    """Cluster photos whose hashes are close (single linkage), optionally only within a time window."""
    n = len(items)
    if n < 2:
        return []
    thr = THRESHOLDS.get(level, 9)
    ts = np.array([(m.date.timestamp() if m.date else m.mtime) for m, _, _ in items], dtype=np.float64)
    order = np.argsort(ts, kind="stable")
    T = ts[order]
    P = np.array([items[i][1] for i in order], dtype=np.uint64)
    D = np.array([items[i][2] for i in order], dtype=np.uint64)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    window = window_hours * 3600.0
    for a in range(n - 1):
        if stop.is_set():
            break
        hi = int(np.searchsorted(T, T[a] + window, side="right")) if window_hours else n
        if hi <= a + 1:
            continue
        dp = _popcount(P[a + 1:hi] ^ P[a])
        dd = _popcount(D[a + 1:hi] ^ D[a])
        hit = np.nonzero(((dp + dd) / 2.0 <= thr) & (np.maximum(dp, dd) <= thr + 5))[0]
        for h in hit:
            ra, rb = find(a), find(a + 1 + int(h))
            if ra != rb:
                parent[rb] = ra
        if a % 256 == 0:
            progress("group", a, n, "")
    clusters: dict[int, list[int]] = {}
    for pos in range(n):
        clusters.setdefault(find(pos), []).append(pos)
    return [[items[order[p]][0] for p in sorted(c)] for c in clusters.values() if len(c) > 1]
