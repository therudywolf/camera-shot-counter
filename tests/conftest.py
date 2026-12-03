"""Shared test helpers: real camera data and a transport that replays answers."""

from __future__ import annotations

import struct
from pathlib import Path

from camera_shot_counter.ptp import RC_OK, Response

FIXTURES = Path(__file__).parent / 'fixtures'


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class FakeTransport:
    """Answers PTP operations from a table {opcode: data | Response | callable(params)}."""

    def __init__(self, answers: dict):
        self.answers = answers
        self.calls: list[tuple[int, tuple]] = []
        self.closed = False

    def open_session(self) -> None:
        pass

    def transaction(self, code, params=(), *, data_in=False, timeout_ms=10000) -> Response:
        params = tuple(params)
        self.calls.append((code, params))
        answer = self.answers.get(code, b'')
        if callable(answer):
            answer = answer(params)
        if isinstance(answer, Response):
            return answer
        return Response(RC_OK, [], answer)

    def close(self) -> None:
        self.closed = True


def ptp_string(text: str) -> bytes:
    if not text:
        return b'\x00'
    return struct.pack('<B', len(text) + 1) + (text + '\x00').encode('utf-16-le')


def u32_array(values) -> bytes:
    values = list(values)
    return struct.pack(f'<I{len(values)}I', len(values), *values)


def object_info(filename: str, parent: int, folder: bool = False, storage: int = 0x00010001) -> bytes:
    return (struct.pack('<IHHI', storage, 0x3001 if folder else 0x3000, 0, 1234)
            + struct.pack('<HIIIIII', 0, 0, 0, 0, 0, 0, 0)
            + struct.pack('<I', parent)
            + struct.pack('<HII', 1 if folder else 0, 0, 0)
            + ptp_string(filename) + ptp_string('20261027T194500') + ptp_string('') + ptp_string(''))


def card(tree: dict[int, tuple[str, int, bool]], storage: int = 0x00010001) -> dict:
    """Answers for a memory card; tree maps handle -> (name, parent handle, is_folder)."""
    def handles(params):
        _storage, _fmt, parent = params
        return u32_array(h for h, (_, p, _) in tree.items() if p == parent)

    def info(params):
        name, parent, is_folder = tree[params[0]]
        return object_info(name, parent, is_folder, storage)

    return {0x1004: u32_array([storage]), 0x1007: handles, 0x1008: info}
