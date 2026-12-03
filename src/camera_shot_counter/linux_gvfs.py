"""GNOME (gvfs) mounts cameras automatically and keeps their USB interface busy; this releases them."""

from __future__ import annotations

import re
import shutil
import subprocess

URI = re.compile(r'gphoto2://\S+')


def camera_mounts() -> list[str]:
    if shutil.which('gio') is None:
        return []
    try:
        out = subprocess.run(['gio', 'mount', '-l'], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return sorted(set(URI.findall(out)))


def unmount_cameras() -> list[str]:
    """Unmount every gphoto2:// mount; returns the URIs that were released."""
    released = []
    for uri in camera_mounts():
        try:
            result = subprocess.run(['gio', 'mount', '-u', uri], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            released.append(uri)
    return released
