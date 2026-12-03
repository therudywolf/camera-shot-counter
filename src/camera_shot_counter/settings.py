"""Per-user settings file and the folder that also holds user camera profiles."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def config_dir() -> Path:
    if sys.platform == 'win32':
        base = Path(os.environ.get('APPDATA') or Path.home())
    else:
        base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return base / 'camera-shot-counter'


def load() -> dict:
    try:
        return json.loads((config_dir() / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    folder = config_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'settings.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    except OSError:
        pass  # failing to remember the theme is not worth an error dialog
