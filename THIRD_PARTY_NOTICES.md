# Third-party components

camera-shot-counter itself is under the PolyForm Noncommercial License 1.0.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)). The source in this repository does not contain the components below; `pip` installs them from PyPI (`pyproject.toml`). The Windows `.exe` built by `packaging/windows/camera-shot-counter.spec` does contain them, each under its own licence.

| Component | Used for | Licence |
|---|---|---|
| [PyUSB](https://github.com/pyusb/pyusb) | USB access (libusb transport) | BSD-3-Clause |
| [libusb-package](https://github.com/pyocd/libusb-package) (Windows) | ships the libusb DLL for PyUSB | Apache-2.0 |
| [libusb](https://libusb.info/) 1.0 (inside libusb-package; on Linux the system library) | USB | LGPL-2.1-or-later |
| [comtypes](https://github.com/enthought/comtypes) (Windows) | COM calls of the WPD transport | MIT |
| CPython, Tcl/Tk (the window), the Microsoft VC++ runtime | runtime inside the `.exe` | PSF-2.0, Tcl/Tk (BSD-style), Microsoft redistributable terms |
| PyInstaller bootloader | starts the `.exe` | GPL-2.0-or-later with the bootloader exception, which allows any licence for the program it packs |
| [pytest](https://pytest.org/) (development only) | tests | MIT |

libusb is used unmodified. You may replace it with another build: this program's source is available under [LICENSE](LICENSE), so run it from source against your own libusb, or rebuild the `.exe` with another `libusb-package`.

## Windows identifiers

The GUIDs, PROPERTYKEY ids and Win32 constants in `src/camera_shot_counter/transport_wpd.py` come from the Windows 10 SDK headers (Microsoft; Windows Portable Devices). The order of the WPD calls follows Microsoft's WPD team samples and the digiCamControl project, which sends Canon EOS commands the same way; both were read as references, and the code is this project's own.

## Canon

Canon, EOS and PowerShot are trademarks of Canon Inc.; this project is not affiliated with or endorsed by Canon. The Canon EOS property numbers (such as `0xD167`) and operation codes are the ones libgphoto2 documents; the test fixtures are real answers of an R50 V with the serial number and the camera nickname scrubbed.
