#!/usr/bin/env python3
"""Lists Canon EOS properties from dumps saved with --dump, or compares two dumps.

    python tools/eos_props.py DUMP                # every property the camera reported
    python tools/eos_props.py BEFORE AFTER        # only properties that changed

Make BEFORE, take a few shots, make AFTER: a shutter counter is one of the properties
that changed. Dump one camera at a time.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from camera_shot_counter.canon_eos import OC_EOS_GET_EVENT, property_values  # noqa: E402


def load(folder: Path) -> dict[int, bytes]:
    values: dict[int, bytes] = {}
    for log in sorted(folder.glob('*_log.json')):
        for entry in json.loads(log.read_text(encoding='utf-8')):
            if entry['op'] == f'0x{OC_EOS_GET_EVENT:04X}' and 'data_file' in entry:
                values.update(property_values((folder / entry['data_file']).read_bytes()))
    return values


def describe(raw: bytes) -> str:
    words = struct.unpack_from(f'<{len(raw) // 4}I', raw)
    shown = ', '.join(str(w) for w in words[:8]) + (', …' if len(words) > 8 else '')
    return f'{len(raw):4d} байт  [{shown}]'


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print(__doc__)
        return 2
    before = load(Path(argv[0]))
    if len(argv) == 1:
        for prop in sorted(before):
            print(f'0x{prop:04X}  {describe(before[prop])}')
        print(f'\nсвойств: {len(before)}')
        return 0
    after = load(Path(argv[1]))
    changed = [p for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]
    for prop in changed:
        print(f'0x{prop:04X}\n  до:    {describe(before.get(prop, b""))}\n  после: {describe(after.get(prop, b""))}')
    print(f'\nизменилось свойств: {len(changed)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
