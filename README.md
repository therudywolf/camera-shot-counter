# camera-shot-counter

**English** · [Русский](README.ru.md)

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)
[![build](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml/badge.svg)](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml)

Shows the shutter count of cameras connected over USB: a small window or a terminal command, on Linux and Windows. It talks to the camera over PTP, the protocol gphoto2 and Canon's EOS Utility use, and only reads. The interface is in Russian. Source-available under the PolyForm Noncommercial License: free for noncommercial use, not open source. Not affiliated with Canon.

| Camera | Where the count comes from | What it shows |
|---|---|---|
| Canon EOS R50 V | property `0xD167` from the Canon EOS event stream | a range in steps of 1000, the camera reports nothing more precise |
| Canon PowerShot G3 | continuous file numbering on the card | an estimate: how many files (photos and videos) the camera has written |
| Other Canon EOS | the same `0xD167`, if the camera sends it | depends on the camera |
| Any PTP camera | file numbering on the card | an estimate |

New cameras are added as profiles: [docs/adding-a-camera.md](docs/adding-a-camera.md).

## Install on Linux

```bash
git clone https://github.com/therudywolf/camera-shot-counter.git
cd camera-shot-counter
packaging/linux/install.sh --pin
```

Needs Python 3.11+, Tk for Python (`python3-tkinter` on Fedora, `python3-tk` on Debian and Ubuntu) and libusb 1.0. The script puts the program into `~/.local/share/camera-shot-counter`, the `camera-shot-counter` command into `~/.local/bin` and a menu entry with an icon; `--pin` also pins it to the GNOME dock. Remove it with `packaging/linux/uninstall.sh` (your own camera profiles in `~/.config/camera-shot-counter` stay).

**USB access.** An ordinary user gets access to the camera through the udev rules from libgphoto2; Fedora with GNOME has them already. If the program says there is no permission, install `packaging/linux/60-camera-shot-counter.rules` (the commands are inside the file).

**GNOME.** The Files app opens a connected camera by itself and keeps it busy. The program notices this, releases the camera from Files and says so in the status line at the bottom of the window.

## Windows

`CameraShotCounter.exe` is built by GitHub Actions (PyInstaller): for `v*` tags it is attached to a release, for other builds it is an artifact on the Actions tab.

The program talks to the camera through the standard Windows driver (WPD), so nothing needs to be reinstalled. **This part has not been tried on a real Windows machine with a camera.** If something does not work, run `CameraShotCounter.exe --cli` in a console and keep the output.

Fallback: give the camera the WinUSB driver with [Zadig](https://zadig.akeo.ie/) and run `CameraShotCounter.exe --transport usb`. While WinUSB is installed, Windows and EOS Utility do not see the camera as usual; the standard driver can be restored in Device Manager.

## Usage

- **Window**: start "Счётчик кадров", connect and switch on the camera, press "Обновить" (Refresh). Light and dark themes, the choice is remembered.
- **Console**: `camera-shot-counter --cli`; JSON with `camera-shot-counter --json`.
- **Diagnostics**: `camera-shot-counter --dump DIR` saves every answer of the camera, which is what adding a new model needs. A dump holds the camera's serial number, nickname and clock: do not send it around or put it into git.
- **Link**: `--transport auto|usb|wpd`. The default is WPD on Windows and libusb elsewhere.

## How it works

The program only reads: camera settings do not change and no shot is taken.

- **Canon EOS** (R50 V and other recent bodies): the program briefly switches the camera into PC-link mode (`SetRemoteMode`, `SetEventMode`), receives the block of properties and finds `0xD167`, the release counter. The R50 V reports it as a range; in the test fixture it is `[12000, 13000]`. Both modes are switched off before disconnecting, and the mode dial is not locked.
- **Old compacts** (PowerShot G3): the camera has no counter, so the largest file number on the card is used. On the G3 the folder number (`119CANON` holds files 1901–2000) also shows the wrap-arounds past 9999.

Limits: the number from the camera is what the camera reports, and what exactly it counts (the mechanical shutter or every release) Canon does not document. File numbering is an estimate: a numbering reset or a card with files under high numbers distorts it.

## What is not here

- **Network.** The code makes no network calls and sends no telemetry; it talks to the camera over USB and to nothing else.
- **Camera dumps.** The files from `--dump` hold the serial number, the nickname and the clock of the camera; `dumps/` and `*_log.json` are in `.gitignore`. The tests run on real R50 V answers (`tests/fixtures`) with the serial number, the nickname and the camera clock scrubbed; no camera is needed for them.
- **Settings in git.** The window theme is kept in `settings.json` next to your profiles: `~/.config/camera-shot-counter` (Linux) or `%APPDATA%\camera-shot-counter` (Windows).

## Repository layout

```
src/camera_shot_counter/
  cli.py, gui.py, theme.py, settings.py        entry points: console, Tk window, themes, settings
  scanner.py, devices.py, profiles.py          finding cameras, profiles, choosing a method
  methods.py, canon_eos.py                     the ways to get a number
  ptp.py, transport_usb.py, transport_wpd.py   PTP, libusb (Linux; Windows with WinUSB), Windows Portable Devices
  cameras/*.toml                               built-in profiles
packaging/linux, packaging/windows             installer, udev rule, .exe build
tests/                                         pytest, fixtures with real R50 V answers
tools/eos_props.py                             compares dumps, finds the counter
```

## Development and checks

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest          # 73 tests, under a second
.venv/bin/camera-shot-counter --cli
```

GitHub Actions runs the tests on Linux and Windows and builds the exe; a `v*` tag attaches it to a release. Changes: [CHANGELOG.md](CHANGELOG.md). State of the project: [docs/STATUS.md](docs/STATUS.md).

## Licence

[PolyForm Noncommercial License 1.0.0](LICENSE). The source is available, but this is not an open-source licence.

In plain words:

- You may run, read, change, fork and share it for any noncommercial purpose: personal use, study, hobby projects, research, and use by charities, schools, public research bodies and government institutions.
- Keep the licence text and the notice from [NOTICE](NOTICE) with every copy and with the changes you share: `Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)`.
- Commercial use needs the author's written permission: selling it, putting it into a paid product or service, using it for a company's business.

[LICENSE](LICENSE) is the text that counts; this summary is not legal advice. Third-party components keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Canon, EOS and PowerShot are trademarks of Canon Inc.

## Security

See [SECURITY.md](SECURITY.md).
