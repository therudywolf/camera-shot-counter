# Счётчик кадров (camera-shot-counter)

[English](README.md) · **Русский**

[![release](https://img.shields.io/github/v/release/therudywolf/camera-shot-counter)](https://github.com/therudywolf/camera-shot-counter/releases)
[![build](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml/badge.svg)](https://github.com/therudywolf/camera-shot-counter/actions/workflows/build.yml)
[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-orange)](LICENSE)

Читает пробег затвора камеры, подключённой по USB, и показывает его в небольшом окне или в терминале. Linux и Windows. Только чтение: настройки камеры не меняются, кадры не снимаются. Интерфейс на русском.

![Окно: Canon EOS R50 V, 12 000 – 13 000 спусков затвора](docs/img/main.png)

*Окно на выдуманной камере: ответы R50 V из `tests/fixtures`, настоящей камеры на снимке нет. Снято скриптом [`tools/make_screenshots.py`](tools/make_screenshots.py).*

## Скачать

**Windows:** [CameraShotCounter.exe](https://github.com/therudywolf/camera-shot-counter/releases/latest/download/CameraShotCounter.exe) ([страница релиза](https://github.com/therudywolf/camera-shot-counter/releases/latest)) (15 МБ, собран GitHub Actions).

1. Скачайте `CameraShotCounter.exe` и запустите. Установщика нет.
2. Подключите камеру по USB и включите её.
3. Нажмите «Обновить»: число появится в карточке каждой камеры.

На настоящей Windows с камерой эта часть ещё не проверена. Если не работает, запустите в консоли `CameraShotCounter.exe --cli` и сохраните вывод.

**Linux:** пакета нет, ставится из исходников: `git clone https://github.com/therudywolf/camera-shot-counter.git`, затем `packaging/linux/install.sh --pin`. Нужны Python 3.11+, Tk и libusb 1.0. Подробнее: [docs/install.ru.md](docs/install.ru.md).

## Что умеет

- **Счётчик Canon EOS.** У EOS R50 V читает свойство `0xD167` и показывает диапазон с шагом 1000: точнее камера не сообщает.
- **Оценка по нумерации файлов.** У PowerShot G3 и любой другой PTP-камеры берёт последний номер файла на карте. Это оценка, а не счётчик.
- **Несколько камер.** Каждая подключённая камера получает свою карточку.

![Две камеры в тёмной теме: диапазон R50 V и оценка по файлам PowerShot G3](docs/img/two-cameras.png)

- **Консоль.** `camera-shot-counter --cli` печатает текст, `--json` печатает JSON.
- **Профили камер.** TOML-файл выбирает способы для модели: [как добавить камеру](docs/adding-a-camera.ru.md).
- **Дампы.** `--dump папка` сохраняет все ответы камеры, это нужно для новой модели. В дампе серийный номер, имя и часы камеры: никому не отправляйте и не кладите в git.
- **Темы.** Светлая и тёмная, выбор запоминается.
- **Без сети.** Код не выходит в сеть и не шлёт телеметрию.

| Камера | Откуда берётся пробег | Что показывает |
|---|---|---|
| Canon EOS R50 V | свойство `0xD167` из событий Canon EOS | диапазон с шагом 1000 |
| Canon PowerShot G3 | сквозная нумерация файлов на карте | оценка: сколько файлов (фото и видео) создала камера |
| Другие Canon EOS | то же свойство `0xD167`, если камера его отдаёт | зависит от камеры |
| Любые PTP-камеры | нумерация файлов на карте | оценка |

## Вывод в консоли

`camera-shot-counter --cli` на тех же выдуманных камерах (R50 V и карта PowerShot G3 с придуманными файлами). Вывод настоящий, его делает тот же скрипт:

```text
Canon EOS R50 V  (usb:001,004)
  Прошивка: 3-1.2.0
  Пробег: 12 000 – 13 000 спусков затвора
  Камера сообщает пробег с шагом 1000 кадров; точное число знает только сервис Canon.
  Свойство: 0xD167
  Сырые данные: 10 00 00 00 01 00 00 00 e0 2e 00 00 c8 32 00 00

Canon PowerShot G3  (usb:001,007)
  Прошивка: 1.0.0.0
  Пробег: ≈ 1 950 файлов (фото и видео)
  Точного счётчика у этой камеры нет. Это оценка по сквозной нумерации файлов: фото и видео вместе. Сброс нумерации или карта с файлами под большими номерами искажают результат.
  Последний файл: 119CANON/IMG_1950.JPG
  Файлов на карте сейчас: 50
  Из них видео: 0
```

## Как это работает

Говорит с камерой по PTP, тем же протоколом, что gphoto2 и EOS Utility, и только читает. У Canon EOS программа ненадолго включает режим связи с ПК, получает пакет свойств и находит `0xD167`. У старых компактов счётчика нет, поэтому берётся наибольший номер файла на карте. Ограничения: что именно считает камера (механический затвор или все спуски), Canon не документирует; сброс нумерации и карта с файлами под большими номерами искажают оценку по файлам. Подробности и правило папок G3: [docs/how-it-works.ru.md](docs/how-it-works.ru.md).

## Чего здесь нет

- **Дампов камер.** `dumps/` и `*_log.json` в `.gitignore`. Тесты работают на настоящих ответах R50 V (`tests/fixtures`) с затёртыми серийным номером, именем и часами камеры, сама камера для них не нужна.
- **Настроек в git.** Тема окна лежит в `settings.json` рядом с вашими профилями: `~/.config/camera-shot-counter` (Linux) или `%APPDATA%\camera-shot-counter` (Windows).

## Раскладка

```text
src/camera_shot_counter/   программа: cli.py, gui.py, scanner.py, methods.py, ptp.py, транспорты, cameras/*.toml
packaging/                 установщик Linux и правило udev, сборка .exe для Windows
tests/                     pytest, фикстуры с настоящими ответами R50 V
tools/                     make_screenshots.py (картинки для README), eos_props.py (сравнение дампов)
docs/                      установка, как работает, добавление камеры, состояние проекта
```

## Проверки

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest          # 73 теста, меньше секунды
```

GitHub Actions гоняет тесты на Linux и Windows и собирает exe; тег `v*` выкладывает его в Releases. Изменения: [CHANGELOG.md](CHANGELOG.md). Состояние проекта: [docs/STATUS.md](docs/STATUS.md).

## Лицензия

[PolyForm Noncommercial License 1.0.0](LICENSE): исходники доступны, но это не open source. С Canon не связан.

- Запускать, читать, менять, форкать и передавать дальше можно для любых некоммерческих целей: личное использование, учёба, хобби-проекты, исследования, а также использование благотворительными организациями, школами, государственными исследовательскими и государственными учреждениями.
- С каждой копией и с вашими изменениями, если вы ими делитесь, сохраняйте текст лицензии и уведомление из [NOTICE](NOTICE): `Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)`.
- Для коммерческого использования нужно письменное разрешение автора: продавать, встраивать в платный продукт или сервис, использовать в бизнесе компании.

Решает текст в [LICENSE](LICENSE); этот пересказ не юридическая консультация. Сторонние компоненты остаются под своими лицензиями: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Canon, EOS и PowerShot — товарные знаки Canon Inc.

## Безопасность

См. [SECURITY.md](SECURITY.md).
