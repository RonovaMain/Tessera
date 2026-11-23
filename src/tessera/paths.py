"""Filesystem locations (resources, per-user config)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def resource(rel: str) -> Path:
    """Path to a bundled resource, both from source and from a PyInstaller build."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / rel
    return Path(__file__).resolve().parents[2] / rel


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        p = base / "Tessera"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        p = base / "tessera"
    p.mkdir(parents=True, exist_ok=True)
    return p
