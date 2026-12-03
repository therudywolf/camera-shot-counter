import pytest

from camera_shot_counter.ptp import DeviceInfo, ObjectInfo, PTPError, Response, Session

from conftest import FakeTransport, fixture_bytes, object_info


def test_device_info_from_real_r50v():
    info = DeviceInfo.parse(fixture_bytes('r50v_deviceinfo.bin'))
    assert info.manufacturer == 'Canon.Inc'
    assert info.model == 'Canon EOS R50 V'
    assert info.device_version == '3-1.2.0'
    # Newer Canons announce Microsoft's MTP extension (6), not Canon's (0x0B); libgphoto2
    # remaps it by USB vendor id. Canon support is detected from the operations instead.
    assert info.vendor_extension_id == 6
    assert 0x9116 in info.operations
    assert info.serial_number == '0' * 32  # scrubbed in the fixture


def test_truncated_device_info_keeps_what_was_read():
    info = DeviceInfo.parse(fixture_bytes('r50v_deviceinfo.bin')[:40])
    assert (info.standard_version, info.vendor_extension_id) == (100, 6)
    assert info.model == ''


def test_object_info_fields():
    file = ObjectInfo.parse(object_info('CRW_1964.CRW', parent=7))
    assert (file.filename, file.parent, file.is_folder) == ('CRW_1964.CRW', 7, False)
    assert file.capture_date == '20261027T194500'
    assert ObjectInfo.parse(object_info('119CANON', parent=1, folder=True)).is_folder


def test_session_raises_on_error_response():
    session = Session(FakeTransport({0x1001: Response(0x2005, [])}))
    with pytest.raises(PTPError, match='0x2005'):
        session.device_info()
