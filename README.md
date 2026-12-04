# camera-shot-counter

**English** · [Русский](README.ru.md)

[![release](https://img.shields.io/github/v/release/therudywolf/camera-shot-counter)](https://github.com/therudywolf/camera-shot-counter/releases)
[![build](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml/badge.svg)](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)

Reads the shutter count of a camera plugged in over USB and shows it in a small window or in the terminal. Linux and Windows. Read-only; the camera is not changed and no shot is taken. The interface is in Russian.

![The window: Canon EOS R50 V, 12 000 – 13 000 shutter releases](docs/img/main.png)

*The window against a fake camera: the R50 V answers from `tests/fixtures`, no real camera in the picture. Made by [`tools/make_screenshots.py`](tools/make_screenshots.py).*

## Download

**Windows:** [CameraShotCounter.exe](https://github.com/therudywolf/camera-shot-counter/releases/latest/download/CameraShotCounter.exe) ([release page](https://github.com/therudywolf/camera-shot-counter/releases/latest)) (15 MB, built by GitHub Actions).

1. Download `CameraShotCounter.exe` and run it. There is no installer.
2. Connect the camera by USB and switch it on.
3. Press "Обновить" (Refresh): the number appears in a card per camera.

The Windows part has not been tried on a real machine with a camera. If it does not work, run `CameraShotCounter.exe --cli` in a console and keep the output.

**Linux:** no package, install from source: `git clone https://github.com/therudywolf/camera-shot-counter.git`, then `packaging/linux/install.sh --pin`. Needs Python 3.11+, Tk and libusb 1.0. Details: [docs/install.md](docs/install.md).

## What it does

- **Canon EOS counter.** On the EOS R50 V it reads property `0xD167` and shows a range in steps of 1000: the camera reports nothing more precise.
- **File-numbering estimate.** For the PowerShot G3 and any other PTP camera it takes the last file number on the card. This is an estimate, not a counter.
- **Several cameras.** Every connected camera gets its own card.

![Two cameras in the dark theme: an R50 V range and a PowerShot G3 file estimate](docs/img/two-cameras.png)

- **Console.** `camera-shot-counter --cli` prints text, `--json` prints JSON.
- **Camera profiles.** A TOML file picks the methods for a model; [adding a camera](docs/adding-a-camera.md).
- **Dumps.** `--dump DIR` saves every answer of the camera, which a new model needs. A dump holds the serial number, nickname and clock: do not send it around or put it into git.
- **Themes.** Light and dark; the choice is remembered.
- **No network.** The code makes no network calls and sends no telemetry.

| Camera | Where the count comes from | What it shows |
|---|---|---|
| Canon EOS R50 V | property `0xD167` from the Canon EOS event stream | a range in steps of 1000 |
| Canon PowerShot G3 | continuous file numbering on the card | an estimate: how many files (photos and videos) the camera has written |
| Other Canon EOS | the same `0xD167`, if the camera sends it | depends on the camera |
| Any PTP camera | file numbering on the card | an estimate |

## Console output

`camera-shot-counter --cli` against the same fake cameras (the R50 V and an invented PowerShot G3 card; the output is real, made by the same script):

```text
Canon EOS R50 V  (usb:001,004)
  Прошивка: 3-1.2.0
  Пробег: 12 000 – 13 000 спусков затвора
  Камера сообщает пробег с шагом 1000 кадров; точное число знает только сервис Canon.
  Свойство: 0xD167
  Сырые данные: 10 00 00 00 01 00 00 00 e0 2e 00 00 c8 32 00 00

Canon PowerShot G3  (usb:001,007)
  Прошивка: 1.0.0.0
  Пробег: ≈ 1 950 файлов (фото и видео)
  Точного счётчика у этой камеры нет. Это оценка по сквозной нумерации файлов: фото и видео вместе. Сброс нумерации или карта с файлами под большими номерами искажают результат.
  Последний файл: 119CANON/IMG_1950.JPG
  Файлов на карте сейчас: 50
  Из них видео: 0
```

## How it works

It talks PTP, the protocol gphoto2 and Canon's EOS Utility use, and only reads. Canon EOS: the program briefly switches the camera into PC-link mode, takes the property block and finds `0xD167`. Old compacts have no counter, so the largest file number on the card is used. Limits: what exactly the camera counts (the mechanical shutter or every release) Canon does not document; a numbering reset or a card with files under high numbers distorts the file estimate. Details and the G3 folder rule: [docs/how-it-works.md](docs/how-it-works.md).

## What is not here

- **Camera dumps.** `dumps/` and `*_log.json` are in `.gitignore`. The tests run on real R50 V answers (`tests/fixtures`) with the serial number, the nickname and the camera clock scrubbed; no camera is needed for them.
- **Settings in git.** The window theme is kept in `settings.json` next to your profiles: `~/.config/camera-shot-counter` (Linux) or `%APPDATA%\camera-shot-counter` (Windows).

## Repository layout

```text
src/camera_shot_counter/   program: cli.py, gui.py, scanner.py, methods.py, ptp.py, transports, cameras/*.toml
packaging/                 Linux installer and udev rule, Windows .exe build
tests/                     pytest, fixtures with real R50 V answers
tools/                     make_screenshots.py (pictures for this README), eos_props.py (compares dumps)
docs/                      install, how it works, adding a camera, project state
```

## Checks

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest          # 73 tests, under a second
```

GitHub Actions runs the tests on Linux and Windows and builds the exe; a `v*` tag attaches it to a release. Changes: [CHANGELOG.md](CHANGELOG.md). State of the project: [docs/STATUS.md](docs/STATUS.md).

## Licence

[PolyForm Noncommercial License 1.0.0](LICENSE): source-available, not open source. Not affiliated with Canon.

- You may run, read, change, fork and share it for any noncommercial purpose: personal use, study, hobby projects, research, and use by charities, schools, public research bodies and government institutions.
- Keep the licence text and the notice from [NOTICE](NOTICE) with every copy and with the changes you share: `Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)`.
- Commercial use needs the author's written permission: selling it, putting it into a paid product or service, using it for a company's business.

[LICENSE](LICENSE) is the text that counts; this summary is not legal advice. Third-party components keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Canon, EOS and PowerShot are trademarks of Canon Inc.

## Security

See [SECURITY.md](SECURITY.md).
