"""Camera profiles: which methods to try for which camera.

Built-in profiles live in the package's cameras/ folder. TOML files in the user profile
folder are picked up without rebuilding the program and take precedence.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from . import settings

DEFAULT_METHODS = [
    {'type': 'canon_eos_event', 'property': 0xD167, 'format': 'auto'},
    {'type': 'file_numbering'},
]


@dataclass
class Profile:
    name: str
    source: str
    usb: list[tuple[int, int]] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    methods: list[dict] = field(default_factory=list)


def user_profile_dir() -> Path:
    return settings.config_dir() / 'cameras'


def parse_profile(text: str, source: str) -> Profile:
    data = tomllib.loads(text)
    usb = []
    for item in data.get('usb', []):
        vid, pid = item.split(':')
        usb.append((int(vid, 16), int(pid, 16)))
    return Profile(name=data['name'], source=source, usb=usb,
                   models=[m.strip().lower() for m in data.get('models', [])],
                   methods=list(data.get('method', [])))


def load_profiles(errors: list[str] | None = None) -> list[Profile]:
    profiles = []
    user_dir = user_profile_dir()
    if user_dir.is_dir():
        for path in sorted(user_dir.glob('*.toml')):
            try:
                profiles.append(parse_profile(path.read_text(encoding='utf-8'), str(path)))
            except (tomllib.TOMLDecodeError, KeyError, ValueError) as e:
                if errors is not None:
                    errors.append(f'Профиль {path.name} не прочитан: {e}')
    builtin = resources.files('camera_shot_counter') / 'cameras'
    for entry in sorted(builtin.iterdir(), key=lambda e: e.name):
        if entry.name.endswith('.toml'):
            profiles.append(parse_profile(entry.read_text(encoding='utf-8'), entry.name))
    return profiles


def match(profiles: list[Profile], vid: int | None, pid: int | None, model: str) -> Profile | None:
    model = (model or '').strip().lower()
    for profile in profiles:
        if model and model in profile.models:
            return profile
    for profile in profiles:
        if (vid, pid) in profile.usb:
            return profile
    return None
