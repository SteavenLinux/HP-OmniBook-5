#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    exec sudo "$0" "$@"
fi

systemctl disable --now hp-audio-leds.service 2>/dev/null || true

rm -f \
    /etc/systemd/system/hp-audio-leds.service \
    /usr/local/bin/hp-audio-leds.py

systemctl daemon-reload

echo "Removed hp-audio-leds.service and /usr/local/bin/hp-audio-leds.py."
