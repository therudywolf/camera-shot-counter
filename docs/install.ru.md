# Установка и запуск

[English](install.md) · **Русский**

## Linux

```bash
git clone https://github.com/therudywolf/camera-shot-counter.git
cd camera-shot-counter
packaging/linux/install.sh --pin
```

Нужны Python 3.11+, Tk для Python (`python3-tkinter` в Fedora, `python3-tk` в Debian/Ubuntu) и libusb 1.0. Скрипт ставит программу в `~/.local/share/camera-shot-counter`, команду `camera-shot-counter` в `~/.local/bin` и пункт меню «Счётчик кадров» с иконкой; `--pin` ещё и закрепляет её в доке GNOME. Удаление: `packaging/linux/uninstall.sh` (свои профили камер в `~/.config/camera-shot-counter` он оставляет).

**Доступ к USB.** Обычному пользователю камеру открывают правила udev из libgphoto2 — в Fedora с GNOME они уже стоят. Если программа пишет «нет прав», установите правило `packaging/linux/60-camera-shot-counter.rules` (команды — внутри файла).

**GNOME.** «Файлы» сами открывают подключённую камеру и держат её занятой. Программа это замечает, отключает камеру от «Файлов» и пишет об этом внизу окна.

## Windows

`CameraShotCounter.exe` собирает GitHub Actions (PyInstaller): для версий `v*` он лежит в [Releases](https://github.com/therudywolf/camera-shot-counter/releases/latest), для остальных сборок — в артефактах вкладки Actions.

С камерой программа говорит через стандартный драйвер Windows (WPD), переустанавливать ничего не нужно. **Эта часть ещё не проверена на настоящей Windows с камерой.** Если что-то не работает, запустите в консоли `CameraShotCounter.exe --cli` и сохраните вывод.

Запасной путь: поставить камере драйвер WinUSB через [Zadig](https://zadig.akeo.ie/) и запускать `CameraShotCounter.exe --transport usb`. Пока стоит WinUSB, Windows и EOS Utility не видят камеру как обычно; вернуть стандартный драйвер можно в диспетчере устройств.

## Использование

- **Окно**: запустите «Счётчик кадров», подключите и включите камеру, нажмите «Обновить». Светлая и тёмная темы, выбор запоминается.
- **Консоль**: `camera-shot-counter --cli`; в JSON — `camera-shot-counter --json`.
- **Диагностика**: `camera-shot-counter --dump папка` сохраняет все ответы камеры — это нужно для добавления новых моделей. В дампе есть серийный номер камеры, её имя и часы, никому его не отправляйте и не кладите в git.
- **Связь**: `--transport auto|usb|wpd`. По умолчанию WPD на Windows и libusb на остальных системах.
