# PyInstaller spec for the Windows build: one windowed .exe with the camera profiles inside.
# Build from the repository root after `pip install . pyinstaller`:
#   pyinstaller --noconfirm packaging/windows/camera-shot-counter.spec
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

here = SPECPATH  # noqa: F821 - defined by PyInstaller

a = Analysis(
    [os.path.join(here, 'launcher.py')],
    datas=collect_data_files('camera_shot_counter'),
    binaries=collect_dynamic_libs('libusb_package'),
    hiddenimports=[
        'comtypes',  # imported lazily by transport_wpd
        'camera_shot_counter.gui',
        'camera_shot_counter.transport_usb',
        'camera_shot_counter.transport_wpd',
    ],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name='CameraShotCounter',
    console=False,
    upx=False,
    icon=os.path.join(here, 'icon.ico'),
)
