"""Pure helpers of the WPD transport: no COM involved, so these run on any OS."""

import ctypes
import struct
import sys
import uuid
from datetime import datetime

import pytest

from camera_shot_counter import transport_wpd as wpd
from camera_shot_counter.ptp import FORMAT_ASSOCIATION, ROOT, VENDOR_CANON

EXIF = uuid.UUID('38010000-AE6C-4804-98BA-C57B46965FE7')  # WPD_OBJECT_FORMAT_EXIF
PROPERTIES_ONLY = uuid.UUID('30010000-AE6C-4804-98BA-C57B46965FE7')  # WPD_OBJECT_FORMAT_PROPERTIES_ONLY
CANON_CR2 = uuid.UUID('B1030000-AE6C-4804-98BA-C57B46965FE7')  # vendor format 0xB103 (R50 V image formats)


def ole_date(moment: datetime) -> float:
    return (moment - datetime(1899, 12, 30)).total_seconds() / 86400


def test_import_does_not_load_comtypes():
    if sys.platform != 'win32':
        assert 'comtypes' not in sys.modules


@pytest.mark.parametrize('pnp_id, expected', [
    (r'\\?\usb#vid_04a9&pid_3333#0123456789ab#{6ac27878-a6fa-4155-ba85-f98f491d4f33}', (0x04A9, 0x3333)),
    (r'\\?\USB#VID_04A9&PID_32F8&MI_00#7&2b4b5a1&0&0000#{6ac27878-a6fa-4155-ba85-f98f491d4f33}', (0x04A9, 0x32F8)),
    (r'\\?\swd#wpdbusenum#_??_usbstor#disk&ven_generic#{6ac27878-a6fa-4155-ba85-f98f491d4f33}', (None, None)),
    ('', (None, None)),
])
def test_parse_vid_pid(pnp_id, expected):
    assert wpd.parse_vid_pid(pnp_id) == expected


@pytest.mark.parametrize('protocol, expected', [
    ('MTP: 1.00', True), ('PTP: 1.00', True), (' ptp: 1.0', True),
    ('MSC:', False), ('Bluetooth', False),
    (None, True), ('', True), ('  ', True),  # unreadable protocol: keep the device
])
def test_is_camera_protocol(protocol, expected):
    assert wpd.is_camera_protocol(protocol) is expected


@pytest.mark.parametrize('protocol, expected', [
    ('MTP: 1.00', 100), ('PTP: 1.10', 110), ('PTP: 1.1', 110), (None, 0), ('MSC:', 0),
])
def test_protocol_version(protocol, expected):
    assert wpd.protocol_version(protocol) == expected


@pytest.mark.parametrize('guid, expected', [
    (EXIF, 0x3801),
    (PROPERTIES_ONLY, FORMAT_ASSOCIATION),
    (CANON_CR2, 0xB103),
    (wpd.WPD_OBJECT_FORMAT_UNSPECIFIED, 0x3000),
    (uuid.UUID('38010001-AE6C-4804-98BA-C57B46965FE7'), None),  # low 16 bits must be zero
    (wpd.WPD_CONTENT_TYPE_FOLDER, None),
    (None, None),
])
def test_ptp_format(guid, expected):
    assert wpd.ptp_format(guid) == expected


def test_ptp_date():
    assert wpd.ptp_date(ole_date(datetime(2024, 3, 15, 10, 15, 30))) == '20240315T101530'
    assert wpd.ptp_date(None) == ''
    assert wpd.ptp_date(float('nan')) == ''
    assert wpd.ptp_date(1e300) == ''


def test_int_keys_reuse_driver_numbers():
    assert wpd.int_keys(['o1A', 'o2B', 'o1A'], 'o') == {'o1A': 0x1A, 'o2B': 0x2B}
    assert wpd.int_keys(['s10001', 's20001'], 's') == {'s10001': 0x10001, 's20001': 0x20001}


@pytest.mark.parametrize('ids', [
    ['o1', 'DCIM'],  # an id outside the pattern
    ['o1', 'o01'],  # two ids for the same number
    ['o0', 'o5'],  # 0 is not a handle
    ['oFFFFFFFF', 'o5'],  # neither is ROOT
])
def test_int_keys_fall_back_to_numbering(ids):
    assert wpd.int_keys(ids, 'o') == {object_id: n for n, object_id in enumerate(ids, 1)}


def test_build_object_table_with_driver_ids():
    shot = ole_date(datetime(2025, 1, 2, 3, 4, 5))
    table = wpd.build_object_table([
        wpd.WpdObject('o1', None, 's10001', 'DCIM', True, PROPERTIES_ONLY),
        wpd.WpdObject('o2', 'o1', 's10001', '119CANON', True),
        wpd.WpdObject('o3', 'o2', 's10001', 'CRW_1964.CRW', False, None, 1234, shot),
        wpd.WpdObject('o4', 'o2', 's10001', 'IMG_1965.JPG', False, EXIF, 99),
    ])
    assert set(table) == {1, 2, 3, 4}
    dcim, folder, raw, jpeg = (table[k] for k in (1, 2, 3, 4))
    assert dcim.parent == ROOT and dcim.is_folder and dcim.storage_id == 0x10001
    assert folder.parent == 1 and folder.object_format == FORMAT_ASSOCIATION
    assert (raw.parent, raw.size, raw.object_format, raw.capture_date) == (2, 1234, 0x3000, '20250102T030405')
    assert jpeg.object_format == 0x3801 and not jpeg.is_folder
    paths = sorted(f'{table[o.parent].filename}/{o.filename}' for o in table.values() if not o.is_folder)
    assert paths == ['119CANON/CRW_1964.CRW', '119CANON/IMG_1965.JPG']


def test_build_object_table_with_other_ids():
    table = wpd.build_object_table([
        wpd.WpdObject('{A}', None, 'SID-1', '100CANON', True),
        wpd.WpdObject('{B}', '{A}', 'SID-1', 'IMG_0001.JPG', False, EXIF, 10),
    ])
    assert table[1].parent == ROOT and table[1].storage_id == 1
    assert table[2].parent == 1 and table[2].filename == 'IMG_0001.JPG'


def test_make_device_info():
    info = wpd.make_device_info('Canon.Inc', 'Canon EOS R50 V', '3-1.2.0', '0' * 32, 'MTP: 1.00',
                                [0x9116, 0x9114, 0x9115, 0x9116], '')
    assert info.vendor_extension_id == VENDOR_CANON
    assert info.operations == [0x9114, 0x9115, 0x9116]
    assert (info.manufacturer, info.model, info.device_version) == ('Canon.Inc', 'Canon EOS R50 V', '3-1.2.0')
    assert info.standard_version == 100
    other = wpd.make_device_info('Nikon Corporation', 'Z 6', '1.0', '', None, [])
    assert other.vendor_extension_id == 0 and other.operations == [] and other.standard_version == 0


def test_mtp_extension_keys_match_wpdmtpextensions_h():
    category = uuid.UUID('4D545058-1A2E-4106-A357-771E0819FC56')
    expected = {
        wpd.WPD_COMMAND_MTP_EXT_GET_SUPPORTED_VENDOR_OPCODES: 11,
        wpd.WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE: 12,
        wpd.WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITH_DATA_TO_READ: 13,
        wpd.WPD_COMMAND_MTP_EXT_READ_DATA: 15,
        wpd.WPD_COMMAND_MTP_EXT_END_DATA_TRANSFER: 17,
        wpd.WPD_COMMAND_MTP_EXT_GET_VENDOR_EXTENSION_DESCRIPTION: 18,
        wpd.WPD_PROPERTY_MTP_EXT_OPERATION_CODE: 1001,
        wpd.WPD_PROPERTY_MTP_EXT_OPERATION_PARAMS: 1002,
        wpd.WPD_PROPERTY_MTP_EXT_RESPONSE_CODE: 1003,
        wpd.WPD_PROPERTY_MTP_EXT_RESPONSE_PARAMS: 1004,
        wpd.WPD_PROPERTY_MTP_EXT_VENDOR_OPERATION_CODES: 1005,
        wpd.WPD_PROPERTY_MTP_EXT_TRANSFER_CONTEXT: 1006,
        wpd.WPD_PROPERTY_MTP_EXT_TRANSFER_TOTAL_DATA_SIZE: 1007,
        wpd.WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_TO_READ: 1008,
        wpd.WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_READ: 1009,
        wpd.WPD_PROPERTY_MTP_EXT_TRANSFER_DATA: 1012,
        wpd.WPD_PROPERTY_MTP_EXT_OPTIMAL_TRANSFER_BUFFER_SIZE: 1013,
        wpd.WPD_PROPERTY_MTP_EXT_VENDOR_EXTENSION_DESCRIPTION: 1014,
    }
    for key, pid in expected.items():
        assert key == (category, pid)


def test_common_and_client_keys():
    common = uuid.UUID('F0422A9C-5DC8-4440-B5BD-5DF28835658A')
    assert wpd.WPD_PROPERTY_COMMON_COMMAND_CATEGORY == (common, 1001)
    assert wpd.WPD_PROPERTY_COMMON_COMMAND_ID == (common, 1002)
    assert wpd.WPD_PROPERTY_COMMON_HRESULT == (common, 1003)
    client = uuid.UUID('204D9F0C-2292-4080-9F42-40664E70F859')
    assert wpd.WPD_CLIENT_DESIRED_ACCESS == (client, 9)
    device = uuid.UUID('26D4979A-E643-4626-9E2B-736DC0C92FDC')
    assert wpd.WPD_DEVICE_PROTOCOL == (device, 6)
    assert wpd.WPD_OBJECT_ORIGINAL_FILE_NAME == (uuid.UUID('EF6B490D-5CD8-437A-AFFC-DA8B60EE4A3C'), 12)


def test_class_and_interface_ids_are_guids():
    names = [n for n in dir(wpd) if n.startswith(('CLSID_', 'IID_'))]
    assert len(names) == 13
    for name in names:
        uuid.UUID(getattr(wpd, name))


def test_propertykey_layout():
    key = wpd.WPD_COMMAND_MTP_EXT_READ_DATA
    assert ctypes.sizeof(wpd.Guid) == 16 and ctypes.sizeof(wpd.PROPERTYKEY) == 20
    assert bytes(wpd.PROPERTYKEY.of(key)) == key.fmtid.bytes_le + struct.pack('<I', key.pid)


def test_propvariant_layout():
    pointer = ctypes.sizeof(ctypes.c_void_p)
    assert wpd.PROPVARIANT.u.offset == 8
    assert ctypes.sizeof(wpd.PROPVARIANT) == 8 + 2 * pointer  # 24 on 64-bit, 16 on 32-bit


def variant(vt, field=None, value=None):
    pv = wpd.PROPVARIANT()
    pv.vt = vt
    if field:
        setattr(pv.u, field, value)
    return pv


def test_variant_value():
    assert wpd.variant_value(variant(wpd.VT_UI4, 'ulVal', 0x9116)) == 0x9116
    assert wpd.variant_value(variant(wpd.VT_UI8, 'uhVal', 19252)) == 19252
    assert wpd.variant_value(variant(wpd.VT_ERROR, 'scode', -2147024891)) == 0x80070005
    assert wpd.variant_value(variant(wpd.VT_DATE, 'dblVal', 45366.5)) == 45366.5
    assert wpd.variant_value(variant(wpd.VT_BOOL, 'boolVal', -1)) is True
    text = ctypes.create_unicode_buffer('MTP: 1.00')
    assert wpd.variant_value(variant(wpd.VT_LPWSTR, 'ptr', ctypes.addressof(text))) == 'MTP: 1.00'
    raw = ctypes.create_string_buffer(wpd.WPD_CONTENT_TYPE_FOLDER.bytes_le, 16)
    assert wpd.variant_value(variant(wpd.VT_CLSID, 'ptr', ctypes.addressof(raw))) == wpd.WPD_CONTENT_TYPE_FOLDER
    assert wpd.variant_value(variant(13)) is None  # VT_UNKNOWN is not decoded


def reader(data: bytes, log: list[int]):
    position = 0

    def read(n: int) -> bytes:
        nonlocal position
        log.append(n)
        piece = data[position:position + n]
        position += len(piece)
        return piece

    return read


def test_read_chunks_reads_the_announced_size():
    data = bytes(range(256)) * 80  # 20480 bytes, about the first EOS GetEvent
    log: list[int] = []
    assert wpd.read_chunks(reader(data, log), len(data), 8192) == data
    assert log == [8192, 8192, 4096]


def test_read_chunks_unknown_size_stops_at_short_chunk():
    data = b'x' * 10000
    log: list[int] = []
    assert wpd.read_chunks(reader(data, log), 0xFFFFFFFF, 4096) == data
    assert log == [4096, 4096, 4096]


def test_read_chunks_stops_when_the_device_sends_less():
    log: list[int] = []
    assert wpd.read_chunks(reader(b'y' * 100, log), 1000, 4096) == b'y' * 100
    assert log == [1000, 900]


def test_read_chunks_default_chunk_and_limit():
    log: list[int] = []
    assert wpd.read_chunks(reader(b'z' * 10, log), 10, 0) == b'z' * 10
    assert log == [10]
    with pytest.raises(wpd.WpdError):
        wpd.read_chunks(lambda n: b'a' * n, 0xFFFFFFFF, 1024, limit=4096)


def test_hresult_helpers():
    class FakeComError(Exception):
        hresult = -2147024891  # E_ACCESSDENIED as a signed int

    class FakeWinError(OSError):
        winerror = -2147417850  # RPC_E_CHANGED_MODE

    assert wpd.hresult_of(FakeComError()) == wpd.E_ACCESSDENIED
    assert wpd.hresult_of(FakeWinError()) == wpd.RPC_E_CHANGED_MODE
    assert wpd.hresult_of(wpd.WpdError('x', wpd.HRESULT_ERROR_BUSY)) == 0x800700AA
    assert wpd.hresult_of(ValueError()) is None
    assert wpd.describe_hresult(-2147024891) == 'доступ запрещён (0x80070005)'
    assert wpd.describe_hresult(0x12345678) == 'ошибка 0x12345678'
    assert wpd.describe_hresult(None) == 'неизвестная ошибка'
    error = wpd.WpdError('камера отключилась', 0x8007048F)
    assert isinstance(error, OSError) and str(error) == 'камера отключилась'
