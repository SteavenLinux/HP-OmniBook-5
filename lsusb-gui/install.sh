#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"

usage() {
    cat <<EOF
Usage: $(basename "$0")

Install USB Devices (lsusb GUI) and its desktop launcher
into ~/.local/bin and ~/.local/share/applications.

Options:
  -h, --help      Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 1
            ;;
    esac
done

mkdir -p "${BIN_DIR}" "${APP_DIR}"

install -m 755 "${SCRIPT_DIR}/lsusb-gui" "${BIN_DIR}/lsusb-gui"
install -m 644 "${SCRIPT_DIR}/usb_info.py" "${BIN_DIR}/usb_info.py"

install -m 644 "${SCRIPT_DIR}/lsusb-gui.desktop" "${APP_DIR}/lsusb-gui.desktop"
sed -i "s|^Exec=.*|Exec=/usr/bin/python3 ${BIN_DIR}/lsusb-gui|" "${APP_DIR}/lsusb-gui.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
fi

echo "Installed lsusb-gui to ${BIN_DIR} and ${APP_DIR}/lsusb-gui.desktop."
