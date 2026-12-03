# Adding a camera

**English** · [Русский](adding-a-camera.ru.md)

A camera is described by one TOML file: which ways of reading the shutter count to try, and in what order.

## 1. See what the program already finds

Connect the camera and run:

```bash
camera-shot-counter --cli
```

Without a profile the program tries its defaults: the Canon EOS counter (`0xD167`) first, then file numbering. If the result is already right, a profile is only needed for the name and the note under the number.

## 2. Take a dump

```bash
camera-shot-counter --dump ~/dumps/before
```

The folder gets `*_log.json` (every request and answer) and `.bin` files with the raw data. **The dump contains the camera's serial number, often its nickname, and its clock**: scrub all three before you put a dump into a repository. Keep dump folders out of git (`dumps/` and `*_log.json` are in `.gitignore`).

### Canon EOS: find the counter

1. Take the dump `before`, shoot 3–5 frames with the mechanical shutter, take the dump `after`.
2. Compare them: `python tools/eos_props.py ~/dumps/before ~/dumps/after`
3. The counter is the property whose number grew by exactly the number of frames. A pair of round numbers such as `12000, 13000` is a range, as on the R50 V: it does not change until the count crosses the border.

All properties at once: `python tools/eos_props.py ~/dumps/before`. Dump one camera at a time.

## 3. Write the profile

The file `src/camera_shot_counter/cameras/<maker>-<model>.toml`:

```toml
name = "Canon EOS R10"            # how the window shows it
usb = ["04a9:xxxx"]               # VID:PID from lsusb, optional
models = ["Canon EOS R10"]        # the model as the camera reports it

[[method]]                        # tried in order until one succeeds
type = "canon_eos_event"
property = 0xD167
format = "range"                  # "u32": an exact number, "range": [size, flag, from, to], "auto"
note = "The note under the number in the window."   # the window is in Russian, so write it in Russian

[[method]]
type = "file_numbering"
```

| `type` | Parameters | What it does |
|---|---|---|
| `canon_eos_event` | `property`, `format`, `note` | the value of a property from the Canon EOS event stream |
| `ptp_device_property` | `property`, `datatype` (`uint32`, `uint16`, …), `note` | a plain PTP property (`GetDevicePropValue`) |
| `file_numbering` | `files_per_folder`, `note` | an estimate from the largest file number; `files_per_folder = 100` is for old Canons that open a new folder every 100 files |

The model is the Model field of the camera's answer: it is the first line of the `--cli` output and in the dump (operation `0x1001`).

## 4. Try it and send it

- **Only for yourself, without a rebuild**: put the file into `~/.config/camera-shot-counter/cameras/` (Linux) or `%APPDATA%\camera-shot-counter\cameras\` (Windows). Such profiles take precedence over the built-in ones.
- **Into the repository**: the file in `src/camera_shot_counter/cameras/`, then `pytest`, commit and a pull request. GitHub Actions builds a new exe; on Linux run `packaging/linux/install.sh` again.

A test on the camera's raw answers, in the style of `tests/test_scanner.py`, is welcome. Scrub the serial number, the nickname and the clock in the fixture first.
