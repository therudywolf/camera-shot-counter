"""PTP over USB bulk transfers through libusb (pyusb).

Used on Linux and macOS, and on Windows for cameras switched to a WinUSB/libusbK driver.
"""

from __future__ import annotations

import errno
import struct
import sys
import time
from dataclasses import dataclass
from typing import Callable, Sequence

import usb.core
import usb.util

from .ptp import OC_CLOSE_SESSION, OC_OPEN_SESSION, RC_OK, RC_SESSION_ALREADY_OPEN, PTPError, Response

STILL_IMAGE_CLASS = 6
COMMAND, DATA, RESPONSE = 1, 2, 3
READ_SIZE = 64 * 1024


class CameraBusyError(OSError):
    """Another program (e.g. a file manager) holds the camera."""


class CameraAccessError(OSError):
    """The OS does not let this user open the camera."""


def _backend():
    if sys.platform != 'win32':
        return None  # pyusb finds the system libusb itself
    import libusb_package
    import usb.backend.libusb1
    return usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)


@dataclass
class UsbCamera:
    """A USB device with a Still Image (PTP) interface."""

    dev: usb.core.Device
    interface: int

    @property
    def port(self) -> str:
        return f'usb:{self.dev.bus:03d},{self.dev.address:03d}'

    @property
    def label(self) -> str:
        try:
            return usb.util.get_string(self.dev, self.dev.iProduct) or ''
        except (usb.core.USBError, ValueError, NotImplementedError):
            return ''


def _ptp_interface(dev: usb.core.Device) -> int | None:
    try:
        for cfg in dev:
            for intf in cfg:
                if intf.bInterfaceClass == STILL_IMAGE_CLASS:
                    return intf.bInterfaceNumber
    except usb.core.USBError:
        pass
    return None


def find_cameras() -> list[UsbCamera]:
    cameras = []
    for dev in usb.core.find(find_all=True, backend=_backend()):
        number = _ptp_interface(dev)
        if number is not None:
            cameras.append(UsbCamera(dev, number))
    return cameras


class UsbTransport:
    """A claimed PTP interface; implements ptp.Transport."""

    def __init__(self, camera: UsbCamera, release_busy: Callable[[], bool] | None = None):
        self.dev = camera.dev
        self.interface = camera.interface
        self.tid = 0
        self.session_open = False
        intf = next(i for cfg in self.dev for i in cfg
                    if i.bInterfaceNumber == self.interface and i.bAlternateSetting == 0)
        self.ep_out = self._endpoint(intf, usb.util.ENDPOINT_OUT)
        self.ep_in = self._endpoint(intf, usb.util.ENDPOINT_IN)
        self._claim(release_busy)

    @staticmethod
    def _endpoint(intf, direction: int):
        ep = usb.util.find_descriptor(intf, custom_match=lambda e: (
            usb.util.endpoint_direction(e.bEndpointAddress) == direction
            and usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK))
        if ep is None:
            raise OSError('у камеры нет bulk-эндпоинтов PTP')
        return ep

    def _claim(self, release_busy: Callable[[], bool] | None) -> None:
        for attempt in range(8):
            try:
                usb.util.claim_interface(self.dev, self.interface)
                return
            except usb.core.USBError as e:
                if e.errno in (errno.EACCES, errno.EPERM):
                    raise CameraAccessError(
                        'нет прав на USB-устройство камеры; см. раздел «Доступ к USB» в README') from e
                if e.errno != errno.EBUSY:
                    raise
                if attempt == 0 and release_busy is not None:
                    release_busy()
                time.sleep(0.25)
        raise CameraBusyError('камеру занимает другая программа (например, файловый менеджер); '
                              'закройте её и нажмите «Обновить»')

    def open_session(self) -> None:
        self.tid = 0
        response = self.transaction(OC_OPEN_SESSION, [1])
        if response.code == RC_SESSION_ALREADY_OPEN:
            self.transaction(OC_CLOSE_SESSION)
            self.tid = 0
            response = self.transaction(OC_OPEN_SESSION, [1])
        if response.code != RC_OK:
            raise PTPError(OC_OPEN_SESSION, response.code)
        self.session_open = True

    def transaction(self, code: int, params: Sequence[int] = (), *, data_in: bool = False,
                    timeout_ms: int = 10000) -> Response:
        tid = self.tid
        self.tid += 1
        params = list(params)
        header = struct.pack('<IHHI', 12 + 4 * len(params), COMMAND, code, tid)
        self._write(header + struct.pack(f'<{len(params)}I', *params), timeout_ms)
        data = b''
        while True:
            kind, rcode, payload = self._read_container(timeout_ms)
            if kind == DATA:
                data = payload
            elif kind == RESPONSE:
                count = len(payload) // 4
                return Response(rcode, list(struct.unpack_from(f'<{count}I', payload)), data)

    def _write(self, buf: bytes, timeout_ms: int) -> None:
        self.dev.write(self.ep_out.bEndpointAddress, buf, timeout_ms)
        if len(buf) % self.ep_out.wMaxPacketSize == 0:
            self.dev.write(self.ep_out.bEndpointAddress, b'', timeout_ms)

    def _read(self, timeout_ms: int) -> bytearray:
        return bytearray(self.dev.read(self.ep_in.bEndpointAddress, READ_SIZE, timeout_ms))

    def _read_container(self, timeout_ms: int) -> tuple[int, int, bytes]:
        buf = self._read(timeout_ms)
        if not buf:  # zero-length packet that ended the previous transfer
            buf = self._read(timeout_ms)
        if len(buf) < 12:
            raise OSError(f'камера прислала обрывок PTP-контейнера ({len(buf)} байт)')
        length, kind, code, _tid = struct.unpack_from('<IHHI', buf)
        while len(buf) < length:
            chunk = self._read(timeout_ms)
            if not chunk:
                break
            buf += chunk
        return kind, code, bytes(buf[12:length])

    def close(self) -> None:
        try:
            if self.session_open:
                self.transaction(OC_CLOSE_SESSION, timeout_ms=3000)
        except (usb.core.USBError, OSError):
            pass
        finally:
            self.session_open = False
            try:
                usb.util.release_interface(self.dev, self.interface)
            except usb.core.USBError:
                pass
            usb.util.dispose_resources(self.dev)
