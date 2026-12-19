#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
SYSTEMD_USER_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"

WITH_NOTIFY=false

usage() {
    cat <<EOF
Usage: $(basename "$0") [--with-notify]

Install Check Charger CLI, GTK4/libadwaita GUI, and desktop launcher
into ~/.local/bin and ~/.local/share/applications.

Options:
  --with-notify   Also install and enable charger-notify.service (user systemd unit)
  -h, --help      Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --with-notify)
            WITH_NOTIFY=true
            shift
            ;;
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

install -m 755 "${SCRIPT_DIR}/check_charger.py" "${BIN_DIR}/check_charger.py"
install -m 755 "${SCRIPT_DIR}/check_charger_gui.py" "${BIN_DIR}/check_charger_gui.py"
install -m 755 "${SCRIPT_DIR}/charger_notify.py" "${BIN_DIR}/charger_notify.py"

install -m 644 "${SCRIPT_DIR}/check-charger.desktop" "${APP_DIR}/check-charger.desktop"
sed -i "s|^Exec=.*|Exec=${BIN_DIR}/check_charger_gui.py|" "${APP_DIR}/check-charger.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
fi

if [[ "${WITH_NOTIFY}" == "true" ]]; then
    mkdir -p "${SYSTEMD_USER_DIR}"
    install -m 644 "${SCRIPT_DIR}/charger-notify.service" "${SYSTEMD_USER_DIR}/charger-notify.service"
    systemctl --user daemon-reload
    systemctl --user reenable charger-notify.service
    systemctl --user restart charger-notify.service
    echo "Enabled charger-notify.service."
fi

echo "Installed Check Charger to ${BIN_DIR} and ${APP_DIR}/check-charger.desktop."
