#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"

PKGS="libratbag openrgb pyside6 python-evdev python-dbus-next python-pytest noise-suppression-for-voice"
RULE=/etc/udev/rules.d/70-logitech-kontrol.rules

# Yönetici işleri tek parola sorusuyla; eksik bir şey yoksa hiç sorulmaz
if ! pacman -Qq $PKGS >/dev/null 2>&1 || ! cmp -s "$ROOT/system/70-logitech-kontrol.rules" "$RULE"; then
  pkexec sh -ec '
    pacman -Qq $2 >/dev/null 2>&1 || pacman -S --needed --noconfirm $2
    install -m644 "$1/system/70-logitech-kontrol.rules" /etc/udev/rules.d/
    echo uinput > /etc/modules-load.d/logitech-kontrol.conf
    modprobe uinput
    udevadm control --reload
    udevadm trigger --subsystem-match=input --subsystem-match=hidraw --subsystem-match=misc
  ' sh "$ROOT" "$PKGS"
fi

mkdir -p "$CONF/systemd/user" "$CONF/autostart" "$DATA/applications"
sed "s|@ROOT@|$ROOT|g" "$ROOT/system/lgk.service" > "$CONF/systemd/user/lgk.service"
sed "s|@ROOT@|$ROOT|g; s|@ARGS@||" "$ROOT/system/logitech-kontrol.desktop" > "$DATA/applications/logitech-kontrol.desktop"
sed "s|@ROOT@|$ROOT|g; s|@ARGS@|--tepsi|" "$ROOT/system/logitech-kontrol.desktop" > "$CONF/autostart/logitech-kontrol.desktop"
mkdir -p "$DATA/kwin/scripts/logitech-kontrol"
cp -r "$ROOT/kwin/." "$DATA/kwin/scripts/logitech-kontrol/"
if command -v kwriteconfig6 >/dev/null; then
  kwriteconfig6 --file kwinrc --group Plugins --key logitech-kontrolEnabled true
  qdbus6 org.kde.KWin /KWin reconfigure || true
fi

systemctl --user daemon-reload
systemctl --user enable lgk.service
systemctl --user restart lgk.service
echo "Kurulum tamam."
