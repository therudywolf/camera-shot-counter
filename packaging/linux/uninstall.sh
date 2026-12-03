#!/usr/bin/env bash
# Removes what install.sh put into the home folder. User camera profiles
# in ~/.config/camera-shot-counter are kept.
set -euo pipefail

APP=camera-shot-counter
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"

rm -rf "${DATA:?}/$APP"
rm -f "$HOME/.local/bin/$APP" "$DATA/applications/$APP.desktop" \
      "$DATA/icons/hicolor/scalable/apps/$APP.svg" "$DATA/icons/hicolor/256x256/apps/$APP.png"

if command -v gsettings >/dev/null; then
    favorites=$(gsettings get org.gnome.shell favorite-apps)
    if [[ $favorites == *"'$APP.desktop'"* ]]; then
        cleaned=$(sed -e "s/, '$APP.desktop'//" -e "s/'$APP.desktop', //" -e "s/'$APP.desktop'//" <<<"$favorites")
        gsettings set org.gnome.shell favorite-apps "$cleaned"
    fi
fi
update-desktop-database -q "$DATA/applications" 2>/dev/null || true
echo "Счётчик кадров удалён."
