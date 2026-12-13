#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"

rm -f \
    "${APP_DIR}/lsusb-gui.desktop" \
    "${BIN_DIR}/lsusb-gui" \
    "${BIN_DIR}/usb_info.py"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
fi

echo "Uninstalled lsusb-gui."
