"""Regenerates docs/img/*.png and docs/cli-example.txt from the real program and a fake camera.

The real Tk window and the real CLI run against test doubles from tests/ (FakeTransport,
the scrubbed R50 V fixtures, an invented memory card for the G3). Nothing is read from this
computer: the camera list, the profiles folder and the theme setting are replaced, so the
pictures do not depend on who runs the script.

Windows only (the window is grabbed with PrintWindow, flag 2, so only the window's own
pixels are read, not the screen). Needs Pillow: pip install pillow.

    python tools/make_screenshots.py
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import io
import struct
import sys
from ctypes import wintypes
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tests')]

if sys.platform != 'win32':
    sys.exit('make_screenshots.py grabs the window with PrintWindow and runs on Windows only')

# Before Tk is created: per-monitor DPI awareness, so the window is drawn sharp, not stretched.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except (OSError, AttributeError):
    ctypes.windll.user32.SetProcessDPIAware()

import tkinter as tk  # noqa: E402

from PIL import Image  # noqa: E402

from camera_shot_counter import cli, devices, gui, profiles, settings  # noqa: E402
from camera_shot_counter.devices import DeviceRef  # noqa: E402
from camera_shot_counter.ptp import ROOT as PTP_ROOT  # noqa: E402
from conftest import FakeTransport, card, fixture_bytes, ptp_string  # noqa: E402

IMG_DIR = ROOT / 'docs' / 'img'
SCALE = 2.0  # Tk scaling: 1.0 is 72 points per inch ... 2.0 draws the window twice as big as at 100%


def u16_array(values) -> bytes:
    values = list(values)
    return struct.pack(f'<I{len(values)}H', len(values), *values)


def g3_device_info() -> bytes:
    """GetDeviceInfo answer of an invented PowerShot G3: no counter, files only."""
    return (struct.pack('<HIH', 100, 0, 100) + ptp_string('')
            + struct.pack('<H', 0)
            + u16_array([0x1001, 0x1002, 0x1003, 0x1004, 0x1007, 0x1008])  # operations
            + u16_array([]) + u16_array([]) + u16_array([]) + u16_array([])
            + ptp_string('Canon Inc.') + ptp_string('Canon PowerShot G3')
            + ptp_string('1.0.0.0') + ptp_string('SN-EXAMPLE-0001'))


def g3_answers() -> dict:
    """An invented card: folder 119CANON holds IMG_1901..IMG_1950, so the estimate is 1950 files."""
    tree = {1: ('DCIM', PTP_ROOT, True), 2: ('119CANON', 1, True)}
    for i in range(1901, 1951):
        tree[100 + i] = (f'IMG_{i}.JPG', 2, False)
    return {0x1001: g3_device_info(), **card(tree)}


R50V = {0x1001: fixture_bytes('r50v_deviceinfo.bin'), 0x9116: fixture_bytes('r50v_getevent_initial.bin')}


def fake_camera(port: str, label: str, vid: int, pid: int, answers: dict) -> DeviceRef:
    return DeviceRef(port, label, vid, pid, lambda notices: FakeTransport(answers))


def r50v_ref() -> DeviceRef:
    return fake_camera('usb:001,004', 'Canon Digital Camera', 0x04A9, 0x3320, R50V)


def g3_ref() -> DeviceRef:
    return fake_camera('usb:001,007', 'Canon Digital Camera', 0x04A9, 0x306F, g3_answers())


# --- the real window, grabbed by its own pixels --------------------------------------------------

user32, gdi32, dwmapi = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.dwmapi


def grab(hwnd: int) -> Image.Image:
    """The window (title bar included) via PrintWindow(PW_RENDERFULLCONTENT), cropped to the visible frame."""
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    window_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    if not user32.PrintWindow(hwnd, memory_dc, 2):
        raise RuntimeError('PrintWindow failed')

    class BitmapInfo(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('width', wintypes.LONG), ('height', wintypes.LONG),
                    ('planes', wintypes.WORD), ('bits', wintypes.WORD), ('compression', wintypes.DWORD),
                    ('image_size', wintypes.DWORD), ('x_ppm', wintypes.LONG), ('y_ppm', wintypes.LONG),
                    ('used', wintypes.DWORD), ('important', wintypes.DWORD)]

    info = BitmapInfo(ctypes.sizeof(BitmapInfo), width, -height, 1, 32, 0)
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory_dc, bitmap, 0, height, buffer, ctypes.byref(info), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, window_dc)
    image = Image.frombuffer('RGBA', (width, height), buffer, 'raw', 'BGRA', 0, 1).convert('RGB')
    frame = wintypes.RECT()  # DWMWA_EXTENDED_FRAME_BOUNDS: the frame without the invisible resize border
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(frame), ctypes.sizeof(frame)) == 0:
        image = image.crop((frame.left - rect.left, frame.top - rect.top,
                            frame.right - rect.left, frame.bottom - rect.top))
    return image


def screenshot(cameras: list[DeviceRef], theme: str, out: Path) -> None:
    """Opens the real window against the given fake cameras, waits for the scan, saves a PNG, closes."""
    devices.list_devices = lambda transport='auto': cameras
    settings.load = lambda: {'theme': theme}
    settings.save = lambda data: None
    profiles.user_profile_dir = lambda: Path('does-not-exist')  # only the built-in profiles

    root = tk.Tk(className='camera-shot-counter')
    try:
        root.tk.call('tk', 'scaling', SCALE)
        app = gui.App(root)
        root.geometry('+120+80')
        root.lift()
        root.focus_force()  # an active title bar in every picture
        def settled(ticks=[0]):  # the scan runs in a thread and reports back through root.after
            if app.reports is not None and not app.scanning:
                ticks[0] += 1
            root.after(50, settled) if ticks[0] < 6 else root.quit()

        root.after(50, settled)
        root.mainloop()
        hwnd = user32.GetParent(root.winfo_id())
        image = grab(hwnd)
        out.parent.mkdir(parents=True, exist_ok=True)
        image.save(out, optimize=True)
        print(f'{out.relative_to(ROOT)}  {image.width}x{image.height}')
    finally:
        root.destroy()


def cli_example(out: Path) -> None:
    """The real CLI run against the same fake camera."""
    devices.list_devices = lambda transport='auto': [r50v_ref(), g3_ref()]
    profiles.user_profile_dir = lambda: Path('does-not-exist')
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        cli.run_cli(argparse.Namespace(dump=None, json=False, transport='auto'))
    out.write_text(buffer.getvalue().rstrip() + '\n', encoding='utf-8')
    print(f'{out.relative_to(ROOT)}\n{buffer.getvalue()}')


def main() -> int:
    screenshot([r50v_ref()], 'light', IMG_DIR / 'main.png')
    screenshot([r50v_ref(), g3_ref()], 'dark', IMG_DIR / 'two-cameras.png')
    screenshot([], 'light', IMG_DIR / 'no-camera.png')
    cli_example(ROOT / 'docs' / 'cli-example.txt')
    return 0


if __name__ == '__main__':
    sys.exit(main())
