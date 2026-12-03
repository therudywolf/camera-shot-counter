"""Command line entry point: the window by default, text or JSON with --cli / --json."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .methods import Reading

UNIT_LABELS = {'shutter': 'спусков затвора', 'files': 'файлов (фото и видео)'}


def format_number(n: int) -> str:
    return f'{n:,}'.replace(',', ' ')


def format_count(reading: Reading) -> str:
    if reading.kind == 'range':
        return f'{format_number(reading.low)} – {format_number(reading.high)}'
    if reading.kind == 'estimate':
        return f'≈ {format_number(reading.low)}'
    return format_number(reading.low)


def _attach_windows_console() -> None:
    """The Windows build has no console of its own; print into the one it was started from."""
    if sys.platform != 'win32' or sys.stdout is not None:
        return
    import ctypes
    if ctypes.windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
        sys.stdout = sys.stderr = open('CONOUT$', 'w', encoding='utf-8')


def run_cli(args: argparse.Namespace) -> int:
    from .scanner import scan

    _attach_windows_console()
    warnings: list[str] = []
    reports = scan(dump_dir=args.dump, transport=args.transport, warnings=warnings)
    if args.json:
        print(json.dumps({'cameras': [asdict(r) for r in reports], 'warnings': warnings},
                         ensure_ascii=False, indent=2))
        return 0 if reports else 1
    for warning in warnings:
        print(warning)
    if not reports:
        print('Камеры не найдены. Подключите камеру по USB и включите её.')
        return 1
    for r in reports:
        print(f'{r.title}  ({r.port})')
        if r.firmware:
            print(f'  Прошивка: {r.firmware}')
        if r.reading:
            print(f'  Пробег: {format_count(r.reading)} {UNIT_LABELS[r.reading.unit]}')
            if r.reading.note:
                print(f'  {r.reading.note}')
            for key, value in r.reading.details.items():
                print(f'  {key}: {value}')
        else:
            print(f'  Ошибка: {r.error}')
        for notice in r.notices:
            print(f'  {notice}')
        print()
    if args.dump:
        print(f'Сырые ответы камер сохранены в {args.dump}')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='camera-shot-counter',
                                     description='Пробег затвора камер, подключённых по USB.')
    parser.add_argument('--cli', action='store_true', help='вывести результат в терминал, без окна')
    parser.add_argument('--json', action='store_true', help='вывести результат в JSON')
    parser.add_argument('--dump', type=Path, metavar='ПАПКА',
                        help='сохранить сырые ответы камер (нужно для добавления новых моделей)')
    parser.add_argument('--transport', choices=['auto', 'usb', 'wpd'], default='auto',
                        help='связь с камерой: auto (WPD на Windows, libusb на остальных), usb или wpd')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    args = parser.parse_args(argv)
    if args.cli or args.json or args.dump:
        return run_cli(args)
    from .gui import run_gui
    return run_gui(args.transport)
