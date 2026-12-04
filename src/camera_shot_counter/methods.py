"""Ways to get a shot count. Each takes (session, device info, profile parameters) and returns a Reading."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field

from . import canon_eos
from .ptp import ROOT, DeviceInfo, ObjectInfo, PTPError, Session


@dataclass
class Reading:
    kind: str  # 'exact', 'range' or 'estimate'
    low: int
    high: int | None = None
    unit: str = 'shutter'  # 'shutter' (releases) or 'files'
    method: str = ''
    note: str = ''
    details: dict[str, str] = field(default_factory=dict)


class NotApplicable(Exception):
    """The method does not fit this camera; try the next one."""


class MethodFailed(Exception):
    """The method fits the camera but could not produce a number."""


def canon_eos_event(session: Session, info: DeviceInfo, params: dict) -> Reading:
    if canon_eos.OC_EOS_GET_EVENT not in info.operations:
        raise NotApplicable
    prop = int(params.get('property', canon_eos.PROP_SHUTTER_RELEASE_COUNTER))
    raw = canon_eos.read_properties(session, {prop}).get(prop)
    if raw is None:
        raise MethodFailed(f'камера не сообщила свойство 0x{prop:04X}')
    low, high = canon_eos.decode_counter(raw, params.get('format', 'auto'))
    note = params.get('note') or ('Камера сообщает пробег диапазоном, а не точным числом.' if high else '')
    return Reading('range' if high else 'exact', low, high, 'shutter', 'canon_eos_event', note,
                   {'Свойство': f'0x{prop:04X}', 'Сырые данные': raw.hex(' ')})


INT_FORMATS = {'int8': 'b', 'uint8': 'B', 'int16': 'h', 'uint16': 'H',
               'int32': 'i', 'uint32': 'I', 'int64': 'q', 'uint64': 'Q'}


def ptp_device_property(session: Session, info: DeviceInfo, params: dict) -> Reading:
    prop = int(params['property'])
    if prop not in info.properties:
        raise NotApplicable
    raw = session.device_prop_value(prop)
    try:
        value = struct.unpack_from('<' + INT_FORMATS[params.get('datatype', 'uint32')], raw)[0]
    except struct.error as e:
        raise MethodFailed(f'свойство 0x{prop:04X} короче ожидаемого: {raw.hex(" ")}') from e
    return Reading('exact', value, None, 'shutter', 'ptp_device_property', params.get('note', ''),
                   {'Свойство': f'0x{prop:04X}'})


DCF_FILE = re.compile(r'^[A-Z0-9_]{4}(\d{4})\.[A-Z0-9]{3,4}$', re.IGNORECASE)
DCF_FOLDER = re.compile(r'^(\d{3})[A-Z0-9_]{5}$', re.IGNORECASE)
VIDEO_EXTENSIONS = {'AVI', 'MOV', 'MP4', 'MTS', 'M2TS', 'CRM'}
FILE_NUMBERING_NOTE = ('Точного счётчика у этой камеры нет. Это оценка по сквозной нумерации файлов: '
                       'фото и видео вместе. Сброс нумерации или карта с файлами под большими номерами '
                       'искажают результат.')


def list_objects(session: Session, limit: int = 50000) -> dict[int, ObjectInfo]:
    """Every object on every storage, walking folders from the root."""
    native = getattr(session.transport, 'list_objects', None)  # e.g. WPD content enumeration
    if native is not None:
        return native()
    objects: dict[int, ObjectInfo] = {}
    for storage in session.storage_ids():
        pending, walked = [ROOT], set()
        while pending and len(objects) < limit:
            parent = pending.pop()
            if parent in walked:
                continue
            walked.add(parent)
            for handle in session.object_handles(storage, parent):
                if handle not in objects:
                    objects[handle] = session.object_info(handle)
                    if objects[handle].is_folder:
                        pending.append(handle)
    return objects


def file_numbering(session: Session, info: DeviceInfo, params: dict) -> Reading:
    try:
        objects = list_objects(session)
    except PTPError as e:
        raise MethodFailed(f'не удалось прочитать список файлов на карте ({e})') from e
    files = []
    for obj in objects.values():
        match = DCF_FILE.match(obj.filename)
        if obj.is_folder or not match:
            continue
        parent = objects.get(obj.parent)
        folder = DCF_FOLDER.match(parent.filename) if parent else None
        files.append((int(folder.group(1)) if folder else 0, int(match.group(1)),
                      obj.filename, parent.filename if parent else ''))
    if not files:
        raise MethodFailed('на карте нет снимков; сделайте один кадр и нажмите «Обновить»')
    folder, number, name, folder_name = max(files)
    total = number
    per_folder = params.get('files_per_folder')
    if per_folder and folder:
        # Old Canon compacts open a new folder every `per_folder` files, so the folder
        # number also tells how many times the 0001-9999 file numbers wrapped around.
        expected = 100 + (number - 1) // per_folder
        if folder > expected:
            total += round((folder - expected) * per_folder / 10000) * 9999
    videos = sum(1 for f in files if f[2].rsplit('.', 1)[-1].upper() in VIDEO_EXTENSIONS)
    return Reading('estimate', total, None, 'files', 'file_numbering',
                   params.get('note') or FILE_NUMBERING_NOTE,
                   {'Последний файл': f'{folder_name}/{name}' if folder_name else name,
                    'Файлов на карте сейчас': str(len(files)), 'Из них видео': str(videos)})


METHODS = {
    'canon_eos_event': canon_eos_event,
    'ptp_device_property': ptp_device_property,
    'file_numbering': file_numbering,
}
