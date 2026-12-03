"""PTP over Windows Portable Devices (WPD): the camera keeps its standard Windows driver.

Vendor operations go through the MTP extension commands of the in-box MTP/PTP driver, device
information comes from WPD device properties and the file list from WPD content enumeration.
The few COM interfaces used are declared here by hand on top of comtypes (no GetModule, nothing
generated into comtypes.gen at run time), so a frozen PyInstaller build needs no extra modules.
comtypes is imported only when WPD is actually used: the module and its pure helpers import on
any OS.
"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Container, NamedTuple, Sequence

from . import __version__
from .devices import DeviceRef
from .ptp import (FORMAT_ASSOCIATION, OC_CLOSE_SESSION, OC_OPEN_SESSION, RC_OK, ROOT, VENDOR_CANON,
                  DeviceInfo, ObjectInfo, Response)

CLIENT_NAME = 'Camera Shot Counter'
MAX_OBJECTS = 50000  # list_objects() stops after this many objects
MAX_DATA = 64 * 1024 * 1024  # sanity limit for one data phase
DEFAULT_CHUNK = 256 * 1024  # READ_DATA chunk when the driver suggests none
MAX_CHUNK = 4 * 1024 * 1024
BUSY_RETRIES = 20  # the driver answers ERROR_BUSY while another program talks to the device
BUSY_DELAY = 0.1
FORMAT_UNDEFINED = 0x3000

READ_ONLY_NOTICE = ('Windows открыл камеру только для чтения (так настроен доступ к переносным '
                    'устройствам); команды камеры могут не сработать.')
NO_WPD_MESSAGE = ('в этой Windows нет компонента Windows Portable Devices '
                  '(например, выпуск N без Media Feature Pack)')


# ---- Identifiers -----------------------------------------------------------------------------
# GUIDs, PROPERTYKEY pids and Win32 constants are copied from the Windows 10 SDK (10.0.16299.0)
# headers, mirrored at
# https://github.com/tpn/winsdk-10/tree/9b69fd26ac0c7d0b83d378dba01080e93349c2ed/Include/10.0.16299.0
# The header (um/... or shared/...) is named above each group.

class PropKey(NamedTuple):
    """A WPD PROPERTYKEY (commands are PROPERTYKEYs too): format id + property id."""

    fmtid: uuid.UUID
    pid: int


# um/WpdMtpExtensions.h; the commands are documented at
# https://learn.microsoft.com/en-us/windows/win32/wpd_sdk/wpd-command-mtp-ext-execute-command-with-data-to-read
# and the sibling ...-without-data-phase, ...-read-data and ...-end-data-transfer pages.
WPD_CATEGORY_MTP_EXT_VENDOR_OPERATIONS = uuid.UUID('4D545058-1A2E-4106-A357-771E0819FC56')
_MTP_EXT = WPD_CATEGORY_MTP_EXT_VENDOR_OPERATIONS
WPD_COMMAND_MTP_EXT_GET_SUPPORTED_VENDOR_OPCODES = PropKey(_MTP_EXT, 11)
WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE = PropKey(_MTP_EXT, 12)
WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITH_DATA_TO_READ = PropKey(_MTP_EXT, 13)
WPD_COMMAND_MTP_EXT_READ_DATA = PropKey(_MTP_EXT, 15)
WPD_COMMAND_MTP_EXT_END_DATA_TRANSFER = PropKey(_MTP_EXT, 17)
WPD_COMMAND_MTP_EXT_GET_VENDOR_EXTENSION_DESCRIPTION = PropKey(_MTP_EXT, 18)
WPD_PROPERTY_MTP_EXT_OPERATION_CODE = PropKey(_MTP_EXT, 1001)  # VT_UI4
WPD_PROPERTY_MTP_EXT_OPERATION_PARAMS = PropKey(_MTP_EXT, 1002)  # collection of VT_UI4
WPD_PROPERTY_MTP_EXT_RESPONSE_CODE = PropKey(_MTP_EXT, 1003)  # VT_UI4
WPD_PROPERTY_MTP_EXT_RESPONSE_PARAMS = PropKey(_MTP_EXT, 1004)  # collection of VT_UI4
WPD_PROPERTY_MTP_EXT_VENDOR_OPERATION_CODES = PropKey(_MTP_EXT, 1005)  # collection of VT_UI4
WPD_PROPERTY_MTP_EXT_TRANSFER_CONTEXT = PropKey(_MTP_EXT, 1006)  # VT_LPWSTR
WPD_PROPERTY_MTP_EXT_TRANSFER_TOTAL_DATA_SIZE = PropKey(_MTP_EXT, 1007)  # VT_UI8
WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_TO_READ = PropKey(_MTP_EXT, 1008)  # VT_UI4
WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_READ = PropKey(_MTP_EXT, 1009)  # VT_UI4
WPD_PROPERTY_MTP_EXT_TRANSFER_DATA = PropKey(_MTP_EXT, 1012)  # VT_VECTOR | VT_UI1
WPD_PROPERTY_MTP_EXT_OPTIMAL_TRANSFER_BUFFER_SIZE = PropKey(_MTP_EXT, 1013)  # VT_UI4
WPD_PROPERTY_MTP_EXT_VENDOR_EXTENSION_DESCRIPTION = PropKey(_MTP_EXT, 1014)  # VT_LPWSTR

# um/PortableDevice.h: parameters common to all commands (WPD_CATEGORY_COMMON).
WPD_CATEGORY_COMMON = uuid.UUID('F0422A9C-5DC8-4440-B5BD-5DF28835658A')
WPD_PROPERTY_COMMON_COMMAND_CATEGORY = PropKey(WPD_CATEGORY_COMMON, 1001)  # VT_CLSID
WPD_PROPERTY_COMMON_COMMAND_ID = PropKey(WPD_CATEGORY_COMMON, 1002)  # VT_UI4
WPD_PROPERTY_COMMON_HRESULT = PropKey(WPD_CATEGORY_COMMON, 1003)  # VT_ERROR
WPD_PROPERTY_COMMON_DRIVER_ERROR_CODE = PropKey(WPD_CATEGORY_COMMON, 1004)  # VT_UI4

# um/PortableDevice.h: WPD_API_OPTIONS_V1 and WPD_CLIENT_INFORMATION_PROPERTIES_V1.
WPD_API_OPTION_IOCTL_ACCESS = PropKey(uuid.UUID('10E54A3E-052D-4777-A13C-DE7614BE2BC4'), 3)  # VT_UI4
_CLIENT = uuid.UUID('204D9F0C-2292-4080-9F42-40664E70F859')
WPD_CLIENT_NAME = PropKey(_CLIENT, 2)  # VT_LPWSTR
WPD_CLIENT_MAJOR_VERSION = PropKey(_CLIENT, 3)  # VT_UI4
WPD_CLIENT_MINOR_VERSION = PropKey(_CLIENT, 4)  # VT_UI4
WPD_CLIENT_REVISION = PropKey(_CLIENT, 5)  # VT_UI4
WPD_CLIENT_SECURITY_QUALITY_OF_SERVICE = PropKey(_CLIENT, 8)  # VT_UI4
WPD_CLIENT_DESIRED_ACCESS = PropKey(_CLIENT, 9)  # VT_UI4

# um/PortableDevice.h: WPD_DEVICE_OBJECT_ID and WPD_DEVICE_PROPERTIES_V1.
WPD_DEVICE_OBJECT_ID = 'DEVICE'
_DEVICE = uuid.UUID('26D4979A-E643-4626-9E2B-736DC0C92FDC')
WPD_DEVICE_FIRMWARE_VERSION = PropKey(_DEVICE, 3)  # VT_LPWSTR
WPD_DEVICE_PROTOCOL = PropKey(_DEVICE, 6)  # VT_LPWSTR, e.g. "MTP: 1.00"
WPD_DEVICE_MANUFACTURER = PropKey(_DEVICE, 7)  # VT_LPWSTR
WPD_DEVICE_MODEL = PropKey(_DEVICE, 8)  # VT_LPWSTR
WPD_DEVICE_SERIAL_NUMBER = PropKey(_DEVICE, 9)  # VT_LPWSTR

# um/PortableDevice.h: WPD_OBJECT_PROPERTIES_V1, WPD_FUNCTIONAL_OBJECT_PROPERTIES_V1, content
# types, functional categories and formats.
_OBJECT = uuid.UUID('EF6B490D-5CD8-437A-AFFC-DA8B60EE4A3C')
WPD_OBJECT_NAME = PropKey(_OBJECT, 4)  # VT_LPWSTR
WPD_OBJECT_FORMAT = PropKey(_OBJECT, 6)  # VT_CLSID
WPD_OBJECT_CONTENT_TYPE = PropKey(_OBJECT, 7)  # VT_CLSID
WPD_OBJECT_SIZE = PropKey(_OBJECT, 11)  # VT_UI8
WPD_OBJECT_ORIGINAL_FILE_NAME = PropKey(_OBJECT, 12)  # VT_LPWSTR
WPD_OBJECT_DATE_CREATED = PropKey(_OBJECT, 18)  # VT_DATE
WPD_OBJECT_DATE_MODIFIED = PropKey(_OBJECT, 19)  # VT_DATE
WPD_FUNCTIONAL_OBJECT_CATEGORY = PropKey(uuid.UUID('8F052D93-ABCA-4FC5-A5AC-B01DF4DBE598'), 2)  # VT_CLSID
WPD_CONTENT_TYPE_FUNCTIONAL_OBJECT = uuid.UUID('99ED0160-17FF-4C44-9D98-1D7A6F941921')
WPD_CONTENT_TYPE_FOLDER = uuid.UUID('27E2E392-A111-48E0-AB0C-E17705A05F85')
WPD_FUNCTIONAL_CATEGORY_STORAGE = uuid.UUID('23F05BBC-15DE-4C2A-A55B-A9AF5CE412EF')
WPD_OBJECT_FORMAT_UNSPECIFIED = uuid.UUID('30000000-AE6C-4804-98BA-C57B46965FE7')

# um/PortableDeviceApi.h and um/PortableDeviceTypes.h: coclasses and interfaces.
CLSID_PortableDeviceManager = '{0AF10CEC-2ECD-4B92-9581-34F6AE0637F3}'
CLSID_PortableDeviceFTM = '{F7C0039A-4762-488A-B4B3-760EF9A1BA9B}'  # IPortableDevice + free-threaded marshaler
CLSID_PortableDeviceValues = '{0C15D503-D017-47CE-9016-7B3F978721CC}'
CLSID_PortableDeviceKeyCollection = '{DE2D022D-2480-43BE-97F0-D1FA2CF98F4F}'
CLSID_PortableDevicePropVariantCollection = '{08A99E2F-6D6D-4B80-AF5A-BAF2BCBE4CB9}'
IID_IPortableDeviceManager = '{A1567595-4C2F-4574-A6FA-ECEF917B9A40}'
IID_IPortableDevice = '{625E2DF8-6392-4CF0-9AD1-3CFA5F17775C}'
IID_IPortableDeviceContent = '{6A96ED84-7C73-4480-9938-BF5AF477D426}'
IID_IPortableDeviceProperties = '{7F6D695C-03DF-4439-A809-59266BEEE3A6}'
IID_IEnumPortableDeviceObjectIDs = '{10ECE955-CF41-4728-BFA0-41EEDF1BBF19}'
IID_IPortableDeviceValues = '{6848F6F2-3155-4F86-B6F5-263EEEAB3143}'
IID_IPortableDeviceKeyCollection = '{DADA2357-E0AD-492E-98DB-DD61C53BA353}'
IID_IPortableDevicePropVariantCollection = '{89B2E422-4F1B-4316-BCEF-A44AFEA83EB3}'

# um/WinNT.h (GENERIC_READ), um/WinBase.h (SECURITY_IMPERSONATION = SecurityImpersonation << 16),
# um/winioctl.h (FILE_READ_ACCESS); COINIT_* as defined in comtypes/__init__.py.
GENERIC_READ = 0x80000000
SECURITY_IMPERSONATION = 2 << 16
FILE_READ_ACCESS = 0x0001
COINIT_MULTITHREADED = 0x0
COINIT_APARTMENTTHREADED = 0x2

# shared/WTypes.h: VARTYPEs.
VT_I2, VT_I4, VT_R8, VT_DATE, VT_ERROR, VT_BOOL = 2, 3, 5, 7, 10, 11
VT_I1, VT_UI1, VT_UI2, VT_UI4, VT_I8, VT_UI8, VT_INT, VT_UINT = 16, 17, 18, 19, 20, 21, 22, 23
VT_LPWSTR, VT_CLSID = 31, 72


def _win32(code: int) -> int:
    """HRESULT_FROM_WIN32 for a Win32 error code."""
    return 0x80070000 | code


# shared/winerror.h; E_WPD_* from um/PortableDevice.h.
E_NOTIMPL = 0x80004001
E_FAIL = 0x80004005
E_ACCESSDENIED = 0x80070005
E_INVALIDARG = 0x80070057
RPC_E_CHANGED_MODE = 0x80010106
REGDB_E_CLASSNOTREG = 0x80040154
E_WPD_DEVICE_NOT_OPEN = 0x802A0002
E_WPD_DEVICE_IS_HUNG = 0x802A0006
HRESULT_ERROR_BUSY = _win32(170)

_HRESULT_TEXT = {
    E_NOTIMPL: 'драйвер не поддерживает эту команду',
    E_FAIL: 'сбой',
    E_ACCESSDENIED: 'доступ запрещён',
    E_INVALIDARG: 'драйвер отклонил параметры',
    REGDB_E_CLASSNOTREG: 'в Windows нет компонента Windows Portable Devices',
    E_WPD_DEVICE_NOT_OPEN: 'соединение с устройством не открыто',
    E_WPD_DEVICE_IS_HUNG: 'устройство зависло',
    HRESULT_ERROR_BUSY: 'устройство занято',
    _win32(31): 'устройство не отвечает',  # ERROR_GEN_FAILURE
    _win32(50): 'операция не поддерживается',  # ERROR_NOT_SUPPORTED
    _win32(121): 'истекло время ожидания',  # ERROR_SEM_TIMEOUT
    _win32(1167): 'устройство отключено',  # ERROR_DEVICE_NOT_CONNECTED
    _win32(1168): 'не найдено',  # ERROR_NOT_FOUND
    _win32(1223): 'операция отменена',  # ERROR_CANCELLED
    _win32(1460): 'истекло время ожидания',  # ERROR_TIMEOUT
}


# ---- C structures (plain ctypes, no COM) -----------------------------------------------------

class Guid(ctypes.Structure):
    """A GUID as laid out in memory."""

    _fields_ = [('Data1', ctypes.c_uint32), ('Data2', ctypes.c_uint16), ('Data3', ctypes.c_uint16),
                ('Data4', ctypes.c_uint8 * 8)]

    @classmethod
    def of(cls, value: uuid.UUID) -> Guid:
        return cls.from_buffer_copy(value.bytes_le)


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [('fmtid', Guid), ('pid', ctypes.c_uint32)]

    @classmethod
    def of(cls, key: PropKey) -> PROPERTYKEY:
        return cls(Guid.of(key.fmtid), key.pid)


class _CountedArray(ctypes.Structure):
    """CAUB, BLOB and similar {ULONG count; pointer}: the widest members of the PROPVARIANT union."""

    _fields_ = [('cElems', ctypes.c_uint32), ('pElems', ctypes.c_void_p)]


class _PropVariantValue(ctypes.Union):
    _fields_ = [('cVal', ctypes.c_int8), ('bVal', ctypes.c_uint8), ('iVal', ctypes.c_int16),
                ('uiVal', ctypes.c_uint16), ('lVal', ctypes.c_int32), ('ulVal', ctypes.c_uint32),
                ('hVal', ctypes.c_int64), ('uhVal', ctypes.c_uint64), ('dblVal', ctypes.c_double),
                ('boolVal', ctypes.c_int16), ('scode', ctypes.c_int32), ('ptr', ctypes.c_void_p),
                ('ca', _CountedArray)]


class PROPVARIANT(ctypes.Structure):
    """PROPVARIANT from um/PropIdlBase.h: 24 bytes on 64-bit Windows, 16 on 32-bit."""

    _fields_ = [('vt', ctypes.c_uint16), ('wReserved1', ctypes.c_uint16),
                ('wReserved2', ctypes.c_uint16), ('wReserved3', ctypes.c_uint16),
                ('u', _PropVariantValue)]


_INTEGER_FIELDS = {VT_I1: 'cVal', VT_UI1: 'bVal', VT_I2: 'iVal', VT_UI2: 'uiVal', VT_I4: 'lVal',
                   VT_UI4: 'ulVal', VT_INT: 'lVal', VT_UINT: 'ulVal', VT_I8: 'hVal', VT_UI8: 'uhVal'}
INTEGER_TYPES = frozenset(_INTEGER_FIELDS)


def variant_value(pv: PROPVARIANT) -> object:
    """Python value of a PROPVARIANT of the types WPD returns here; None for any other type."""
    vt = pv.vt
    if vt in _INTEGER_FIELDS:
        return getattr(pv.u, _INTEGER_FIELDS[vt])
    if vt == VT_ERROR:
        return pv.u.scode & 0xFFFFFFFF
    if vt == VT_LPWSTR:
        return ctypes.wstring_at(pv.u.ptr) if pv.u.ptr else ''
    if vt == VT_CLSID:
        return uuid.UUID(bytes_le=ctypes.string_at(pv.u.ptr, 16)) if pv.u.ptr else None
    if vt in (VT_DATE, VT_R8):
        return pv.u.dblVal
    if vt == VT_BOOL:
        return pv.u.boolVal != 0
    return None


# ---- Pure helpers -----------------------------------------------------------------------------

class WpdError(OSError):
    """Windows Portable Devices reported an error; hresult holds the HRESULT when there is one."""

    def __init__(self, message: str, hresult: int | None = None):
        super().__init__(message)
        self.hresult = hresult


def hresult_of(error: BaseException) -> int | None:
    """HRESULT of a COMError or WpdError (.hresult) or of a ctypes HRESULT OSError (.winerror)."""
    for name in ('hresult', 'winerror'):
        code = getattr(error, name, None)
        if isinstance(code, int):
            return code & 0xFFFFFFFF
    return None


def describe_hresult(hresult: int | None) -> str:
    if hresult is None:
        return 'неизвестная ошибка'
    hresult &= 0xFFFFFFFF
    text = _HRESULT_TEXT.get(hresult)
    return f'{text} (0x{hresult:08X})' if text else f'ошибка 0x{hresult:08X}'


_VID_PID = re.compile(r'vid_([0-9a-f]{4})&pid_([0-9a-f]{4})', re.IGNORECASE)


def parse_vid_pid(pnp_id: str) -> tuple[int | None, int | None]:
    r"""USB vendor/product id from a PnP id like \\?\usb#vid_04a9&pid_32f8#..., else (None, None)."""
    match = _VID_PID.search(pnp_id)
    if match is None:
        return None, None
    return int(match.group(1), 16), int(match.group(2), 16)


def is_camera_protocol(protocol: str | None) -> bool:
    """True for WPD_DEVICE_PROTOCOL "PTP: ..." / "MTP: ..."; a protocol that could not be read counts too."""
    if not protocol or not protocol.strip():
        return True
    return protocol.strip().upper().startswith(('PTP', 'MTP'))


def protocol_version(protocol: str | None) -> int:
    """"MTP: 1.00" -> 100, the form of the StandardVersion field of a PTP DeviceInfo; 0 if unknown."""
    match = re.search(r'(\d+)\.(\d{1,2})', protocol or '')
    if match is None:
        return 0
    return int(match.group(1)) * 100 + int(match.group(2).ljust(2, '0'))


def ptp_format(format_guid: uuid.UUID | None) -> int | None:
    """PTP/MTP format code inside a WPD format GUID, or None if the GUID is not of that kind.

    WPD format GUIDs are {XXXX0000-AE6C-4804-98BA-C57B46965FE7} with the 16-bit PTP format code
    on top: WPD_OBJECT_FORMAT_PROPERTIES_ONLY is {30010000-...} (association, 0x3001) and
    WPD_OBJECT_FORMAT_EXIF is {38010000-...} (um/PortableDevice.h); vendor formats are built the
    same way (um/WpdMtpExtensions.h: 0xB001 "will be reported as {B0010000-AE6C-4804-98BA-...}").
    """
    if format_guid is None or format_guid.fields[1:] != WPD_OBJECT_FORMAT_UNSPECIFIED.fields[1:]:
        return None
    if format_guid.time_low & 0xFFFF:
        return None
    return format_guid.time_low >> 16


_OLE_EPOCH = datetime(1899, 12, 30)


def ptp_date(ole_date: float | None) -> str:
    """PTP DateTime string ("YYYYMMDDThhmmss") for a VT_DATE value; '' if there is none."""
    if ole_date is None:
        return ''
    try:
        moment = _OLE_EPOCH + timedelta(seconds=round(ole_date * 86400))
    except (OverflowError, ValueError):
        return ''
    return moment.strftime('%Y%m%dT%H%M%S')


def int_keys(ids: Sequence[str], prefix: str) -> dict[str, int]:
    """Integer keys for WPD object ids, which are strings.

    The Microsoft MTP driver names storages "s" + the PTP storage id in hex: the WPD team says the
    storage id "can be obtained by removing the prefix for the WPD object ID for the storage"
    (https://learn.microsoft.com/en-us/archive/blogs/dimeby8/sending-mtp-commands-through-wpd-part-1-without-a-data-phase).
    When every id is prefix + hex number, those PTP numbers are reused; otherwise the ids are
    numbered 1, 2, 3... in order, which links parents just as well.
    """
    # UNVERIFIED: objects being named "o" + PTP object handle is observed driver behaviour, not
    # documented; the fallback numbering keeps parent links correct either way.
    unique = list(dict.fromkeys(ids))
    pattern = re.compile(re.escape(prefix) + r'([0-9A-Fa-f]{1,8})')
    keys: dict[str, int] = {}
    used: set[int] = set()
    for object_id in unique:
        match = pattern.fullmatch(object_id)
        number = int(match.group(1), 16) if match else 0
        if number in (0, ROOT) or number in used:
            return {object_id: n for n, object_id in enumerate(unique, 1)}
        keys[object_id] = number
        used.add(number)
    return keys


@dataclass
class WpdObject:
    """One object found while walking a device's content (plain data, no COM)."""

    object_id: str
    parent_id: str | None  # None: the object sits in the root of its storage
    storage_id: str
    name: str
    is_folder: bool
    format_guid: uuid.UUID | None = None
    size: int = 0
    date: float | None = None  # VT_DATE


def build_object_table(objects: Sequence[WpdObject]) -> dict[int, ObjectInfo]:
    """PTP-style object table: integer keys, parent = the parent's key, ROOT in a storage root."""
    keys = int_keys([o.object_id for o in objects], 'o')
    storages = int_keys([o.storage_id for o in objects], 's')
    table: dict[int, ObjectInfo] = {}
    for o in objects:
        object_format = FORMAT_ASSOCIATION if o.is_folder else (ptp_format(o.format_guid) or FORMAT_UNDEFINED)
        table[keys[o.object_id]] = ObjectInfo(storages[o.storage_id], object_format, o.size,
                                              keys.get(o.parent_id, ROOT), o.name, ptp_date(o.date))
    return table


def make_device_info(manufacturer: str, model: str, firmware: str, serial: str, protocol: str | None,
                     vendor_opcodes: Sequence[int], vendor_description: str = '') -> DeviceInfo:
    """DeviceInfo from WPD device properties; operations are the vendor opcodes the driver reports."""
    canon = manufacturer.strip().lower().startswith('canon')
    return DeviceInfo(standard_version=protocol_version(protocol),
                      vendor_extension_id=VENDOR_CANON if canon else 0,
                      vendor_extension_desc=vendor_description,
                      operations=sorted(set(vendor_opcodes)),
                      manufacturer=manufacturer, model=model, device_version=firmware,
                      serial_number=serial)


def read_chunks(read: Callable[[int], bytes], total: int, chunk: int, limit: int = MAX_DATA) -> bytes:
    """Collect a data phase through read(n) calls (n > 0), one per WPD_COMMAND_MTP_EXT_READ_DATA.

    total is WPD_PROPERTY_MTP_EXT_TRANSFER_TOTAL_DATA_SIZE: everything announced must be read,
    or the device goes out of sync with the driver (WPD team blog, part 3). 0xFFFFFFFF means an
    unknown size: then reading stops at the first short chunk, as the command's docs say.
    """
    unknown = total >= 0xFFFFFFFF
    chunk = max(1, min(chunk or DEFAULT_CHUNK, MAX_CHUNK))
    parts: list[bytes] = []
    received = 0
    while unknown or received < total:
        want = chunk if unknown else min(chunk, total - received)
        if received + want > limit:
            raise WpdError(f'камера прислала больше {limit} байт данных')
        piece = read(want)
        parts.append(piece)
        received += len(piece)
        if not piece or (unknown and len(piece) < want):
            break
    return b''.join(parts)


# ---- COM ----------------------------------------------------------------------------------------
# Threading: the GUI calls this module from worker threads. Every entry point goes through
# _com(), which initializes COM once per calling thread. Microsoft's WpdApiSample uses
# COINIT_MULTITHREADED (https://github.com/microsoft/Windows-classic-samples/blob/434f6002bdf9cf9829406c3ff2b33387982d6168/Samples/PortableDeviceCOM/cpp/WpdApiSample.cpp);
# a thread that already is a single-threaded apartment (RPC_E_CHANGED_MODE) works as well,
# because the device is created with CLSID_PortableDeviceFTM, which aggregates the free-threaded
# marshaler and can be called from any thread ("Applications that live in Single Threaded
# Apartments should use CLSID_PortableDeviceFTM": IPortableDevice::Open docs). Every other COM
# object is created and released inside one call.
#
# Frozen builds: only the core comtypes package is used (imported lazily, which PyInstaller's
# analysis still sees). comtypes.client.GetModule is avoided on purpose: importing comtypes.client
# already creates a cache directory (%TEMP%\comtypes_cache\<exe>-<ver> when frozen), GetModule
# writes generated wrappers there and imports them at run time, the generated code imports
# comtypes.stream/persist/typeinfo/automation by name (hence the hiddenimports in
# pyinstaller-hooks-contrib's hook-comtypes.client.py), and the WPD type libraries describe
# several methods wrongly anyway (GetCount takes an [in] pointer, PROPVARIANT becomes
# tag_inner_PROPVARIANT, LPWSTR arrays lose their size).

_thread_state = threading.local()
_import_lock = threading.Lock()
_api: _Api | None = None


def _import_comtypes():
    """Import comtypes, whose first import calls CoInitializeEx(sys.coinit_flags) in this thread.

    comtypes defaults to a single-threaded apartment and fails to import with RPC_E_CHANGED_MODE
    if the thread already lives in the other kind; ask for the MTA first, then the STA.
    """
    with _import_lock:
        if 'comtypes' in sys.modules:
            return sys.modules['comtypes']
        if hasattr(sys, 'coinit_flags'):  # the application chose an apartment itself
            import comtypes
            return comtypes
        try:
            for flags in (COINIT_MULTITHREADED, COINIT_APARTMENTTHREADED):
                sys.coinit_flags = flags
                try:
                    import comtypes
                    return comtypes
                except OSError as e:
                    if hresult_of(e) != RPC_E_CHANGED_MODE or flags == COINIT_APARTMENTTHREADED:
                        raise
        finally:
            del sys.coinit_flags
    raise AssertionError('unreachable')


def _com():
    """comtypes, with COM initialized for the calling thread."""
    comtypes = _import_comtypes()
    if not getattr(_thread_state, 'com_ready', False):
        try:
            comtypes.CoInitializeEx(COINIT_MULTITHREADED)
        except OSError as e:
            if hresult_of(e) != RPC_E_CHANGED_MODE:
                raise  # RPC_E_CHANGED_MODE: an STA thread, fine thanks to CLSID_PortableDeviceFTM
        _thread_state.com_ready = True
    return comtypes


def _wpd() -> _Api:
    comtypes = _com()
    global _api
    with _import_lock:
        if _api is None:
            _api = _Api(comtypes)
    return _api


class _Api:
    """comtypes declarations of the WPD interfaces used here, plus small helpers around them.

    Method order is the vtable order of um/PortableDeviceApi.h and um/PortableDeviceTypes.h; an
    interface lists its methods only up to the last one this module calls.
    """

    def __init__(self, comtypes):
        from ctypes import (POINTER, c_float, c_int32, c_int64, c_ubyte, c_uint32, c_uint64, c_void_p,
                            c_wchar, c_wchar_p)

        from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

        def methods(*specs):
            return [COMMETHOD([], HRESULT, name, *[([flag], kind, f'arg{i}') for i, (flag, kind) in enumerate(args)])
                    for name, *args in specs]

        class IPortableDeviceValues(IUnknown):
            _iid_ = GUID(IID_IPortableDeviceValues)

        class IPortableDeviceKeyCollection(IUnknown):
            _iid_ = GUID(IID_IPortableDeviceKeyCollection)

        class IPortableDevicePropVariantCollection(IUnknown):
            _iid_ = GUID(IID_IPortableDevicePropVariantCollection)

        class IEnumPortableDeviceObjectIDs(IUnknown):
            _iid_ = GUID(IID_IEnumPortableDeviceObjectIDs)

        class IPortableDeviceProperties(IUnknown):
            _iid_ = GUID(IID_IPortableDeviceProperties)

        class IPortableDeviceContent(IUnknown):
            _iid_ = GUID(IID_IPortableDeviceContent)

        class IPortableDevice(IUnknown):
            _iid_ = GUID(IID_IPortableDevice)

        class IPortableDeviceManager(IUnknown):
            _iid_ = GUID(IID_IPortableDeviceManager)

        IN, OUT = 'in', 'out'
        key = POINTER(PROPERTYKEY)
        variant = POINTER(PROPVARIANT)
        values = POINTER(IPortableDeviceValues)
        keys = POINTER(IPortableDeviceKeyCollection)
        variants = POINTER(IPortableDevicePropVariantCollection)
        IPortableDeviceValues._methods_ = methods(
            ('GetCount', (OUT, POINTER(c_uint32))),
            ('GetAt', (IN, c_uint32), (IN, key), (IN, variant)),
            ('SetValue', (IN, key), (IN, variant)),
            ('GetValue', (IN, key), (IN, variant)),  # [out] PROPVARIANT*, filled in place
            ('SetStringValue', (IN, key), (IN, c_wchar_p)),
            ('GetStringValue', (IN, key), (OUT, POINTER(c_void_p))),
            ('SetUnsignedIntegerValue', (IN, key), (IN, c_uint32)),
            ('GetUnsignedIntegerValue', (IN, key), (OUT, POINTER(c_uint32))),
            ('SetSignedIntegerValue', (IN, key), (IN, c_int32)),
            ('GetSignedIntegerValue', (IN, key), (OUT, POINTER(c_int32))),
            ('SetUnsignedLargeIntegerValue', (IN, key), (IN, c_uint64)),
            ('GetUnsignedLargeIntegerValue', (IN, key), (OUT, POINTER(c_uint64))),
            ('SetSignedLargeIntegerValue', (IN, key), (IN, c_int64)),
            ('GetSignedLargeIntegerValue', (IN, key), (OUT, POINTER(c_int64))),
            ('SetFloatValue', (IN, key), (IN, c_float)),
            ('GetFloatValue', (IN, key), (OUT, POINTER(c_float))),
            ('SetErrorValue', (IN, key), (IN, c_int32)),
            ('GetErrorValue', (IN, key), (OUT, POINTER(c_int32))),
            ('SetKeyValue', (IN, key), (IN, key)),
            ('GetKeyValue', (IN, key), (IN, key)),
            ('SetBoolValue', (IN, key), (IN, c_int32)),
            ('GetBoolValue', (IN, key), (OUT, POINTER(c_int32))),
            ('SetIUnknownValue', (IN, key), (IN, POINTER(IUnknown))),
            ('GetIUnknownValue', (IN, key), (OUT, POINTER(POINTER(IUnknown)))),
            ('SetGuidValue', (IN, key), (IN, POINTER(Guid))),
            ('GetGuidValue', (IN, key), (IN, POINTER(Guid))),
            ('SetBufferValue', (IN, key), (IN, POINTER(c_ubyte)), (IN, c_uint32)),
            ('GetBufferValue', (IN, key), (OUT, POINTER(c_void_p)), (OUT, POINTER(c_uint32))),
            ('SetIPortableDeviceValuesValue', (IN, key), (IN, values)),
            ('GetIPortableDeviceValuesValue', (IN, key), (OUT, POINTER(values))),
            ('SetIPortableDevicePropVariantCollectionValue', (IN, key), (IN, variants)),
            ('GetIPortableDevicePropVariantCollectionValue', (IN, key), (OUT, POINTER(variants))),
        )
        IPortableDeviceKeyCollection._methods_ = methods(
            ('GetCount', (OUT, POINTER(c_uint32))),
            ('GetAt', (IN, c_uint32), (IN, key)),
            ('Add', (IN, key)),
        )
        IPortableDevicePropVariantCollection._methods_ = methods(
            ('GetCount', (OUT, POINTER(c_uint32))),
            ('GetAt', (IN, c_uint32), (IN, variant)),
            ('Add', (IN, variant)),
        )
        IEnumPortableDeviceObjectIDs._methods_ = methods(
            ('Next', (IN, c_uint32), (IN, POINTER(c_void_p)), (IN, POINTER(c_uint32))),
        )
        IPortableDeviceProperties._methods_ = methods(
            ('GetSupportedProperties', (IN, c_wchar_p), (OUT, POINTER(keys))),
            ('GetPropertyAttributes', (IN, c_wchar_p), (IN, key), (OUT, POINTER(values))),
            ('GetValues', (IN, c_wchar_p), (IN, keys), (OUT, POINTER(values))),
        )
        IPortableDeviceContent._methods_ = methods(
            ('EnumObjects', (IN, c_uint32), (IN, c_wchar_p), (IN, values),
             (OUT, POINTER(POINTER(IEnumPortableDeviceObjectIDs)))),
            ('Properties', (OUT, POINTER(POINTER(IPortableDeviceProperties)))),
        )
        IPortableDevice._methods_ = methods(
            ('Open', (IN, c_wchar_p), (IN, values)),
            ('SendCommand', (IN, c_uint32), (IN, values), (OUT, POINTER(values))),
            ('Content', (OUT, POINTER(POINTER(IPortableDeviceContent)))),
            ('Capabilities', (OUT, POINTER(POINTER(IUnknown)))),  # IPortableDeviceCapabilities, unused
            ('Cancel',),
            ('Close',),
        )
        IPortableDeviceManager._methods_ = methods(
            ('GetDevices', (IN, POINTER(c_void_p)), (IN, POINTER(c_uint32))),
            ('RefreshDeviceList',),
            ('GetDeviceFriendlyName', (IN, c_wchar_p), (IN, POINTER(c_wchar)), (IN, POINTER(c_uint32))),
            ('GetDeviceDescription', (IN, c_wchar_p), (IN, POINTER(c_wchar)), (IN, POINTER(c_uint32))),
        )

        self.comtypes = comtypes
        self.COMError = comtypes.COMError
        self.IPortableDeviceManager = IPortableDeviceManager
        self.IPortableDevice = IPortableDevice
        self.IPortableDeviceValues = IPortableDeviceValues
        self.IPortableDeviceKeyCollection = IPortableDeviceKeyCollection
        self.IPortableDevicePropVariantCollection = IPortableDevicePropVariantCollection
        ole32 = ctypes.WinDLL('ole32')  # own instance: these argtypes do not leak into comtypes
        self.CoTaskMemFree = ole32.CoTaskMemFree
        self.CoTaskMemFree.argtypes = [c_void_p]
        self.CoTaskMemFree.restype = None
        self.PropVariantClear = ole32.PropVariantClear
        self.PropVariantClear.argtypes = [variant]
        self.PropVariantClear.restype = ctypes.c_long

    def create(self, clsid: str, interface):
        try:
            return self.comtypes.CoCreateInstance(self.comtypes.GUID(clsid), interface=interface,
                                                  clsctx=self.comtypes.CLSCTX_INPROC_SERVER)
        except (OSError, self.COMError) as e:
            hr = hresult_of(e)
            if hr == REGDB_E_CLASSNOTREG:
                raise WpdError(NO_WPD_MESSAGE, hr) from e
            raise WpdError(f'не удалось создать объект Windows Portable Devices: {describe_hresult(hr)}', hr) from e

    def values(self):
        return self.create(CLSID_PortableDeviceValues, self.IPortableDeviceValues)

    def keys(self, wanted: Sequence[PropKey]):
        collection = self.create(CLSID_PortableDeviceKeyCollection, self.IPortableDeviceKeyCollection)
        for k in wanted:
            collection.Add(PROPERTYKEY.of(k))
        return collection

    def uint_collection(self, numbers: Sequence[int]):
        collection = self.create(CLSID_PortableDevicePropVariantCollection, self.IPortableDevicePropVariantCollection)
        for number in numbers:
            pv = PROPVARIANT()
            pv.vt = VT_UI4
            pv.u.ulVal = number & 0xFFFFFFFF
            collection.Add(ctypes.byref(pv))  # Add copies the value
        return collection

    def get(self, values, key: PropKey, kinds: Container[int]):
        """Value stored under key if its VARTYPE is one of kinds, else None.

        Read through a PROPVARIANT because the typed getters do not convert (DISP_E_TYPEMISMATCH):
        e.g. TRANSFER_TOTAL_DATA_SIZE is VT_UI8 per the header, yet both samples read it as VT_UI4.
        """
        pv = PROPVARIANT()
        try:
            values.GetValue(PROPERTYKEY.of(key), ctypes.byref(pv))
        except self.COMError:
            return None  # HRESULT_FROM_WIN32(ERROR_NOT_FOUND)
        try:
            return variant_value(pv) if pv.vt in kinds else None
        finally:
            self.PropVariantClear(ctypes.byref(pv))

    def uints(self, values, key: PropKey) -> list[int]:
        """Numbers of an IPortableDevicePropVariantCollection stored under key."""
        try:
            collection = values.GetIPortableDevicePropVariantCollectionValue(PROPERTYKEY.of(key))
        except self.COMError:
            return []
        numbers = []
        for index in range(collection.GetCount() if collection else 0):
            pv = PROPVARIANT()
            collection.GetAt(index, ctypes.byref(pv))
            try:
                if pv.vt in INTEGER_TYPES:
                    numbers.append(variant_value(pv) & 0xFFFFFFFF)
            finally:
                self.PropVariantClear(ctypes.byref(pv))
        return numbers

    def take_string(self, address: int | None) -> str:
        """Read a CoTaskMemAlloc'ed wide string and free it."""
        if not address:
            return ''
        try:
            return ctypes.wstring_at(address)
        finally:
            self.CoTaskMemFree(address)


def _client_info(api: _Api, read_only: bool):
    """Client information as in Microsoft's IPortableDevice::Open example."""
    numbers = [int(n) for n in re.findall(r'\d+', __version__)[:3]] + [0, 0, 0]
    info = api.values()
    info.SetStringValue(PROPERTYKEY.of(WPD_CLIENT_NAME), CLIENT_NAME)
    info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_MAJOR_VERSION), numbers[0])
    info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_MINOR_VERSION), numbers[1])
    info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_REVISION), numbers[2])
    info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_SECURITY_QUALITY_OF_SERVICE), SECURITY_IMPERSONATION)
    if read_only:
        info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_DESIRED_ACCESS), GENERIC_READ)
    return info


def _open_device(api: _Api, pnp_id: str, read_only: bool):
    """Open a device like Microsoft's IPortableDevice::Open example: CLSID_PortableDeviceFTM,
    default (read/write) access first, read-only after E_ACCESSDENIED.

    https://learn.microsoft.com/en-us/windows/win32/api/portabledeviceapi/nf-portabledeviceapi-iportabledevice-open
    Returns (device, opened read-only).
    """
    device = api.create(CLSID_PortableDeviceFTM, api.IPortableDevice)
    info = _client_info(api, read_only)
    try:
        device.Open(pnp_id, info)
        return device, read_only
    except api.COMError as e:
        hr = hresult_of(e)
        if read_only or hr != E_ACCESSDENIED:
            raise WpdError(f'не удалось подключиться к камере: {describe_hresult(hr)}', hr) from e
    info.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_CLIENT_DESIRED_ACCESS), GENERIC_READ)
    try:
        device.Open(pnp_id, info)
    except api.COMError as e:
        hr = hresult_of(e)
        raise WpdError(f'Windows не дал доступа к камере: {describe_hresult(hr)}', hr) from e
    return device, True


def _device_ids(api: _Api, manager) -> list[str]:
    """PnP ids from IPortableDeviceManager::GetDevices (count first, then the array)."""
    count = ctypes.c_uint32(0)
    manager.GetDevices(None, ctypes.byref(count))
    if not count.value:
        return []
    buffer = (ctypes.c_void_p * count.value)()
    manager.GetDevices(buffer, ctypes.byref(count))
    return [api.take_string(address) for address in buffer if address]


def _manager_text(api: _Api, method, pnp_id: str) -> str:
    """GetDeviceFriendlyName / GetDeviceDescription: size query first, then the text."""
    size = ctypes.c_uint32(0)
    try:
        method(pnp_id, None, ctypes.byref(size))
        if not size.value:
            return ''
        text = ctypes.create_unicode_buffer(size.value)
        method(pnp_id, text, ctypes.byref(size))
    except api.COMError:
        return ''
    return text.value.strip()


def _probe(api: _Api, pnp_id: str) -> tuple[str | None, str]:
    """WPD_DEVICE_PROTOCOL and model of a device, read through a short read-only connection."""
    try:
        device, _ = _open_device(api, pnp_id, read_only=True)
    except WpdError:
        return None, ''
    try:
        values = device.Content().Properties().GetValues(
            WPD_DEVICE_OBJECT_ID, api.keys((WPD_DEVICE_PROTOCOL, WPD_DEVICE_MODEL)))
        return (api.get(values, WPD_DEVICE_PROTOCOL, (VT_LPWSTR,)),
                api.get(values, WPD_DEVICE_MODEL, (VT_LPWSTR,)) or '')
    except (api.COMError, WpdError):
        return None, ''
    finally:
        try:
            device.Close()
        except api.COMError:
            pass


def _opener(pnp_id: str) -> Callable[[list[str]], WpdTransport]:
    def open_camera(notices: list[str]) -> WpdTransport:
        return WpdTransport(pnp_id, notices)

    return open_camera


def list_devices() -> list[DeviceRef]:
    """PTP/MTP devices known to Windows Portable Devices (a device whose protocol can't be read is kept)."""
    api = _wpd()
    manager = api.create(CLSID_PortableDeviceManager, api.IPortableDeviceManager)
    try:
        manager.RefreshDeviceList()
    except api.COMError:
        pass
    try:
        pnp_ids = _device_ids(api, manager)
    except api.COMError as e:
        hr = hresult_of(e)
        raise WpdError(f'Windows не выдал список устройств: {describe_hresult(hr)}', hr) from e
    refs = []
    for pnp_id in pnp_ids:
        protocol, model = _probe(api, pnp_id)
        if not is_camera_protocol(protocol):
            continue
        label = (_manager_text(api, manager.GetDeviceFriendlyName, pnp_id) or model
                 or _manager_text(api, manager.GetDeviceDescription, pnp_id) or pnp_id)
        vid, pid = parse_vid_pid(pnp_id)
        refs.append(DeviceRef(pnp_id, label, vid, pid, _opener(pnp_id)))
    return refs


_DEVICE_KEYS = (WPD_DEVICE_MANUFACTURER, WPD_DEVICE_MODEL, WPD_DEVICE_FIRMWARE_VERSION,
                WPD_DEVICE_SERIAL_NUMBER, WPD_DEVICE_PROTOCOL)
_OBJECT_KEYS = (WPD_OBJECT_ORIGINAL_FILE_NAME, WPD_OBJECT_NAME, WPD_OBJECT_CONTENT_TYPE, WPD_OBJECT_FORMAT,
                WPD_OBJECT_SIZE, WPD_OBJECT_DATE_CREATED, WPD_OBJECT_DATE_MODIFIED)
_TOP_KEYS = _OBJECT_KEYS + (WPD_FUNCTIONAL_OBJECT_CATEGORY,)


class WpdTransport:
    """An opened WPD device; implements ptp.Transport."""

    def __init__(self, pnp_id: str, notices: list[str] | None = None):
        self.pnp_id = pnp_id
        self._lock = threading.RLock()
        self._info: DeviceInfo | None = None
        self._device, self.read_only = _open_device(_wpd(), pnp_id, read_only=False)
        if self.read_only and notices is not None and READ_ONLY_NOTICE not in notices:
            notices.append(READ_ONLY_NOTICE)

    def open_session(self) -> None:
        """Nothing to do: the Windows driver owns the PTP session and its transaction ids."""

    # Call sequence mirrored from the WPD team's samples
    #   https://learn.microsoft.com/en-us/archive/blogs/dimeby8/sending-mtp-commands-through-wpd-part-1-without-a-data-phase
    #   https://learn.microsoft.com/en-us/archive/blogs/dimeby8/sending-mtp-commands-through-wpd-part-3-data-from-device
    # and from digiCamControl, which sends Canon EOS SetRemoteMode/SetEventMode/GetEvent this way
    # (ExecuteWithNoData, ExecuteReadData/ExecuteReadBigData; used by Canon/CanonBase.cs):
    #   https://github.com/dukus/digiCamControl/blob/857e9e5d7897d98051d63f14d5b4e4f239f0dc97/PortableDeviceLib/StillImageDevice.cs
    # - the operation parameters are VT_UI4 PROPVARIANTs in a PortableDevicePropVariantCollection,
    #   always set (empty when there are none) under WPD_PROPERTY_MTP_EXT_OPERATION_PARAMS;
    # - the driver's own status is WPD_PROPERTY_COMMON_HRESULT in the results; SendCommand only
    #   says whether the command reached the driver;
    # - data in: EXECUTE_COMMAND_WITH_DATA_TO_READ returns a context string and the total size;
    #   each READ_DATA passes that context, NUM_BYTES_TO_READ and a buffer of that size under
    #   TRANSFER_DATA, but the bytes come back in the results (GetBufferValue, CoTaskMemFree);
    #   END_DATA_TRANSFER with the same context returns the response code and parameters. A total
    #   size of 0 means the device answered without a data phase; the response code says why.
    # Standard PTP opcodes: the docs speak of "vendor-extended" codes, but the WPD team's examples
    # send 0x1006 GetNumObjects and 0x1015 GetDevicePropValue through these commands and
    # digiCamControl sends 0x1004/0x1007/0x1008 the same way; no restriction is documented.
    # OpenSession/CloseSession are never forwarded because the driver owns the session.
    def transaction(self, code: int, params: Sequence[int] = (), *, data_in: bool = False,
                    timeout_ms: int = 10000) -> Response:
        """One operation through the MTP extension commands.

        timeout_ms is not used: SendCommand has no timeout and the driver applies its own
        (IPortableDevice::SendCommand remarks).
        """
        if code in (OC_OPEN_SESSION, OC_CLOSE_SESSION):
            return Response(RC_OK, [])
        with self._lock:
            api = _wpd()
            if not data_in:
                results = self._execute(api, WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE, code, params)
                return self._response(api, code, results)
            results = self._execute(api, WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITH_DATA_TO_READ, code, params)
            context = api.get(results, WPD_PROPERTY_MTP_EXT_TRANSFER_CONTEXT, (VT_LPWSTR,))
            if not context:
                raise WpdError(f'операция 0x{code:04X}: драйвер не начал передачу данных')
            total = api.get(results, WPD_PROPERTY_MTP_EXT_TRANSFER_TOTAL_DATA_SIZE, INTEGER_TYPES) or 0
            chunk = api.get(results, WPD_PROPERTY_MTP_EXT_OPTIMAL_TRANSFER_BUFFER_SIZE, INTEGER_TYPES) or 0
            try:
                data = read_chunks(lambda n: self._read_data(api, code, context, n), total, chunk) if total else b''
            except BaseException:
                try:
                    self._end_transfer(api, context)  # release the driver's transfer context
                except Exception:
                    pass
                raise
            return self._response(api, code, self._end_transfer(api, context), data)

    def device_info(self) -> DeviceInfo:
        """DeviceInfo from WPD device properties plus the vendor opcodes the driver reports."""
        with self._lock:
            if self._info is None:
                api = _wpd()
                try:
                    values = self._opened().Content().Properties().GetValues(
                        WPD_DEVICE_OBJECT_ID, api.keys(_DEVICE_KEYS))
                except api.COMError as e:
                    hr = hresult_of(e)
                    raise WpdError(f'не удалось прочитать сведения о камере: {describe_hresult(hr)}', hr) from e
                text = {k: api.get(values, k, (VT_LPWSTR,)) or '' for k in _DEVICE_KEYS}
                # UNVERIFIED: that the driver's vendor opcode list includes Canon's 0x9114-0x9116 and
                # that FIRMWARE_VERSION / SERIAL_NUMBER carry the camera's DeviceInfo strings.
                self._info = make_device_info(
                    text[WPD_DEVICE_MANUFACTURER], text[WPD_DEVICE_MODEL], text[WPD_DEVICE_FIRMWARE_VERSION],
                    text[WPD_DEVICE_SERIAL_NUMBER], text[WPD_DEVICE_PROTOCOL] or None,
                    self._vendor_list(api), self._vendor_description(api))
            return self._info

    def list_objects(self) -> dict[int, ObjectInfo]:
        """Every object on the device's storages (folders included), keyed like PTP handles."""
        with self._lock:
            api = _wpd()
            try:
                found = self._walk(api)
            except api.COMError as e:
                hr = hresult_of(e)
                raise WpdError(f'не удалось прочитать список файлов камеры: {describe_hresult(hr)}', hr) from e
        return build_object_table(found)

    def close(self) -> None:
        with self._lock:
            device, self._device = self._device, None
            if device is not None:
                try:
                    _com()
                    device.Close()
                except Exception:
                    pass

    # -- internals --

    def _opened(self):
        if self._device is None:
            raise WpdError('соединение с камерой уже закрыто')
        return self._device

    def _command(self, api: _Api, command: PropKey):
        request = api.values()
        request.SetGuidValue(PROPERTYKEY.of(WPD_PROPERTY_COMMON_COMMAND_CATEGORY), Guid.of(command.fmtid))
        request.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_PROPERTY_COMMON_COMMAND_ID), command.pid)
        if self.read_only:
            # A read-only handle needs the read-only IOCTL (IPortableDevice::SendCommand remarks).
            # UNVERIFIED: whether the MTP driver accepts its extension commands that way at all.
            request.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_API_OPTION_IOCTL_ACCESS), FILE_READ_ACCESS)
        return request

    def _send(self, api: _Api, request):
        try:
            return self._opened().SendCommand(0, request)
        except api.COMError as e:
            hr = hresult_of(e)
            raise WpdError(f'не удалось отправить команду камере: {describe_hresult(hr)}', hr) from e

    def _check(self, api: _Api, code: int, results) -> None:
        hr = api.get(results, WPD_PROPERTY_COMMON_HRESULT, (VT_ERROR,))
        if hr is None or not hr & 0x80000000:
            return
        detail = describe_hresult(hr)
        driver_code = api.get(results, WPD_PROPERTY_COMMON_DRIVER_ERROR_CODE, INTEGER_TYPES)
        if driver_code:
            detail += f', код драйвера 0x{driver_code:04X}'
        if hr == E_ACCESSDENIED and self.read_only:
            detail += '; Windows открыл камеру только для чтения'
        raise WpdError(f'операция 0x{code:04X}: {detail}', hr)

    def _execute(self, api: _Api, command: PropKey, code: int, params: Sequence[int]):
        request = self._command(api, command)
        request.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_OPERATION_CODE), code)
        request.SetIPortableDevicePropVariantCollectionValue(
            PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_OPERATION_PARAMS), api.uint_collection(params))
        for _ in range(BUSY_RETRIES):  # nothing has reached the camera yet, so retrying is safe
            results = self._send(api, request)
            if api.get(results, WPD_PROPERTY_COMMON_HRESULT, (VT_ERROR,)) != HRESULT_ERROR_BUSY:
                break
            time.sleep(BUSY_DELAY)
        self._check(api, code, results)
        return results

    def _read_data(self, api: _Api, code: int, context: str, size: int) -> bytes:
        request = self._command(api, WPD_COMMAND_MTP_EXT_READ_DATA)
        request.SetStringValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_TRANSFER_CONTEXT), context)
        request.SetUnsignedIntegerValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_TO_READ), size)
        # The buffer is required, although the data comes back in the results (WPD team blog, part 3).
        request.SetBufferValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_TRANSFER_DATA), (ctypes.c_ubyte * size)(), size)
        results = self._send(api, request)
        self._check(api, code, results)
        count = api.get(results, WPD_PROPERTY_MTP_EXT_TRANSFER_NUM_BYTES_READ, INTEGER_TYPES)
        if count == 0:
            return b''  # GetBufferValue does not support zero-sized buffers
        try:
            address, length = results.GetBufferValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_TRANSFER_DATA))
        except api.COMError as e:
            hr = hresult_of(e)
            raise WpdError(f'операция 0x{code:04X}: драйвер не вернул данные ({describe_hresult(hr)})', hr) from e
        try:
            return ctypes.string_at(address, length if count is None else min(length, count)) if address else b''
        finally:
            api.CoTaskMemFree(address)

    def _end_transfer(self, api: _Api, context: str):
        request = self._command(api, WPD_COMMAND_MTP_EXT_END_DATA_TRANSFER)
        request.SetStringValue(PROPERTYKEY.of(WPD_PROPERTY_MTP_EXT_TRANSFER_CONTEXT), context)
        return self._send(api, request)

    def _response(self, api: _Api, code: int, results, data: bytes = b'') -> Response:
        self._check(api, code, results)
        response_code = api.get(results, WPD_PROPERTY_MTP_EXT_RESPONSE_CODE, INTEGER_TYPES)
        if response_code is None:
            raise WpdError(f'операция 0x{code:04X}: драйвер не вернул код ответа камеры')
        return Response(response_code, api.uints(results, WPD_PROPERTY_MTP_EXT_RESPONSE_PARAMS), data)

    def _vendor_list(self, api: _Api) -> list[int]:
        """WPD_COMMAND_MTP_EXT_GET_SUPPORTED_VENDOR_OPCODES; [] if the driver has no such command."""
        try:
            results = self._send(api, self._command(api, WPD_COMMAND_MTP_EXT_GET_SUPPORTED_VENDOR_OPCODES))
            self._check(api, 0, results)
        except WpdError:
            return []
        return api.uints(results, WPD_PROPERTY_MTP_EXT_VENDOR_OPERATION_CODES)

    def _vendor_description(self, api: _Api) -> str:
        try:
            results = self._send(api, self._command(api, WPD_COMMAND_MTP_EXT_GET_VENDOR_EXTENSION_DESCRIPTION))
            self._check(api, 0, results)
        except WpdError:
            return ''
        return api.get(results, WPD_PROPERTY_MTP_EXT_VENDOR_EXTENSION_DESCRIPTION, (VT_LPWSTR,)) or ''

    def _walk(self, api: _Api) -> list[WpdObject]:
        """Depth-first walk from the DEVICE object; its storage functional objects are the roots."""
        content = self._opened().Content()
        properties = content.Properties()
        top_keys, object_keys = api.keys(_TOP_KEYS), api.keys(_OBJECT_KEYS)
        found: list[WpdObject] = []
        # (container to enumerate, WPD parent id of its children, storage id; None at the top)
        pending: list[tuple[str, str | None, str | None]] = [(WPD_DEVICE_OBJECT_ID, None, None)]
        while pending and len(found) < MAX_OBJECTS:
            container, parent, storage = pending.pop()
            at_top = storage is None
            for object_id in _children(api, content, container):
                values = properties.GetValues(object_id, top_keys if at_top else object_keys)
                content_type = api.get(values, WPD_OBJECT_CONTENT_TYPE, (VT_CLSID,))
                if at_top and content_type == WPD_CONTENT_TYPE_FUNCTIONAL_OBJECT:
                    category = api.get(values, WPD_FUNCTIONAL_OBJECT_CATEGORY, (VT_CLSID,))
                    if category in (None, WPD_FUNCTIONAL_CATEGORY_STORAGE):
                        pending.append((object_id, None, object_id))
                    continue
                item = _object(api, values, object_id, parent, storage or WPD_DEVICE_OBJECT_ID, content_type)
                found.append(item)
                if item.is_folder:
                    pending.append((object_id, object_id, item.storage_id))
                if len(found) >= MAX_OBJECTS:
                    break
        return found


def _children(api: _Api, content, parent_id: str) -> list[str]:
    """Object ids under parent_id (IPortableDeviceContent::EnumObjects, 64 at a time)."""
    enum = content.EnumObjects(0, parent_id, None)
    batch = (ctypes.c_void_p * 64)()
    ids: list[str] = []
    while True:
        fetched = ctypes.c_uint32(0)
        enum.Next(len(batch), batch, ctypes.byref(fetched))
        ids.extend(api.take_string(batch[i]) for i in range(fetched.value))
        if fetched.value < len(batch):
            return ids


def _object(api: _Api, values, object_id: str, parent_id: str | None, storage_id: str,
            content_type: uuid.UUID | None) -> WpdObject:
    format_guid = api.get(values, WPD_OBJECT_FORMAT, (VT_CLSID,))
    name = (api.get(values, WPD_OBJECT_ORIGINAL_FILE_NAME, (VT_LPWSTR,))
            or api.get(values, WPD_OBJECT_NAME, (VT_LPWSTR,)) or object_id)
    # UNVERIFIED: which of the two dates the MTP driver fills from the PTP CaptureDate.
    date = api.get(values, WPD_OBJECT_DATE_CREATED, (VT_DATE,))
    if date is None:
        date = api.get(values, WPD_OBJECT_DATE_MODIFIED, (VT_DATE,))
    is_folder = content_type == WPD_CONTENT_TYPE_FOLDER or ptp_format(format_guid) == FORMAT_ASSOCIATION
    size = api.get(values, WPD_OBJECT_SIZE, INTEGER_TYPES) or 0
    return WpdObject(object_id, parent_id, storage_id, name, is_folder, format_guid, size, date)
