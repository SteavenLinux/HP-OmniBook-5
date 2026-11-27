#!/usr/bin/env python3
"""
charger_notify.py - Monitor charger connections and send a desktop notification
with the negotiated wattage, voltage, and current.
"""

import argparse
import glob
import os
import select
import shutil
import subprocess
import sys
import time


DEBOUNCE_SECONDS = 1.0


def read_sysfs(path):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return None


def parse_int(val):
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def get_online_chargers():
    """Return a dict of {ps_name: info_dict} for all currently online non-battery supplies."""
    chargers = {}
    for ps in sorted(glob.glob("/sys/class/power_supply/*")):
        ps_name = os.path.basename(ps)
        ps_type = read_sysfs(f"{ps}/type")
        if ps_type == "Battery" or "battery" in ps_name.lower():
            continue

        online = read_sysfs(f"{ps}/online")
        if online != "1":
            continue

        v_now = parse_int(read_sysfs(f"{ps}/voltage_now"))
        c_now = parse_int(read_sysfs(f"{ps}/current_now"))
        p_now = parse_int(read_sysfs(f"{ps}/power_now"))
        v_max = parse_int(read_sysfs(f"{ps}/voltage_max"))
        c_max = parse_int(read_sysfs(f"{ps}/current_max"))
        status = read_sysfs(f"{ps}/status") or "Connected"

        volts = (v_now / 1_000_000.0) if v_now is not None else None
        amps = (c_now / 1_000_000.0) if c_now is not None else None

        watts = None
        if p_now is not None and p_now > 0:
            watts = p_now / 1_000_000.0
        elif volts is not None and amps is not None and (volts * amps) > 0:
            watts = volts * amps
        elif v_max is not None and c_max is not None and (v_max * c_max) > 0:
            volts = volts if volts is not None else (v_max / 1_000_000.0)
            amps = amps if amps is not None else (c_max / 1_000_000.0)
            watts = (v_max / 1_000_000.0) * (c_max / 1_000_000.0)

        chargers[ps_name] = {
            "name": ps_name,
            "type": ps_type or "Unknown",
            "status": status,
            "volts": volts,
            "amps": amps,
            "watts": watts,
        }
    return chargers


def get_battery_summary():
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        cap = read_sysfs(f"{bat}/capacity")
        status = read_sysfs(f"{bat}/status")
        if cap is not None:
            return f"Battery: {cap}% ({status or 'N/A'})"
    return None


def format_watts(watts):
    if watts is None:
        return None
    if abs(watts - round(watts)) < 0.05:
        return f"{round(watts)} W"
    return f"{watts:.1f} W"


def pick_primary_charger(chargers):
    """Prefer a charger that reports wattage (e.g. USB-C PD) over generic ADP1."""
    if not chargers:
        return None
    with_watts = [c for c in chargers.values() if c["watts"] is not None]
    if with_watts:
        return max(with_watts, key=lambda c: c["watts"])
    return next(iter(chargers.values()))


def send_notification(charger, battery_summary=None):
    watt_str = format_watts(charger["watts"])
    if watt_str:
        title = f"Charger Connected: {watt_str}"
    else:
        title = f"Charger Connected ({charger['type']})"

    details = []
    if charger["volts"] is not None and charger["amps"] is not None:
        details.append(f"{charger['volts']:.2f} V · {charger['amps']:.2f} A")
    elif charger["volts"] is not None:
        details.append(f"{charger['volts']:.2f} V")
    details.append(f"Source: {charger['name']}")
    if battery_summary:
        details.append(battery_summary)

    body = "\n".join(details)

    if shutil.which("notify-send"):
        try:
            subprocess.run(
                [
                    "notify-send",
                    "-a",
                    "Charger Monitor",
                    "-i",
                    "ac-adapter",
                    title,
                    body,
                ],
                check=False,
            )
            return
        except Exception as e:
            print(f"[warn] notify-send failed: {e}", file=sys.stderr)

    print(f"{title} — {body}")


def monitor_udev():
    """Watch power_supply udev events and notify on new charger connection."""
    if not shutil.which("udevadm"):
        print("Error: udevadm not found.", file=sys.stderr)
        sys.exit(1)

    known_online = get_online_chargers()
    last_notified_watts = None
    primary = pick_primary_charger(known_online)
    if primary:
        last_notified_watts = primary["watts"]

    proc = subprocess.Popen(
        ["udevadm", "monitor", "--udev", "--subsystem-match=power_supply"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )

    try:
        while True:
            ready, _, _ = select.select([proc.stdout], [], [])
            if not ready:
                continue

            line = proc.stdout.readline()
            if not line:
                break

            # Debounce burst of udev events while USB-C PD negotiates voltage/current
            deadline = time.monotonic() + DEBOUNCE_SECONDS
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                r, _, _ = select.select([proc.stdout], [], [], remaining)
                if r:
                    if not proc.stdout.readline():
                        break
                else:
                    break

            current = get_online_chargers()
            newly_connected = set(current.keys()) - set(known_online.keys())
            primary = pick_primary_charger(current)

            if not current:
                last_notified_watts = None
            elif newly_connected:
                if primary:
                    send_notification(primary, get_battery_summary())
                    last_notified_watts = primary["watts"]
            elif primary and primary["watts"] is not None:
                # Notify if PD wattage changed significantly after initial plug-in
                if last_notified_watts is None or abs(primary["watts"] - last_notified_watts) >= 2.0:
                    send_notification(primary, get_battery_summary())
                    last_notified_watts = primary["watts"]

            known_online = current
    finally:
        proc.terminate()
        proc.wait()


def main():
    parser = argparse.ArgumentParser(
        description="Send a desktop notification with charger wattage when a charger is connected."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Check currently connected charger and send a notification immediately, then exit.",
    )
    args = parser.parse_args()

    if args.once:
        chargers = get_online_chargers()
        primary = pick_primary_charger(chargers)
        if not primary:
            if shutil.which("notify-send"):
                subprocess.run(
                    ["notify-send", "-a", "Charger Monitor", "-i", "battery", "No Charger Connected", "Running on battery."],
                    check=False,
                )
            else:
                print("No charger connected.")
        else:
            send_notification(primary, get_battery_summary())
        return

    try:
        monitor_udev()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
