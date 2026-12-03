"""Lists cameras on this computer and opens connections to them."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable

from .ptp import Transport

GVFS_NOTICE = 'Камера была открыта в «Файлах» GNOME, программа отключила её оттуда.'


@dataclass
class DeviceRef:
    """A camera found on this computer; opener(notices) returns a connected transport."""

    port: str
    label: str
    vid: int | None
    pid: int | None
    opener: Callable[[list[str]], Transport]

    def open(self, notices: list[str]) -> Transport:
        return self.opener(notices)


def list_devices(transport: str = 'auto') -> list[DeviceRef]:
    if transport == 'wpd' or (transport == 'auto' and sys.platform == 'win32'):
        from . import transport_wpd
        return transport_wpd.list_devices()
    from . import transport_usb
    return [DeviceRef(cam.port, cam.label, cam.dev.idVendor, cam.dev.idProduct, _usb_opener(cam))
            for cam in transport_usb.find_cameras()]


def _usb_opener(camera) -> Callable[[list[str]], Transport]:
    from . import transport_usb

    def open_camera(notices: list[str]) -> Transport:
        def release_busy() -> bool:
            if not sys.platform.startswith('linux'):
                return False
            from . import linux_gvfs
            released = bool(linux_gvfs.unmount_cameras())
            if released and GVFS_NOTICE not in notices:
                notices.append(GVFS_NOTICE)
            return released

        return transport_usb.UsbTransport(camera, release_busy)

    return open_camera
