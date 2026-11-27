#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DEST="/usr/local/bin/hp-audio-leds.py"
SERVICE_DEST="/etc/systemd/system/hp-audio-leds.service"

usage() {
    cat <<EOF
Usage: $(basename "$0") [--user USERNAME]

Install and enable hp-audio-leds.service to sync speaker and mic mute LEDs
with PipeWire on the HP OmniBook 5 Flip.

Options:
  --user USERNAME   Desktop user running PipeWire (defaults to \$SUDO_USER or UID 1000)
  -h, --help        Show this help message
EOF
}

TARGET_USER=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --user)
            [[ $# -ge 2 ]] || { echo "Missing value for --user" >&2; exit 1; }
            TARGET_USER="$2"
            shift 2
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

if [[ ${EUID} -ne 0 ]]; then
    if [[ -n "${TARGET_USER}" ]]; then
        exec sudo "$0" --user "${TARGET_USER}"
    else
        exec sudo "$0"
    fi
fi

if [[ -z "${TARGET_USER}" ]]; then
    if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
        TARGET_USER="${SUDO_USER}"
    else
        TARGET_USER="$(id -nu 1000 2>/dev/null || true)"
    fi
fi

if [[ -z "${TARGET_USER}" ]] || ! id "${TARGET_USER}" >/dev/null 2>&1; then
    echo "Could not determine desktop user. Re-run with --user <username>." >&2
    exit 1
fi

TARGET_UID="$(id -u "${TARGET_USER}")"
TARGET_GID="$(id -g "${TARGET_USER}")"

install -m 755 "${SCRIPT_DIR}/hp-audio-leds.py" "${BIN_DEST}"
install -m 644 "${SCRIPT_DIR}/hp-audio-leds.service" "${SERVICE_DEST}"

sed -i \
    -e "s/^Environment=HP_LED_UID=.*/Environment=HP_LED_UID=${TARGET_UID}/" \
    -e "s/^Environment=HP_LED_GID=.*/Environment=HP_LED_GID=${TARGET_GID}/" \
    "${SERVICE_DEST}"

systemctl daemon-reload
systemctl enable --now hp-audio-leds.service

echo "Installed and started hp-audio-leds.service for user '${TARGET_USER}' (UID=${TARGET_UID}, GID=${TARGET_GID})."
