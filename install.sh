#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"

# Yönetici işleri tek parola sorusuyla
pkexec sh -ec '
  pacman -S --needed --noconfirm libratbag openrgb pyside6 python-evdev python-dbus-next python-pytest noise-suppression-for-voice
  install -m644 "$1/system/70-logitech-kontrol.rules" /etc/udev/rules.d/
  echo uinput > /etc/modules-load.d/logitech-kontrol.conf
  modprobe uinput
  udevadm control --reload
  udevadm trigger --subsystem-match=input --subsystem-match=hidraw --subsystem-match=misc
' sh "$ROOT"

mkdir -p "$CONF/systemd/user" "$CONF/autostart" "$DATA/applications"
sed "s|@ROOT@|$ROOT|g" "$ROOT/system/lgk.service" > "$CONF/systemd/user/lgk.service"
sed "s|@ROOT@|$ROOT|g; s|@ARGS@||" "$ROOT/system/logitech-kontrol.desktop" > "$DATA/applications/logitech-kontrol.desktop"
sed "s|@ROOT@|$ROOT|g; s|@ARGS@|--tepsi|" "$ROOT/system/logitech-kontrol.desktop" > "$CONF/autostart/logitech-kontrol.desktop"
systemctl --user daemon-reload
systemctl --user enable lgk.service
systemctl --user restart lgk.service
echo "Kurulum tamam."
