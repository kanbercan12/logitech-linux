#!/usr/bin/env bash
set -euo pipefail
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
systemctl --user disable --now lgk.service || true
rm -f "$CONF/systemd/user/lgk.service" "$CONF/autostart/logitech-kontrol.desktop" "$DATA/applications/logitech-kontrol.desktop"
rm -rf "$DATA/kwin/scripts/logitech-kontrol"
command -v kwriteconfig6 >/dev/null && kwriteconfig6 --file kwinrc --group Plugins --key logitech-kontrolEnabled --delete || true
qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
pkexec rm -f /etc/udev/rules.d/70-logitech-kontrol.rules /etc/modules-load.d/logitech-kontrol.conf
echo "Kaldırıldı. Paketler ve ~/.config/logitech-kontrol duruyor."
