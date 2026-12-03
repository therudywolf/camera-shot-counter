import pytest

from camera_shot_counter import methods
from camera_shot_counter.ptp import ROOT, DeviceInfo, Session

from conftest import FakeTransport, card

# The PowerShot G3 card as the camera listed it on 2026-10-28 (shortened).
G3_CARD = {
    1: ('DCIM', ROOT, True),
    2: ('119CANON', 1, True),
    10: ('CRW_1907.CRW', 2, False),
    11: ('CRW_1964.CRW', 2, False),
    12: ('MVI_1962.AVI', 2, False),
    13: ('MVI_1965.AVI', 2, False),
}


def test_file_numbering_on_g3_card():
    session = Session(FakeTransport(card(G3_CARD)))
    reading = methods.file_numbering(session, DeviceInfo(), {'files_per_folder': 100})
    assert (reading.kind, reading.low, reading.unit) == ('estimate', 1965, 'files')
    assert reading.details['Последний файл'] == '119CANON/MVI_1965.AVI'
    assert reading.details['Из них видео'] == '2'


def test_file_numbering_counts_wrap_from_folder_number():
    tree = {1: ('DCIM', ROOT, True), 2: ('200CANON', 1, True), 3: ('IMG_0005.JPG', 2, False)}
    reading = methods.file_numbering(Session(FakeTransport(card(tree))), DeviceInfo(), {'files_per_folder': 100})
    assert reading.low == 9999 + 5


def test_file_numbering_without_folder_rule_uses_plain_number():
    tree = {1: ('DCIM', ROOT, True), 2: ('100CANON', 1, True), 3: ('IMG_0042.JPG', 2, False)}
    reading = methods.file_numbering(Session(FakeTransport(card(tree))), DeviceInfo(), {})
    assert reading.low == 42


def test_file_numbering_on_empty_card():
    tree = {1: ('DCIM', ROOT, True)}
    with pytest.raises(methods.MethodFailed, match='нет снимков'):
        methods.file_numbering(Session(FakeTransport(card(tree))), DeviceInfo(), {})


def test_canon_method_skips_cameras_without_eos_events():
    with pytest.raises(methods.NotApplicable):
        methods.canon_eos_event(Session(FakeTransport({})), DeviceInfo(operations=[0x1001]), {})
