#!/usr/bin/env python3
"""
check_charger.py - Check charger wattage, voltage, current, and USB-C PD status.
"""

import os
import glob
import sys
import time

def read_sysfs(path):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return None

def main():
    print("========================================")
    print("       CHARGER & POWER STATUS           ")
    print("========================================")

    # 1. Check Power Supply class
    supplies = glob.glob("/sys/class/power_supply/*")
    online_chargers = []

    for ps in supplies:
        ps_name = os.path.basename(ps)
        ps_type = read_sysfs(f"{ps}/type")
        online = read_sysfs(f"{ps}/online")

        # Skip batteries
        if ps_type == "Battery" or "battery" in ps_name.lower():
            continue

        if online == "1":
            v_now = read_sysfs(f"{ps}/voltage_now")
            c_now = read_sysfs(f"{ps}/current_now")
            p_now = read_sysfs(f"{ps}/power_now")
            v_max = read_sysfs(f"{ps}/voltage_max")
            c_max = read_sysfs(f"{ps}/current_max")
            status = read_sysfs(f"{ps}/status")

            online_chargers.append({
                "name": ps_name,
                "type": ps_type,
                "status": status or "Connected",
                "voltage_uv": int(v_now) if v_now and v_now.isdigit() else None,
                "current_ua": int(c_now) if c_now and c_now.isdigit() else None,
                "power_uw": int(p_now) if p_now and p_now.isdigit() else None,
                "voltage_max_uv": int(v_max) if v_max and v_max.isdigit() else None,
                "current_max_ua": int(c_max) if c_max and c_max.isdigit() else None,
            })

    # 2. Check Type-C ports
    typec_info = []
    for port in sorted(glob.glob("/sys/class/typec/port*")):
        pname = os.path.basename(port)
        if "-" in pname or "." in pname:
            continue
        
        has_partner = os.path.exists(f"{port}/{pname}-partner")
        mode = read_sysfs(f"{port}/power_operation_mode") or "unknown"
        role = read_sysfs(f"{port}/power_role") or "unknown"
        cable = read_sysfs(f"{port}/{pname}-cable/plug_type") or "unknown"
        pd_rev = read_sysfs(f"{port}/usb_power_delivery_revision")

        if has_partner:
            typec_info.append({
                "port": pname,
                "mode": mode,
                "role": role,
                "cable": cable,
                "pd_rev": pd_rev,
            })

    # 3. Check Battery Status & Health
    bat_paths = sorted(glob.glob("/sys/class/power_supply/BAT*"))
    bat_info = None
    for bat_path in bat_paths:
        cap = read_sysfs(f"{bat_path}/capacity")
        if cap is None:
            continue

        def read_int(name):
            val = read_sysfs(f"{bat_path}/{name}")
            return int(val) if val and val.isdigit() else None

        e_now = read_int("energy_now")
        e_full = read_int("energy_full")
        e_design = read_int("energy_full_design")
        c_now = read_int("charge_now")
        c_full = read_int("charge_full")
        c_design = read_int("charge_full_design")
        v_now = read_int("voltage_now")
        v_design = read_int("voltage_min_design")
        p_now = read_int("power_now")
        cycles = read_int("cycle_count")

        health_pct = None
        if e_full and e_design:
            health_pct = (e_full / e_design) * 100.0
        elif c_full and c_design:
            health_pct = (c_full / c_design) * 100.0

        bat_info = {
            "name": os.path.basename(bat_path),
            "capacity": cap,
            "capacity_level": read_sysfs(f"{bat_path}/capacity_level"),
            "status": read_sysfs(f"{bat_path}/status") or "N/A",
            "model": read_sysfs(f"{bat_path}/model_name"),
            "manufacturer": read_sysfs(f"{bat_path}/manufacturer"),
            "technology": read_sysfs(f"{bat_path}/technology"),
            "cycle_count": cycles,
            "health_pct": health_pct,
            "energy_now_wh": (e_now / 1_000_000.0) if e_now is not None else None,
            "energy_full_wh": (e_full / 1_000_000.0) if e_full is not None else None,
            "energy_design_wh": (e_design / 1_000_000.0) if e_design is not None else None,
            "voltage_v": (v_now / 1_000_000.0) if v_now is not None else None,
            "voltage_design_v": (v_design / 1_000_000.0) if v_design is not None else None,
            "power_w": (p_now / 1_000_000.0) if p_now is not None else None,
        }
        break

    # Display results
    if not online_chargers and not typec_info:
        print("[!] No active charger detected.")
    else:
        for idx, chg in enumerate(online_chargers, 1):
            print(f"Charger Source       : {chg['name']} ({chg['type']})")
            print(f"Status               : {chg['status']}")

            # Voltage
            if chg['voltage_uv'] is not None:
                volts = chg['voltage_uv'] / 1_000_000.0
                print(f"Voltage              : {volts:.2f} V")
            else:
                volts = None
                print("Voltage              : Unknown / Not reported")

            # Current
            if chg['current_ua'] is not None:
                amps = chg['current_ua'] / 1_000_000.0
                print(f"Current              : {amps:.3f} A ({amps*1000:.1f} mA)")
            else:
                amps = None
                print("Current              : Unknown / Not reported")

            # Wattage
            if chg['power_uw'] is not None and chg['power_uw'] > 0:
                watts = chg['power_uw'] / 1_000_000.0
                print(f"Wattage              : {watts:.2f} W")
            elif volts is not None and amps is not None:
                watts = volts * amps
                print(f"Wattage              : {watts:.2f} W")
            else:
                print("Wattage              : Unknown")

            print("----------------------------------------")

    if typec_info:
        for t in typec_info:
            print(f"Type-C Port          : {t['port']}")
            print(f"Power Operation Mode : {t['mode']}")
            print(f"Plug / Cable Type    : {t['cable']}")
            print(f"Power Role           : {t['role']}")
            print("----------------------------------------")

    if bat_info:
        lvl_extra = f", {bat_info['capacity_level']}" if bat_info["capacity_level"] else ""
        print(f"Battery ({bat_info['name']})      : {bat_info['capacity']}% ({bat_info['status']}{lvl_extra})")
        model_parts = [p for p in (bat_info["model"], bat_info["manufacturer"], bat_info["technology"]) if p]
        if model_parts:
            print(f"Battery Model        : {' / '.join(model_parts)}")
        if bat_info["health_pct"] is not None:
            if bat_info["energy_full_wh"] is not None and bat_info["energy_design_wh"] is not None:
                print(
                    f"Battery Health       : {bat_info['health_pct']:.1f}% "
                    f"({bat_info['energy_full_wh']:.2f} Wh / {bat_info['energy_design_wh']:.2f} Wh design)"
                )
            else:
                print(f"Battery Health       : {bat_info['health_pct']:.1f}%")
        if bat_info["energy_now_wh"] is not None:
            print(f"Current Energy       : {bat_info['energy_now_wh']:.2f} Wh")
        if bat_info["cycle_count"] is not None:
            print(f"Cycle Count          : {bat_info['cycle_count']}")
        if bat_info["voltage_v"] is not None:
            v_str = f"{bat_info['voltage_v']:.2f} V"
            if bat_info["voltage_design_v"] is not None:
                v_str += f" (min design {bat_info['voltage_design_v']:.2f} V)"
            print(f"Battery Voltage      : {v_str}")
        if bat_info["power_w"] is not None:
            print(f"Battery Power Rate   : {bat_info['power_w']:.2f} W")

    print("========================================")

    # Explanation if connected to a 5V / USB-A port
    if online_chargers:
        chg = online_chargers[0]
        v = (chg['voltage_uv'] / 1e6) if chg['voltage_uv'] else 0
        if 4.5 <= v <= 5.5 and (t['mode'] == 'default' if typec_info else True):
            print("\n[NOTE ON 5V / 2.4A CAR CHARGERS]:")
            print("  Even if the car charger port is physically rated for 5V @ 2.4A (12W),")
            print("  connecting via a USB-A to USB-C cable uses a standard 56kΩ pull-up resistor.")
            print("  This signals legacy 'Default USB Power' (5V @ 100mA-500mA, ~0.5W-2.5W) to the")
            print("  laptop's USB-C controller because laptops cannot negotiate Apple 2.4A / BC1.2.")
            print("  To charge this laptop in a car, use a 12V car adapter with a dedicated")
            print("  USB-C Power Delivery (PD) port (rated 45W - 65W or higher).")
            print("========================================")

if __name__ == "__main__":
    main()
