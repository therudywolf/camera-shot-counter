# Install and run

**English** · [Русский](install.ru.md)

## Linux

```bash
git clone https://github.com/therudywolf/camera-shot-counter.git
cd camera-shot-counter
packaging/linux/install.sh --pin
```

Needs Python 3.11+, Tk for Python (`python3-tkinter` on Fedora, `python3-tk` on Debian and Ubuntu) and libusb 1.0. The script puts the program into `~/.local/share/camera-shot-counter`, the `camera-shot-counter` command into `~/.local/bin` and a menu entry with an icon; `--pin` also pins it to the GNOME dock. Remove it with `packaging/linux/uninstall.sh` (your own camera profiles in `~/.config/camera-shot-counter` stay).

**USB access.** An ordinary user gets access to the camera through the udev rules from libgphoto2; Fedora with GNOME has them already. If the program says there is no permission, install `packaging/linux/60-camera-shot-counter.rules` (the commands are inside the file).

**GNOME.** The Files app opens a connected camera by itself and keeps it busy. The program notices this, releases the camera from Files and says so in the status line at the bottom of the window.

## Windows

`CameraShotCounter.exe` is built by GitHub Actions (PyInstaller): for `v*` tags it is attached to a [release](https://github.com/therudywolf/camera-shot-counter/releases/latest), for other builds it is an artifact on the Actions tab.

The program talks to the camera through the standard Windows driver (WPD), so nothing needs to be reinstalled. **This part has not been tried on a real Windows machine with a camera.** If something does not work, run `CameraShotCounter.exe --cli` in a console and keep the output.

Fallback: give the camera the WinUSB driver with [Zadig](https://zadig.akeo.ie/) and run `CameraShotCounter.exe --transport usb`. While WinUSB is installed, Windows and EOS Utility do not see the camera as usual; the standard driver can be restored in Device Manager.

## Usage

- **Window**: start "Счётчик кадров", connect and switch on the camera, press "Обновить" (Refresh). Light and dark themes, the choice is remembered.
- **Console**: `camera-shot-counter --cli`; JSON with `camera-shot-counter --json`.
- **Diagnostics**: `camera-shot-counter --dump DIR` saves every answer of the camera, which is what adding a new model needs. A dump holds the camera's serial number, nickname and clock: do not send it around or put it into git.
- **Link**: `--transport auto|usb|wpd`. The default is WPD on Windows and libusb elsewhere.
