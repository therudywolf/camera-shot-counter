# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

Dates before December 2026 refer to private development; the public history starts in December 2026.

## [Unreleased]

## [0.1.1] - 2026-12-04

### Changed

- The file-numbering detail reads "Файлов на карте сейчас: N" instead of "Файлов на карте: N", so it no longer looks like it contradicts the running file number (window and CLI).
- README: a shorter first screen with a picture and a download block; install and how-it-works moved to `docs/`. Pictures and the CLI example are made by `tools/make_screenshots.py` against a fake camera.
- Licence: PolyForm Noncommercial 1.0.0 (`LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `pyproject.toml`). The repository had no licence before.
- README in English and Russian, `docs/adding-a-camera.md` in English (the Russian text moved to `docs/adding-a-camera.ru.md`).
- `pyproject.toml`: SPDX licence expression and licence files (needs setuptools 77 or newer), English description, project URLs.
- Stricter `.gitignore`: camera dumps (`dumps/`, `*_log.json`, `*.bin` outside the fixtures) and secrets.

### Fixed

- The window with no camera is as wide as the text column; the title no longer touches the theme button.
- The camera nickname and the camera clock in `tests/fixtures/r50v_getevent_initial.bin` are replaced by neutral values (the tests do not read them). The serial number was already scrubbed.

## [0.1.0] - 2026-10-28

First version: shutter count over USB (PTP) for Canon EOS (property `0xD167`) and by file numbering for other cameras; Tk window with light and dark themes, `--cli`, `--json` and `--dump`; camera profiles in TOML; Linux installer; Windows link through WPD with a WinUSB fallback (not tried on a real machine with a camera); GitHub Actions build of `CameraShotCounter.exe`; 73 tests.
