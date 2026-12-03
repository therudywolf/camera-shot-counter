"""Finds connected cameras and reads their shot counts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import devices, profiles as profile_store
from .methods import METHODS, MethodFailed, NotApplicable, Reading
from .ptp import PTPError, Recorder, Session


@dataclass
class CameraReport:
    port: str
    label: str
    model: str = ''
    manufacturer: str = ''
    firmware: str = ''
    serial: str = ''
    profile: str = ''
    reading: Reading | None = None
    error: str = ''
    tried: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.model or self.label or 'Неизвестная камера'


def scan(dump_dir: Path | None = None, transport: str = 'auto',
         warnings: list[str] | None = None) -> list[CameraReport]:
    profiles = profile_store.load_profiles(warnings)
    return [probe(ref, profiles, dump_dir) for ref in devices.list_devices(transport)]


def probe(ref: devices.DeviceRef, profiles: list[profile_store.Profile],
          dump_dir: Path | None = None) -> CameraReport:
    report = CameraReport(ref.port, ref.label)
    try:
        transport = ref.open(report.notices)
    except Exception as e:  # busy, no permission, driver errors: shown to the user as is
        report.error = describe(e)
        return report
    recorder = None
    if dump_dir is not None:
        recorder = Recorder(dump_dir, re.sub(r'[^A-Za-z0-9]+', '_', ref.port).strip('_'))
    session = Session(transport, recorder)
    try:
        transport.open_session()
        info = session.device_info()
        report.model, report.manufacturer = info.model, info.manufacturer
        report.firmware, report.serial = info.device_version, info.serial_number
        profile = profile_store.match(profiles, ref.vid, ref.pid, info.model)
        report.profile = profile.name if profile else ''
        for params in (profile.methods if profile and profile.methods else profile_store.DEFAULT_METHODS):
            method = METHODS.get(params.get('type', ''))
            if method is None:
                report.tried.append(f'неизвестный способ «{params.get("type")}» в профиле')
                continue
            try:
                report.reading = method(session, info, params)
                break
            except NotApplicable:
                continue
            except (MethodFailed, PTPError, ValueError, OSError) as e:  # OSError: USB/WPD failures
                report.tried.append(describe(e))
        if report.reading is None:
            report.error = 'Пробег не получен: ' + ('; '.join(report.tried)
                                                     or 'ни один способ не подходит к этой камере')
    except Exception as e:
        report.error = describe(e)
    finally:
        transport.close()
    return report


def describe(error: Exception) -> str:
    if type(error).__name__ == 'USBTimeoutError':
        return 'камера не ответила вовремя; разбудите её и нажмите «Обновить»'
    return str(error) or type(error).__name__
