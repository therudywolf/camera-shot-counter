# Status

Updated 2026-12-08. Current version: 0.1.1. Changes: [CHANGELOG.md](../CHANGELOG.md).

## What works

- Reads the shutter count of a camera over USB (PTP), read-only: the camera is not changed and no shot is taken.
- Window (Tk, light and dark theme) and console mode (`--cli`, `--json`, `--dump`). The interface is in Russian.
- Linux (installer with a udev rule) and Windows (`CameraShotCounter.exe` built by GitHub Actions; WPD link with a WinUSB fallback).
- Camera profiles are TOML files; see [adding-a-camera.md](adding-a-camera.md).

## Cameras

| Camera | Method | Result |
|---|---|---|
| Canon EOS R50 V | property `0xD167` | a range in steps of 1000 |
| Canon PowerShot G3 | continuous file numbering on the card | an estimate |
| Other Canon EOS | `0xD167`, if the camera sends it | depends on the camera |
| Any PTP camera | file numbering on the card | an estimate |

The R50 V decoding is tested against recorded answers of a real camera (`tests/fixtures`, personal fields scrubbed). The G3 and generic paths are estimates by design: such cameras have no counter.

## Checks

- `pytest`: 73 tests on Linux and Windows (Python 3.12), run by the `build` workflow on every pull request together with the PyInstaller build of the exe.
- gitleaks over the tree and the whole history: no findings.

## Limits

- The Windows path has not been tried on a real machine with a camera. If it fails, run `CameraShotCounter.exe --cli` in a console and keep the output.
- macOS is not supported or tested.
- What exactly the camera counts (mechanical shutter or every release) is not documented by Canon; the file-numbering estimate is distorted by a numbering reset or by a card with files under high numbers.
- The exe is not code-signed, so SmartScreen or an antivirus may warn.

## Data outside git

Camera dumps (`dumps/`, `*_log.json`, `*.bin`) hold the serial number, nickname and clock of the camera and are ignored by git. Window settings (`settings.json`) live in the user profile, not in the repository.
