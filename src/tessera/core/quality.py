"""Picks the best shot of a group: sharpness, exposure, resolution, faces with open eyes."""
from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass

import numpy as np

from .imaging import open_gray

_local = threading.local()


@dataclass
class Quality:
    sharp: float = 0.0
    clip: float = 0.0
    mean: float = 128.0
    pixels: int = 1
    faces: int = 0
    eyes: float = 0.0
    digest: str = ""


def _cascades():
    if not hasattr(_local, "c"):
        try:
            import cv2
            base = cv2.data.haarcascades
            face = cv2.CascadeClassifier(base + "haarcascade_frontalface_default.xml")
            eye = cv2.CascadeClassifier(base + "haarcascade_eye.xml")
            _local.c = (cv2, face, eye) if not face.empty() and not eye.empty() else None
        except Exception:
            _local.c = None
    return _local.c


def file_digest(path) -> str:
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _faces_and_eyes(gray_u8: np.ndarray) -> tuple[int, float]:
    c = _cascades()
    if c is None:
        return 0, 0.0
    cv2, face_c, eye_c = c
    faces = face_c.detectMultiScale(gray_u8, scaleFactor=1.1, minNeighbors=6, minSize=(28, 28))
    credit = 0.0
    for (x, y, w, h) in faces:
        roi = gray_u8[y:y + int(h * 0.6), x:x + w]
        eyes = eye_c.detectMultiScale(roi, scaleFactor=1.1, minNeighbors=4, minSize=(max(8, w // 10),) * 2)
        credit += 1.0 if len(eyes) >= 2 else 0.5 if len(eyes) == 1 else 0.0
    return len(faces), credit


def measure(path, use_faces: bool = True) -> Quality:
    q = Quality()
    try:
        q.digest = file_digest(path)
    except OSError:
        pass
    try:
        im, q.pixels = open_gray(path, 800)
        a = np.asarray(im, dtype=np.float32)
        if a.shape[0] > 2 and a.shape[1] > 2:
            c = a[1:-1, 1:-1]
            lap = 4 * c - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
            q.sharp = float(lap.std())
        q.mean = float(a.mean())
        q.clip = float(((a < 6) | (a > 249)).mean())
        if use_faces:
            q.faces, q.eyes = _faces_and_eyes(a.astype(np.uint8))
    except Exception:
        pass
    return q


def score(qs: list[Quality]) -> list[float]:
    """Relative score 0..1 for every member of one group."""
    max_sharp = max((q.sharp for q in qs), default=0.0) or 1.0
    max_px = max((q.pixels for q in qs), default=1) or 1
    any_faces = any(q.faces for q in qs)
    out = []
    for q in qs:
        s = q.sharp / max_sharp
        e = max(0.0, 1.0 - min(1.0, q.clip * 4) - 0.4 * abs(q.mean - 128) / 128)
        r = q.pixels / max_px
        if any_faces:
            f = (q.eyes / q.faces) if q.faces else 0.0
            out.append(0.40 * s + 0.15 * e + 0.10 * r + 0.35 * f)
        else:
            out.append(0.60 * s + 0.25 * e + 0.15 * r)
    return out
