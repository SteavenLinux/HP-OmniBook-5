#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"

systemctl --user disable --now charger-notify.service 2>/dev/null || true

rm -f \
    "${SYSTEMD_USER_DIR}/charger-notify.service" \
    "${APP_DIR}/check-charger.desktop" \
    "${BIN_DIR}/check_charger.py" \
    "${BIN_DIR}/check_charger_gui.py" \
    "${BIN_DIR}/charger_notify.py"

systemctl --user daemon-reload 2>/dev/null || true

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
fi

echo "Uninstalled Check Charger."
