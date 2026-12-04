# How it works

**English** · [Русский](how-it-works.ru.md)

The program only reads: camera settings do not change and no shot is taken. It talks PTP, the protocol gphoto2 and Canon's EOS Utility use.

- **Canon EOS** (R50 V and other recent bodies): the program briefly switches the camera into PC-link mode (`SetRemoteMode`, `SetEventMode`), receives the block of properties and finds `0xD167`, the release counter. The R50 V reports it as a range; in the test fixture it is `[12000, 13000]`. Both modes are switched off before disconnecting, and the mode dial is not locked.
- **Old compacts** (PowerShot G3): the camera has no counter, so the largest file number on the card is used. On the G3 the folder number (`119CANON` holds files 1901–2000) also shows the wrap-arounds past 9999.

Limits: the number from the camera is what the camera reports, and what exactly it counts (the mechanical shutter or every release) Canon does not document. File numbering is an estimate: a numbering reset or a card with files under high numbers distorts it.

Which methods run for which camera is set by profiles: [adding-a-camera.md](adding-a-camera.md).

## Source layout

```text
src/camera_shot_counter/
  cli.py, gui.py, theme.py, settings.py        entry points: console, Tk window, themes, settings
  scanner.py, devices.py, profiles.py          finding cameras, profiles, choosing a method
  methods.py, canon_eos.py                     the ways to get a number
  ptp.py, transport_usb.py, transport_wpd.py   PTP, libusb (Linux; Windows with WinUSB), Windows Portable Devices
  cameras/*.toml                               built-in profiles
packaging/linux, packaging/windows             installer, udev rule, .exe build
tests/                                         pytest, fixtures with real R50 V answers
tools/eos_props.py                             compares dumps, finds the counter
tools/make_screenshots.py                      the pictures in docs/img and docs/cli-example.txt
```
