import json

from camera_shot_counter import profiles, scanner
from camera_shot_counter.cli import format_count
from camera_shot_counter.devices import DeviceRef
from camera_shot_counter.ptp import ROOT

from conftest import FakeTransport, card, fixture_bytes

R50V_ANSWERS = {
    0x1001: fixture_bytes('r50v_deviceinfo.bin'),
    0x9116: fixture_bytes('r50v_getevent_initial.bin'),
}


def ref_for(transport, vid=0x04A9, pid=0x3320) -> DeviceRef:
    return DeviceRef('usb:003,006', 'Canon Digital Camera', vid, pid, lambda notices: transport)


def test_r50v_end_to_end():
    transport = FakeTransport(R50V_ANSWERS)
    report = scanner.probe(ref_for(transport), profiles.load_profiles())
    assert report.error == ''
    assert (report.model, report.firmware, report.profile) == ('Canon EOS R50 V', '3-1.2.0', 'Canon EOS R50 V')
    assert (report.reading.kind, report.reading.low, report.reading.high) == ('range', 12000, 13000)
    assert format_count(report.reading) == '12 000 – 13 000'
    assert 0x9088 not in [code for code, _ in transport.calls]  # the mode dial is never touched
    assert transport.closed


def test_open_failure_becomes_error_text():
    def fail(notices):
        raise OSError('камеру занимает другая программа')

    ref = DeviceRef('usb:003,007', 'Canon Digital Camera', 0x04A9, 0x306F, fail)
    report = scanner.probe(ref, profiles.load_profiles())
    assert report.reading is None and 'другая программа' in report.error


def test_connection_error_in_one_method_falls_back_to_the_next():
    def get_event(params):
        raise OSError('устройство отключено')

    transport = FakeTransport({**R50V_ANSWERS, 0x9116: get_event, **card({
        1: ('DCIM', ROOT, True), 2: ('100CANON', 1, True), 3: ('IMG_0042.JPG', 2, False)})})
    report = scanner.probe(ref_for(transport), profiles.load_profiles())
    assert (report.reading.kind, report.reading.low) == ('estimate', 42)
    assert report.tried == ['устройство отключено']


def test_dump_writes_raw_answers(tmp_path):
    scanner.probe(ref_for(FakeTransport(R50V_ANSWERS)), profiles.load_profiles(), dump_dir=tmp_path)
    log = json.loads((tmp_path / 'usb_003_006_log.json').read_text(encoding='utf-8'))
    assert [entry['op'] for entry in log][:3] == ['0x1001', '0x9114', '0x9115']
    assert (tmp_path / log[0]['data_file']).read_bytes() == R50V_ANSWERS[0x1001]


def test_format_count_kinds():
    from camera_shot_counter.methods import Reading
    assert format_count(Reading('exact', 1234)) == '1 234'
    assert format_count(Reading('estimate', 1965)) == '≈ 1 965'
