#!/usr/bin/env python3
"""Sync HP OmniBook 5 Flip speaker and mic mute LEDs with PipeWire state.

This daemon listens for PipeWire sink/source events via ``pactl subscribe`` and
systemd-logind resume events via ``gdbus monitor``, then updates the Realtek
HDA codec LEDs directly through ``/dev/snd/hwC0D0`` ioctl verbs:

- Speaker mute LED: Realtek processing coefficient index ``0x0B``, bit ``0x0008``.
- Mic mute LED: AFG GPIO bit ``0x04`` (active-low: 0 = LED on, 1 = LED off).
"""

import fcntl
import os
import struct
import subprocess
import sys
import threading
import time

HWDEP_DEV = "/dev/snd/hwC0D0"
# Linux SNDRV_HDA_IOCTL_VERB_WRITE (_IOWR('H', 0x11, struct snd_hda_ioctl_verb))
HDA_IOCTL_VERB_WRITE = 0xC0084811

# HDA node IDs
NID_AFG = 0x01
NID_COEF = 0x20

# HDA verbs
VERB_SET_PROC_COEF = 0x400
VERB_SET_COEF_INDEX = 0x500
VERB_GET_PROC_COEF = 0xC00

VERB_SET_GPIO_DATA = 0x715
VERB_SET_GPIO_MASK = 0x716
VERB_SET_GPIO_DIR = 0x717
VERB_GET_GPIO_DATA = 0xF15
VERB_GET_GPIO_MASK = 0xF16
VERB_GET_GPIO_DIR = 0xF17

# Codec-specific LED bitmasks
COEF_MUTE_LED_IDX = 0x0B
COEF_MUTE_LED_BIT = 0x0008
GPIO_MICMUTE_BIT = 0x04

MIC_SYSFS_TRIGGER = "/sys/class/leds/hda::micmute/trigger"

TARGET_UID = int(os.environ.get("HP_LED_UID", "1000"))
TARGET_GID = int(os.environ.get("HP_LED_GID", "1000"))
PIPEWIRE_ENV = {
    "XDG_RUNTIME_DIR": f"/run/user/{TARGET_UID}",
    "PATH": "/usr/local/bin:/usr/bin:/bin",
}

_lock = threading.Lock()


def hda_verb(fd: int, nid: int, verb: int, param: int) -> int:
    """Send a raw HDA verb to the codec via hwdep ioctl and return its response."""
    if verb in (VERB_SET_PROC_COEF, VERB_SET_COEF_INDEX):
        cmd = ((nid & 0xFF) << 24) | ((verb & 0xF00) << 8) | (param & 0xFFFF)
    else:
        cmd = ((nid & 0xFF) << 24) | ((verb & 0xFFF) << 8) | (param & 0xFF)

    buf = bytearray(struct.pack("<II", cmd, 0))
    fcntl.ioctl(fd, HDA_IOCTL_VERB_WRITE, buf)
    return struct.unpack("<II", buf)[1]


def is_muted(target: str) -> bool | None:
    """Query PipeWire mute state for a WirePlumber target (e.g. @DEFAULT_AUDIO_SINK@)."""
    res = subprocess.run(
        ["wpctl", "get-volume", target],
        capture_output=True,
        text=True,
        user=TARGET_UID,
        group=TARGET_GID,
        env=PIPEWIRE_ENV,
        check=False,
    )
    if res.returncode != 0:
        return None
    return "[MUTED]" in res.stdout


def disable_kernel_mic_trigger() -> None:
    """Disable the kernel LED trigger so it does not overwrite manual GPIO updates."""
    try:
        with open(MIC_SYSFS_TRIGGER, "w", encoding="utf-8") as f:
            f.write("none\n")
    except OSError:
        pass


def sync_leds() -> None:
    """Read current PipeWire mute states and apply them to the HDA codec LEDs."""
    spk_muted = is_muted("@DEFAULT_AUDIO_SINK@")
    mic_muted = is_muted("@DEFAULT_AUDIO_SOURCE@")
    if spk_muted is None and mic_muted is None:
        return

    with _lock:
        try:
            fd = os.open(HWDEP_DEV, os.O_RDWR)
        except OSError as exc:
            print(f"Failed to open {HWDEP_DEV}: {exc}", file=sys.stderr, flush=True)
            return

        try:
            if spk_muted is not None:
                hda_verb(fd, NID_COEF, VERB_SET_COEF_INDEX, COEF_MUTE_LED_IDX)
                cur = hda_verb(fd, NID_COEF, VERB_GET_PROC_COEF, 0)
                target = (
                    (cur | COEF_MUTE_LED_BIT)
                    if spk_muted
                    else (cur & ~COEF_MUTE_LED_BIT)
                )
                if target != cur:
                    hda_verb(fd, NID_COEF, VERB_SET_COEF_INDEX, COEF_MUTE_LED_IDX)
                    hda_verb(fd, NID_COEF, VERB_SET_PROC_COEF, target)

            if mic_muted is not None:
                mask = hda_verb(fd, NID_AFG, VERB_GET_GPIO_MASK, 0)
                if (mask & GPIO_MICMUTE_BIT) == 0:
                    hda_verb(fd, NID_AFG, VERB_SET_GPIO_MASK, mask | GPIO_MICMUTE_BIT)

                gdir = hda_verb(fd, NID_AFG, VERB_GET_GPIO_DIR, 0)
                if (gdir & GPIO_MICMUTE_BIT) == 0:
                    hda_verb(fd, NID_AFG, VERB_SET_GPIO_DIR, gdir | GPIO_MICMUTE_BIT)

                data = hda_verb(fd, NID_AFG, VERB_GET_GPIO_DATA, 0)
                # Mic mute LED GPIO is active-low: 0 = LED on (muted), 1 = LED off (unmuted).
                target_data = (
                    (data & ~GPIO_MICMUTE_BIT)
                    if mic_muted
                    else (data | GPIO_MICMUTE_BIT)
                )
                if target_data != data:
                    hda_verb(fd, NID_AFG, VERB_SET_GPIO_DATA, target_data)
        finally:
            os.close(fd)


def watch_resume() -> None:
    """Re-apply LED state after system suspend/resume."""
    while True:
        proc = subprocess.Popen(
            [
                "gdbus",
                "monitor",
                "--system",
                "--dest",
                "org.freedesktop.login1",
                "--object-path",
                "/org/freedesktop/login1",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            if "PrepareForSleep (false,)" in line:
                time.sleep(1.0)
                disable_kernel_mic_trigger()
                sync_leds()
        proc.wait()
        time.sleep(2.0)


def main() -> int:
    disable_kernel_mic_trigger()
    sync_leds()
    threading.Thread(target=watch_resume, daemon=True).start()

    while True:
        proc = subprocess.Popen(
            ["pactl", "subscribe"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            user=TARGET_UID,
            group=TARGET_GID,
            env=PIPEWIRE_ENV,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            if " on sink " in line or " on source " in line or " on server " in line:
                sync_leds()
        proc.wait()
        time.sleep(2.0)


if __name__ == "__main__":
    raise SystemExit(main())
