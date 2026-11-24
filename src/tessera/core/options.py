from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields

from ..paths import config_dir


@dataclass
class Options:
    source: str = ""
    dest: str = ""
    operation: str = "copy"            # copy | move
    include_photos: bool = True
    include_videos: bool = True
    photos_dir: str = "Photos"
    videos_dir: str = "Videos"
    month_format: str = "num"          # num | name | iso
    unknown_dir: str = "Unknown date"
    date_fallback_mtime: bool = True
    date_prefix: bool = False
    similar_mode: str = "separate"     # off | separate | report
    similar_level: str = "normal"      # strict | normal | loose
    similar_window_h: int = 24         # 0 = no limit
    use_faces: bool = True
    skip_hidden: bool = True
    min_size_kb: int = 0
    exclude_names: str = ""
    verify_after_copy: bool = True      # compare every copy byte-for-byte right after copying
    verify_source: str = ""
    verify_archive: str = ""
    verify_mode: str = "trash"          # trash | delete
    verify_remove_empty: bool = True
    verify_deep: bool = False           # also check that the archive copies can be opened


@dataclass
class Prefs:
    language: str = "auto"             # auto | en | ru | uk | be
    theme: str = "system"              # system | light | dark


def _from_dict(cls, data: dict):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in names})


def load() -> tuple[Options, Prefs]:
    try:
        raw = json.loads((config_dir() / "settings.json").read_text("utf-8"))
        return _from_dict(Options, raw.get("options", {})), _from_dict(Prefs, raw.get("prefs", {}))
    except Exception:
        return Options(), Prefs()


def save(opts: Options, prefs: Prefs) -> None:
    try:
        (config_dir() / "settings.json").write_text(
            json.dumps({"options": asdict(opts), "prefs": asdict(prefs)}, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass
