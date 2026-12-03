"""Canon EOS vendor extension: the event stream that carries property values."""

from __future__ import annotations

import struct
from typing import Iterator

from .ptp import Session

OC_EOS_SET_REMOTE_MODE = 0x9114
OC_EOS_SET_EVENT_MODE = 0x9115
OC_EOS_GET_EVENT = 0x9116

EVENT_PROP_VALUE_CHANGED = 0xC189

PROP_SHUTTER_RELEASE_COUNTER = 0xD167  # libgphoto2 name: EOS_ShutterReleaseCounter


def iter_events(data: bytes) -> Iterator[tuple[int, bytes]]:
    """Yield (record type, body) for each record of an EOS GetEvent data block."""
    pos = 0
    while pos + 8 <= len(data):
        size, kind = struct.unpack_from('<II', data, pos)
        if kind == 0 or size < 8 or pos + size > len(data):
            break  # terminator record (size 8, type 0) or garbage
        yield kind, data[pos + 8:pos + size]
        pos += size


def property_values(data: bytes) -> dict[int, bytes]:
    values = {}
    for kind, body in iter_events(data):
        if kind == EVENT_PROP_VALUE_CHANGED and len(body) >= 4:
            values[struct.unpack_from('<I', body)[0]] = body[4:]
    return values


def read_properties(session: Session, wanted: set[int], polls: int = 5) -> dict[int, bytes]:
    """Put the camera into PC remote mode just long enough to collect property values.

    The first GetEvent after SetEventMode(1) returns every property; that is the same
    sequence libgphoto2 uses. Both modes are switched off again before returning.
    """
    session.call(OC_EOS_SET_REMOTE_MODE, 1)
    session.call(OC_EOS_SET_EVENT_MODE, 1)
    values: dict[int, bytes] = {}
    try:
        for _ in range(polls):
            data = session.call(OC_EOS_GET_EVENT, data_in=True).data
            values.update(property_values(data))
            if wanted <= values.keys() or (values and len(data) <= 8):
                break
    finally:
        for code in (OC_EOS_SET_EVENT_MODE, OC_EOS_SET_REMOTE_MODE):
            try:
                session.call(code, 0, check=False)
            except Exception:
                pass  # the session is closed right after this anyway
    return values


def decode_counter(raw: bytes, layout: str = 'auto') -> tuple[int, int | None]:
    """Return (low, high) from a counter property; high is None for an exact number.

    'u32'   - a plain 32-bit number.
    'range' - [struct size, flag, low, high]: a bucket, e.g. 12000..13000 on the EOS R50 V.
    'auto'  - pick by length.
    """
    words = struct.unpack_from(f'<{len(raw) // 4}I', raw)
    if layout == 'u32' or (layout == 'auto' and len(words) == 1):
        return words[0], None
    if layout in ('range', 'auto') and len(words) >= 4 and words[0] == len(raw):
        low, high = words[2], words[3]
        return (low, high) if high > low else (low, None)
    raise ValueError(f'непонятный формат счётчика: {raw.hex(" ")}')
