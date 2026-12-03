import struct

import pytest

from camera_shot_counter import canon_eos
from camera_shot_counter.ptp import Session

from conftest import FakeTransport, fixture_bytes

R50V_COUNTER = bytes.fromhex('10000000 01000000 e02e0000 c8320000')


def test_counter_in_real_r50v_event_dump():
    values = canon_eos.property_values(fixture_bytes('r50v_getevent_initial.bin'))
    assert values[0xD167] == R50V_COUNTER
    assert canon_eos.decode_counter(values[0xD167]) == (12000, 13000)


def test_iter_events_stops_at_terminator():
    record = struct.pack('<III', 16, 0xC189, 0xD167) + struct.pack('<I', 5)
    data = record + struct.pack('<II', 8, 0) + b'junk after the end'
    assert list(canon_eos.iter_events(data)) == [(0xC189, record[8:])]


@pytest.mark.parametrize('raw, layout, expected', [
    (struct.pack('<I', 4321), 'auto', (4321, None)),
    (struct.pack('<I', 4321), 'u32', (4321, None)),
    (R50V_COUNTER, 'range', (12000, 13000)),
    (struct.pack('<4I', 16, 1, 500, 500), 'auto', (500, None)),
])
def test_decode_counter(raw, layout, expected):
    assert canon_eos.decode_counter(raw, layout) == expected


def test_decode_counter_rejects_unknown_layout():
    with pytest.raises(ValueError):
        canon_eos.decode_counter(struct.pack('<3I', 1, 2, 3))


def test_read_properties_switches_modes_on_and_off():
    transport = FakeTransport({0x9116: fixture_bytes('r50v_getevent_initial.bin')})
    values = canon_eos.read_properties(Session(transport), {0xD167})
    assert values[0xD167] == R50V_COUNTER
    assert transport.calls == [(0x9114, (1,)), (0x9115, (1,)), (0x9116, ()), (0x9115, (0,)), (0x9114, (0,))]
