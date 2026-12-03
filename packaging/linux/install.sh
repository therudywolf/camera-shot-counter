#!/usr/bin/env bash
# Installs Camera Shot Counter for the current user: a private Python environment,
# the camera-shot-counter command, a menu entry with an icon and, with --pin, a dock icon.
#   packaging/linux/install.sh [--pin]
set -euo pipefail

APP=camera-shot-counter
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
PREFIX="$DATA/$APP"
BIN="$HOME/.local/bin"
PIN=0
[[ "${1:-}" == "--pin" ]] && PIN=1

if ! python3 -c 'import tkinter' 2>/dev/null; then
    echo "Нужен Tk для Python: sudo dnf install python3-tkinter (Fedora) или sudo apt install python3-tk (Debian/Ubuntu)." >&2
    exit 1
fi

echo "Устанавливаю в $PREFIX ..."
python3 -m venv --clear "$PREFIX/venv"
"$PREFIX/venv/bin/python" -m pip install --quiet --disable-pip-version-check "$SRC"

mkdir -p "$BIN" "$DATA/applications" "$DATA/icons/hicolor/scalable/apps" "$DATA/icons/hicolor/256x256/apps"
ln -sf "$PREFIX/venv/bin/$APP" "$BIN/$APP"
install -m 644 "$SRC/packaging/linux/$APP.svg" "$DATA/icons/hicolor/scalable/apps/$APP.svg"
install -m 644 "$SRC/src/camera_shot_counter/assets/icon.png" "$DATA/icons/hicolor/256x256/apps/$APP.png"
sed "s|@EXEC@|$PREFIX/venv/bin/$APP|" "$SRC/packaging/linux/$APP.desktop.in" > "$DATA/applications/$APP.desktop"
update-desktop-database -q "$DATA/applications" 2>/dev/null || true
gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true

if [[ $PIN == 1 ]] && command -v gsettings >/dev/null; then
    favorites=$(gsettings get org.gnome.shell favorite-apps)
    if [[ $favorites == "@as []" ]]; then
        gsettings set org.gnome.shell favorite-apps "['$APP.desktop']"
    elif [[ $favorites != *"'$APP.desktop'"* ]]; then
        gsettings set org.gnome.shell favorite-apps "${favorites%]*}, '$APP.desktop']"
    fi
fi

has_rules=0
for rule in /usr/lib/udev/rules.d/*gphoto2*.rules /etc/udev/rules.d/*gphoto2*.rules "/etc/udev/rules.d/60-$APP.rules"; do
    [[ -e $rule ]] && has_rules=1
done
if [[ $has_rules == 0 ]]; then
    echo "Внимание: не найдены правила udev для камер, без них нужен root. Установите их:"
    echo "  sudo install -m 644 '$SRC/packaging/linux/60-$APP.rules' /etc/udev/rules.d/"
    echo "  sudo udevadm control --reload && sudo udevadm trigger"
fi

echo "Готово: «Счётчик кадров» есть в меню приложений, команда — $APP."
