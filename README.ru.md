# Счётчик кадров (camera-shot-counter)

[English](README.md) · **Русский**

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)
[![build](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml/badge.svg)](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml)

Показывает пробег затвора камер, подключённых по USB: небольшое окно или команда в терминале, Linux и Windows. Говорит с камерой по PTP, тем же протоколом, что gphoto2 и EOS Utility, и только читает. Интерфейс на русском. Исходники открыты по лицензии PolyForm Noncommercial: бесплатно для некоммерческого использования, но это не open source. С Canon не связан.

| Камера | Откуда берётся пробег | Что показывает |
|---|---|---|
| Canon EOS R50 V | свойство `0xD167` из событий Canon EOS | диапазон с шагом 1000 — точнее камера не сообщает |
| Canon PowerShot G3 | сквозная нумерация файлов на карте | оценка: сколько файлов (фото и видео) создала камера |
| Другие Canon EOS | то же свойство `0xD167`, если камера его отдаёт | зависит от камеры |
| Любые PTP-камеры | нумерация файлов на карте | оценка |

Новые камеры добавляются профилями: [docs/adding-a-camera.ru.md](docs/adding-a-camera.ru.md).

## Установка на Linux

```bash
git clone https://github.com/therudywolf/camera-shot-counter.git
cd camera-shot-counter
packaging/linux/install.sh --pin
```

Нужны Python 3.11+, Tk для Python (`python3-tkinter` в Fedora, `python3-tk` в Debian/Ubuntu) и libusb 1.0. Скрипт ставит программу в `~/.local/share/camera-shot-counter`, команду `camera-shot-counter` в `~/.local/bin` и пункт меню «Счётчик кадров» с иконкой; `--pin` ещё и закрепляет её в доке GNOME. Удаление: `packaging/linux/uninstall.sh` (свои профили камер в `~/.config/camera-shot-counter` он оставляет).

**Доступ к USB.** Обычному пользователю камеру открывают правила udev из libgphoto2 — в Fedora с GNOME они уже стоят. Если программа пишет «нет прав», установите правило `packaging/linux/60-camera-shot-counter.rules` (команды — внутри файла).

**GNOME.** «Файлы» сами открывают подключённую камеру и держат её занятой. Программа это замечает, отключает камеру от «Файлов» и пишет об этом внизу окна.

## Windows

`CameraShotCounter.exe` собирает GitHub Actions (PyInstaller): для версий `v*` он лежит в Releases, для остальных сборок — в артефактах вкладки Actions.

С камерой программа говорит через стандартный драйвер Windows (WPD), переустанавливать ничего не нужно. **Эта часть ещё не проверена на настоящей Windows с камерой.** Если что-то не работает, запустите в консоли `CameraShotCounter.exe --cli` и сохраните вывод.

Запасной путь: поставить камере драйвер WinUSB через [Zadig](https://zadig.akeo.ie/) и запускать `CameraShotCounter.exe --transport usb`. Пока стоит WinUSB, Windows и EOS Utility не видят камеру как обычно; вернуть стандартный драйвер можно в диспетчере устройств.

## Использование

- **Окно**: запустите «Счётчик кадров», подключите и включите камеру, нажмите «Обновить». Светлая и тёмная темы, выбор запоминается.
- **Консоль**: `camera-shot-counter --cli`; в JSON — `camera-shot-counter --json`.
- **Диагностика**: `camera-shot-counter --dump папка` сохраняет все ответы камеры — это нужно для добавления новых моделей. В дампе есть серийный номер камеры, её имя и часы, никому его не отправляйте и не кладите в git.
- **Связь**: `--transport auto|usb|wpd`. По умолчанию WPD на Windows и libusb на остальных системах.

## Как это работает

Программа только читает: настройки камеры не меняются, кадры не снимаются.

- **Canon EOS** (R50 V и другие новые): программа ненадолго включает режим связи с ПК (`SetRemoteMode`, `SetEventMode`), получает пакет свойств и находит среди них `0xD167` — счётчик спусков. R50 V отдаёт его диапазоном: в тестовой фикстуре это `[12000, 13000]`. Оба режима выключаются перед отключением, диск режимов не блокируется.
- **Старые компакты** (PowerShot G3): счётчика у камеры нет, поэтому берётся наибольший номер файла на карте. У G3 номер папки (`119CANON` — файлы 1901–2000) показывает и переходы нумерации через 9999.

Ограничения: число от камеры — то, что она сама сообщает, а что именно она считает (механический затвор или все спуски), Canon не документирует. Нумерация файлов — оценка: её искажают сброс нумерации и карта с файлами под большими номерами.

## Чего здесь нет

- **Сети.** Код не выходит в сеть и не шлёт телеметрию: он говорит только с камерой по USB.
- **Дампов камер.** Файлы `--dump` содержат серийный номер, имя и часы камеры; `dumps/` и `*_log.json` в `.gitignore`. Тесты работают на настоящих ответах R50 V (`tests/fixtures`) с затёртыми серийным номером, именем и часами камеры, сама камера для них не нужна.
- **Настроек в git.** Тема окна лежит в `settings.json` рядом с вашими профилями: `~/.config/camera-shot-counter` (Linux) или `%APPDATA%\camera-shot-counter` (Windows).

## Раскладка

```
src/camera_shot_counter/
  cli.py, gui.py, theme.py, settings.py   вход: консоль, окно Tk, темы, настройки
  scanner.py, devices.py, profiles.py     поиск камер, профили, выбор способа
  methods.py, canon_eos.py                способы получить число
  ptp.py, transport_usb.py, transport_wpd.py   PTP, libusb (Linux; Windows с WinUSB), Windows Portable Devices
  cameras/*.toml                          встроенные профили
packaging/linux, packaging/windows        установщик, правило udev, сборка .exe
tests/                                    pytest, фикстуры с настоящими ответами R50 V
tools/eos_props.py                        сравнение дампов, поиск счётчика
```

## Разработка и проверки

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest          # 73 теста, меньше секунды
.venv/bin/camera-shot-counter --cli
```

GitHub Actions гоняет тесты на Linux и Windows и собирает exe; тег `v*` выкладывает его в Releases. Изменения: [CHANGELOG.md](CHANGELOG.md). Состояние проекта: [docs/STATUS.md](docs/STATUS.md).

## Лицензия

[PolyForm Noncommercial License 1.0.0](LICENSE). Исходники доступны, но это не лицензия open source.

Простыми словами:

- Запускать, читать, менять, форкать и передавать дальше можно для любых некоммерческих целей: личное использование, учёба, хобби-проекты, исследования, а также использование благотворительными организациями, школами, государственными исследовательскими и государственными учреждениями.
- С каждой копией и с вашими изменениями, если вы ими делитесь, сохраняйте текст лицензии и уведомление из [NOTICE](NOTICE): `Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)`.
- Для коммерческого использования нужно письменное разрешение автора: продавать, встраивать в платный продукт или сервис, использовать в бизнесе компании.

Решает текст в [LICENSE](LICENSE); этот пересказ не юридическая консультация. Сторонние компоненты остаются под своими лицензиями: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Canon, EOS и PowerShot — товарные знаки Canon Inc.

## Безопасность

См. [SECURITY.md](SECURITY.md).
