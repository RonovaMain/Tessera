from __future__ import annotations

import threading
import time
from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QIcon, QImage, QPixmap
from PyQt6.QtWidgets import QFrame, QLabel, QLineEdit, QVBoxLayout

from ..core.imaging import thumbnail_rgba
from ..core.pipeline import Cancelled


class DropLineEdit(QLineEdit):
    """Path field that accepts a folder dropped from the file manager."""

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            p = Path(urls[0].toLocalFile())
            self.setText(str(p if p.is_dir() else p.parent))


class StatCard(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.value = QLabel("0")
        self.value.setObjectName("stat")
        self.caption = QLabel()
        self.caption.setObjectName("muted")
        lay.addWidget(self.value)
        lay.addWidget(self.caption)


class Worker(QThread):
    """Runs fn(stop_event, progress_cb) off the UI thread."""
    progress = pyqtSignal(str, int, int, str)
    finished_ok = pyqtSignal(object)
    cancelled = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.stop = threading.Event()
        self._last = 0.0

    def _cb(self, stage, done, total, text=""):
        now = time.monotonic()
        if now - self._last >= 0.05 or (total and done >= total):
            self._last = now
            self.progress.emit(stage, int(done), int(total), str(text))

    def run(self):
        try:
            self.finished_ok.emit(self.fn(self.stop, self._cb))
        except Cancelled:
            self.cancelled.emit()
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


_icons: dict[str, QIcon] = {}


def thumb_icon(path: Path, size: int = 144) -> QIcon:
    key = str(path)
    if key not in _icons:
        t = thumbnail_rgba(path, size)
        if t:
            data, w, h = t
            img = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
            _icons[key] = QIcon(QPixmap.fromImage(img))
        else:
            _icons[key] = QIcon()
    return _icons[key]
