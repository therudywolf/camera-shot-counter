"""Light and dark palettes for the window, and the system's own light/dark preference."""

from __future__ import annotations

import subprocess
import sys

LIGHT = {
    'bg': '#f4f5f7', 'card': '#ffffff', 'border': '#dcdfe4', 'text': '#1f2328', 'muted': '#656d76',
    'accent': '#1d4ed8', 'error': '#b42318',
    'button': '#1d4ed8', 'button_active': '#1e40af', 'button_disabled': '#9db4ec', 'button_text_disabled': '#eef2ff',
}

DARK = {
    'bg': '#0e1013', 'card': '#171a1f', 'border': '#2a2f37', 'text': '#e6e8eb', 'muted': '#9198a1',
    'accent': '#7aa2ff', 'error': '#ff7b72',
    'button': '#2f62e6', 'button_active': '#3b74ff', 'button_disabled': '#2a3550', 'button_text_disabled': '#7d8aa8',
}


def system_prefers_dark() -> bool:
    try:
        if sys.platform == 'win32':
            import winreg
            path = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, 'AppsUseLightTheme')[0] == 0
        if sys.platform == 'darwin':
            command = ['defaults', 'read', '-g', 'AppleInterfaceStyle']
        else:
            command = ['gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme']
        out = subprocess.run(command, capture_output=True, text=True, timeout=3).stdout
        return 'dark' in out.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def set_dark_title_bar(root, dark: bool) -> None:
    """Windows 10 20H1+ and 11 draw the title bar light unless asked; other systems follow their theme."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))  # 20: DWMWA_USE_IMMERSIVE_DARK_MODE
    except (OSError, AttributeError):
        pass
