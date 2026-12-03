"""PTP (ISO 15740) datasets and a thin session wrapper shared by all transports."""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, Sequence

OC_GET_DEVICE_INFO = 0x1001
OC_OPEN_SESSION = 0x1002
OC_CLOSE_SESSION = 0x1003
OC_GET_STORAGE_IDS = 0x1004
OC_GET_OBJECT_HANDLES = 0x1007
OC_GET_OBJECT_INFO = 0x1008
OC_GET_DEVICE_PROP_VALUE = 0x1015

RC_OK = 0x2001
RC_SESSION_ALREADY_OPEN = 0x201E

RESPONSE_NAMES = {
    0x2001: 'OK',
    0x2002: 'General Error',
    0x2003: 'Session Not Open',
    0x2005: 'Operation Not Supported',
    0x2009: 'Invalid ObjectHandle',
    0x200A: 'DeviceProp Not Supported',
    0x2013: 'Store Not Available',
    0x2019: 'Device Busy',
    0x201D: 'Invalid Parameter',
    0x201E: 'Session Already Open',
}

FORMAT_ASSOCIATION = 0x3001  # a folder
VENDOR_CANON = 0x0000000B
ROOT = 0xFFFFFFFF  # "parent" value meaning the root of a storage


class PTPError(Exception):
    """The camera answered an operation with something other than OK."""

    def __init__(self, operation: int, response: int):
        self.operation = operation
        self.response = response
        name = RESPONSE_NAMES.get(response, 'unknown')
        super().__init__(f'операция 0x{operation:04X}: камера ответила 0x{response:04X} ({name})')


@dataclass
class Response:
    code: int
    params: list[int]
    data: bytes = b''


class Transport(Protocol):
    """One open connection to a camera."""

    def open_session(self) -> None: ...

    def transaction(self, code: int, params: Sequence[int] = (), *, data_in: bool = False,
                    timeout_ms: int = 10000) -> Response: ...

    def close(self) -> None: ...


class Reader:
    """Sequential little-endian reader for PTP datasets."""

    def __init__(self, data: bytes, offset: int = 0):
        self.data = data
        self.pos = offset

    def take(self, fmt: str) -> tuple:
        value = struct.unpack_from('<' + fmt, self.data, self.pos)
        self.pos += struct.calcsize('<' + fmt)
        return value

    def u16(self) -> int:
        return self.take('H')[0]

    def u32(self) -> int:
        return self.take('I')[0]

    def string(self) -> str:
        count = self.take('B')[0]
        chars = self.take(f'{2 * count}s')[0]
        return chars.decode('utf-16-le', errors='replace').split('\x00', 1)[0]

    def array(self, kind: str) -> list[int]:
        count = self.u32()
        return list(self.take(f'{count}{kind}'))


@dataclass
class DeviceInfo:
    standard_version: int = 0
    vendor_extension_id: int = 0
    vendor_extension_version: int = 0
    vendor_extension_desc: str = ''
    functional_mode: int = 0
    operations: list[int] = field(default_factory=list)
    events: list[int] = field(default_factory=list)
    properties: list[int] = field(default_factory=list)
    capture_formats: list[int] = field(default_factory=list)
    image_formats: list[int] = field(default_factory=list)
    manufacturer: str = ''
    model: str = ''
    device_version: str = ''
    serial_number: str = ''

    @classmethod
    def parse(cls, data: bytes) -> DeviceInfo:
        r = Reader(data)
        info = cls()
        try:
            info.standard_version = r.u16()
            info.vendor_extension_id = r.u32()
            info.vendor_extension_version = r.u16()
            info.vendor_extension_desc = r.string()
            info.functional_mode = r.u16()
            info.operations = r.array('H')
            info.events = r.array('H')
            info.properties = r.array('H')
            info.capture_formats = r.array('H')
            info.image_formats = r.array('H')
            info.manufacturer = r.string()
            info.model = r.string()
            info.device_version = r.string()
            info.serial_number = r.string()
        except struct.error:
            pass  # some old cameras send a truncated dataset; keep what was read
        return info


@dataclass
class ObjectInfo:
    storage_id: int
    object_format: int
    size: int
    parent: int
    filename: str
    capture_date: str = ''

    @property
    def is_folder(self) -> bool:
        return self.object_format == FORMAT_ASSOCIATION

    @classmethod
    def parse(cls, data: bytes) -> ObjectInfo:
        r = Reader(data)
        storage_id, object_format, _protection, size = r.take('IHHI')
        r.take('HIIIIII')  # thumbnail format/size/width/height, image width/height/bit depth
        parent = r.u32()
        r.take('HII')  # association type/description, sequence number
        filename = r.string()
        try:
            capture_date = r.string()
        except struct.error:
            capture_date = ''
        return cls(storage_id, object_format, size, parent, filename, capture_date)


class Recorder:
    """Writes every transaction to a folder; used to add support for new cameras."""

    def __init__(self, folder: Path, prefix: str):
        self.folder = folder
        self.prefix = prefix
        self.entries: list[dict] = []
        folder.mkdir(parents=True, exist_ok=True)

    def record(self, code: int, params: Sequence[int], response: Response) -> None:
        n = len(self.entries) + 1
        entry = {
            'n': n,
            'op': f'0x{code:04X}',
            'params': [f'0x{p:X}' for p in params],
            'response': f'0x{response.code:04X}',
            'response_params': [f'0x{p:X}' for p in response.params],
            'data_bytes': len(response.data),
        }
        if response.data:
            name = f'{self.prefix}_{n:03d}_{code:04X}.bin'
            (self.folder / name).write_bytes(response.data)
            entry['data_file'] = name
        self.entries.append(entry)
        log = self.folder / f'{self.prefix}_log.json'
        log.write_text(json.dumps(self.entries, indent=2), encoding='utf-8')


class Session:
    """PTP operations over a transport."""

    def __init__(self, transport: Transport, recorder: Recorder | None = None):
        self.transport = transport
        self.recorder = recorder

    def call(self, code: int, *params: int, data_in: bool = False, check: bool = True) -> Response:
        response = self.transport.transaction(code, params, data_in=data_in)
        if self.recorder:
            self.recorder.record(code, params, response)
        if check and response.code != RC_OK:
            raise PTPError(code, response.code)
        return response

    def device_info(self) -> DeviceInfo:
        native = getattr(self.transport, 'device_info', None)  # e.g. WPD reads it from the OS
        if native is not None:
            return native()
        return DeviceInfo.parse(self.call(OC_GET_DEVICE_INFO, data_in=True).data)

    def storage_ids(self) -> list[int]:
        return Reader(self.call(OC_GET_STORAGE_IDS, data_in=True).data).array('I')

    def object_handles(self, storage: int, parent: int) -> list[int]:
        data = self.call(OC_GET_OBJECT_HANDLES, storage, 0, parent, data_in=True).data
        return Reader(data).array('I')

    def object_info(self, handle: int) -> ObjectInfo:
        return ObjectInfo.parse(self.call(OC_GET_OBJECT_INFO, handle, data_in=True).data)

    def device_prop_value(self, prop: int) -> bytes:
        return self.call(OC_GET_DEVICE_PROP_VALUE, prop, data_in=True).data
