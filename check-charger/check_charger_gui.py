#!/usr/bin/env python3
"""
check_charger_gui.py - GTK4 / libadwaita GUI for check_charger.py.
Displays charger wattage, voltage, current, USB-C PD port status, and battery level.
"""

import argparse
import glob
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk


REFRESH_INTERVAL_SECONDS = 2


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


def collect_power_data():
    """Collect online chargers, connected Type-C ports, and battery status."""
    online_chargers = []
    for ps in sorted(glob.glob("/sys/class/power_supply/*")):
        ps_name = os.path.basename(ps)
        ps_type = read_sysfs(f"{ps}/type")
        if ps_type == "Battery" or "battery" in ps_name.lower():
            continue

        if read_sysfs(f"{ps}/online") != "1":
            continue

        v_uv = parse_int(read_sysfs(f"{ps}/voltage_now"))
        c_ua = parse_int(read_sysfs(f"{ps}/current_now"))
        p_uw = parse_int(read_sysfs(f"{ps}/power_now"))
        v_max_uv = parse_int(read_sysfs(f"{ps}/voltage_max"))
        c_max_ua = parse_int(read_sysfs(f"{ps}/current_max"))
        status = read_sysfs(f"{ps}/status") or "Connected"

        volts = (v_uv / 1_000_000.0) if v_uv is not None else None
        amps = (c_ua / 1_000_000.0) if c_ua is not None else None

        watts = None
        if p_uw is not None and p_uw > 0:
            watts = p_uw / 1_000_000.0
        elif volts is not None and amps is not None and (volts * amps) > 0:
            watts = volts * amps
        elif v_max_uv is not None and c_max_ua is not None and (v_max_uv * c_max_ua) > 0:
            volts = volts if volts is not None else (v_max_uv / 1_000_000.0)
            amps = amps if amps is not None else (c_max_ua / 1_000_000.0)
            watts = (v_max_uv / 1_000_000.0) * (c_max_ua / 1_000_000.0)

        online_chargers.append(
            {
                "name": ps_name,
                "type": ps_type or "Unknown",
                "status": status,
                "volts": volts,
                "amps": amps,
                "watts": watts,
            }
        )

    typec_ports = []
    for port in sorted(glob.glob("/sys/class/typec/port*")):
        pname = os.path.basename(port)
        if "-" in pname or "." in pname:
            continue
        if not os.path.exists(f"{port}/{pname}-partner"):
            continue

        typec_ports.append(
            {
                "port": pname,
                "mode": read_sysfs(f"{port}/power_operation_mode") or "unknown",
                "role": read_sysfs(f"{port}/power_role") or "unknown",
                "cable": read_sysfs(f"{port}/{pname}-cable/plug_type") or "unknown",
                "pd_rev": read_sysfs(f"{port}/usb_power_delivery_revision"),
            }
        )

    battery = None
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        cap = parse_int(read_sysfs(f"{bat}/capacity"))
        if cap is not None:
            e_now = parse_int(read_sysfs(f"{bat}/energy_now"))
            e_full = parse_int(read_sysfs(f"{bat}/energy_full"))
            e_design = parse_int(read_sysfs(f"{bat}/energy_full_design"))
            c_full = parse_int(read_sysfs(f"{bat}/charge_full"))
            c_design = parse_int(read_sysfs(f"{bat}/charge_full_design"))
            v_now = parse_int(read_sysfs(f"{bat}/voltage_now"))
            v_design = parse_int(read_sysfs(f"{bat}/voltage_min_design"))
            p_now = parse_int(read_sysfs(f"{bat}/power_now"))

            health_pct = None
            if e_full and e_design:
                health_pct = (e_full / e_design) * 100.0
            elif c_full and c_design:
                health_pct = (c_full / c_design) * 100.0

            battery = {
                "name": os.path.basename(bat),
                "capacity": cap,
                "capacity_level": read_sysfs(f"{bat}/capacity_level"),
                "status": read_sysfs(f"{bat}/status") or "N/A",
                "model": read_sysfs(f"{bat}/model_name"),
                "manufacturer": read_sysfs(f"{bat}/manufacturer"),
                "technology": read_sysfs(f"{bat}/technology"),
                "cycle_count": parse_int(read_sysfs(f"{bat}/cycle_count")),
                "health_pct": health_pct,
                "energy_now_wh": (e_now / 1_000_000.0) if e_now is not None else None,
                "energy_full_wh": (e_full / 1_000_000.0) if e_full is not None else None,
                "energy_design_wh": (e_design / 1_000_000.0) if e_design is not None else None,
                "voltage_v": (v_now / 1_000_000.0) if v_now is not None else None,
                "voltage_design_v": (v_design / 1_000_000.0) if v_design is not None else None,
                "power_w": (p_now / 1_000_000.0) if p_now is not None else None,
            }
            break

    return {
        "chargers": online_chargers,
        "typec_ports": typec_ports,
        "battery": battery,
    }


def make_info_row(title, value):
    row = Adw.ActionRow(title=title)
    label = Gtk.Label(label=value, xalign=1.0)
    label.add_css_class("dim-label")
    label.set_selectable(True)
    row.add_suffix(label)
    return row


class ChargerWindow(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Charger & Power Status")
        self.set_default_size(520, 620)
        self.set_icon_name("battery-good-charging")

        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        self.stack = Adw.ViewStack()

        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)

        refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh now")
        refresh_btn.connect("clicked", lambda *_: self.refresh())
        header.pack_end(refresh_btn)
        toolbar_view.add_top_bar(header)

        self.charger_box = self._make_page("charger", "Charger", "ac-adapter-symbolic")
        self.battery_box = self._make_page("battery", "Battery", "battery-symbolic")
        toolbar_view.set_content(self.stack)

        self.refresh()
        GLib.timeout_add_seconds(REFRESH_INTERVAL_SECONDS, self._on_timer)

    def _make_page(self, name, title, icon_name):
        scrolled = Gtk.ScrolledWindow(vexpand=True)
        clamp = Adw.Clamp(maximum_size=640, margin_top=16, margin_bottom=24, margin_start=16, margin_end=16)
        scrolled.set_child(clamp)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        clamp.set_child(box)
        page = self.stack.add_titled(scrolled, name, title)
        page.set_icon_name(icon_name)
        return box

    def _on_timer(self):
        self.refresh()
        return True

    def _clear_box(self, box):
        child = box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            box.remove(child)
            child = next_child

    def refresh(self):
        self._clear_box(self.charger_box)
        self._clear_box(self.battery_box)
        data = collect_power_data()
        self._populate_charger_page(data["chargers"], data["typec_ports"])
        self._populate_battery_page(data["battery"])

    def _populate_charger_page(self, chargers, typec_ports):
        # Summary hero card
        with_watts = [c for c in chargers if c["watts"] is not None]
        primary = max(with_watts, key=lambda c: c["watts"]) if with_watts else (chargers[0] if chargers else None)

        hero_group = Adw.PreferencesGroup()
        if primary:
            watt_text = f"{primary['watts']:.2f} W" if primary["watts"] is not None else "Connected (Wattage unknown)"
            subtitle_parts = [f"{primary['name']} ({primary['type']})"]
            if primary["volts"] is not None and primary["amps"] is not None:
                subtitle_parts.append(f"{primary['volts']:.2f} V · {primary['amps']:.3f} A")
            hero_row = Adw.ActionRow(title=watt_text, subtitle=" — ".join(subtitle_parts))
            hero_row.add_prefix(Gtk.Image.new_from_icon_name("ac-adapter-symbolic"))
            hero_row.add_css_class("title-2")
        else:
            hero_row = Adw.ActionRow(title="No Active Charger", subtitle="Running on battery power")
            hero_row.add_prefix(Gtk.Image.new_from_icon_name("battery-symbolic"))
        hero_group.add(hero_row)
        self.charger_box.append(hero_group)

        # Low-power 5V USB-A warning
        if primary and primary["volts"] is not None and 4.5 <= primary["volts"] <= 5.5:
            if not typec_ports or any(t["mode"] == "default" for t in typec_ports):
                note_group = Adw.PreferencesGroup(title="5V / Default USB Power Note")
                note_row = Adw.ActionRow(
                    title="Limited to Default USB Power (~0.5W–2.5W)",
                    subtitle=(
                        "USB-A to USB-C cables signal legacy 5V power via a 56kΩ resistor. "
                        "Use a dedicated USB-C Power Delivery (PD) charger (45W–65W+) for full-speed charging."
                    ),
                )
                note_row.add_prefix(Gtk.Image.new_from_icon_name("dialog-warning-symbolic"))
                note_group.add(note_row)
                self.charger_box.append(note_group)

        # Charger sources
        if chargers:
            chg_group = Adw.PreferencesGroup(title="Charger Sources")
            for chg in chargers:
                expander = Adw.ExpanderRow(
                    title=f"{chg['name']} ({chg['type']})",
                    subtitle=f"{chg['watts']:.2f} W" if chg["watts"] is not None else chg["status"],
                )
                expander.set_expanded(True)
                expander.add_row(make_info_row("Status", chg["status"]))
                expander.add_row(
                    make_info_row("Voltage", f"{chg['volts']:.2f} V" if chg["volts"] is not None else "Unknown")
                )
                expander.add_row(
                    make_info_row(
                        "Current",
                        f"{chg['amps']:.3f} A ({chg['amps'] * 1000:.1f} mA)"
                        if chg["amps"] is not None
                        else "Unknown",
                    )
                )
                expander.add_row(
                    make_info_row("Wattage", f"{chg['watts']:.2f} W" if chg["watts"] is not None else "Unknown")
                )
                chg_group.add(expander)
            self.charger_box.append(chg_group)

        # Type-C ports
        if typec_ports:
            tc_group = Adw.PreferencesGroup(title="USB Type-C Ports")
            for t in typec_ports:
                expander = Adw.ExpanderRow(title=t["port"], subtitle=f"Mode: {t['mode']} · Role: {t['role']}")
                expander.set_expanded(True)
                expander.add_row(make_info_row("Power Operation Mode", t["mode"]))
                expander.add_row(make_info_row("Power Role", t["role"]))
                expander.add_row(make_info_row("Plug / Cable Type", t["cable"]))
                if t["pd_rev"]:
                    expander.add_row(make_info_row("USB PD Revision", t["pd_rev"]))
                tc_group.add(expander)
            self.charger_box.append(tc_group)

    def _populate_battery_page(self, battery):
        if not battery:
            empty_group = Adw.PreferencesGroup()
            empty_row = Adw.ActionRow(title="No Battery Detected", subtitle="No BAT* power supply found in sysfs")
            empty_row.add_prefix(Gtk.Image.new_from_icon_name("battery-missing-symbolic"))
            empty_group.add(empty_row)
            self.battery_box.append(empty_group)
            return

        # Battery summary hero card
        hero_group = Adw.PreferencesGroup()
        subtitle_parts = [battery["status"]]
        if battery["capacity_level"]:
            subtitle_parts.append(battery["capacity_level"])
        if battery["health_pct"] is not None:
            subtitle_parts.append(f"Health {battery['health_pct']:.1f}%")

        hero_row = Adw.ActionRow(
            title=f"{battery['name']} — {battery['capacity']}%",
            subtitle=" · ".join(subtitle_parts),
        )
        hero_row.add_prefix(Gtk.Image.new_from_icon_name("battery-symbolic"))
        hero_row.add_css_class("title-2")
        level = Gtk.LevelBar(min_value=0, max_value=100, value=battery["capacity"], valign=Gtk.Align.CENTER)
        level.set_size_request(140, -1)
        hero_row.add_suffix(level)
        hero_group.add(hero_row)
        self.battery_box.append(hero_group)

        # Health & Capacity
        health_group = Adw.PreferencesGroup(title="Health & Capacity")
        if battery["health_pct"] is not None:
            if battery["energy_full_wh"] is not None and battery["energy_design_wh"] is not None:
                health_str = (
                    f"{battery['health_pct']:.1f}% "
                    f"({battery['energy_full_wh']:.2f} / {battery['energy_design_wh']:.2f} Wh)"
                )
            else:
                health_str = f"{battery['health_pct']:.1f}%"
            health_group.add(make_info_row("Battery Health", health_str))
        if battery["energy_now_wh"] is not None:
            health_group.add(make_info_row("Current Energy", f"{battery['energy_now_wh']:.2f} Wh"))
        if battery["energy_full_wh"] is not None:
            health_group.add(make_info_row("Full Charge Capacity", f"{battery['energy_full_wh']:.2f} Wh"))
        if battery["energy_design_wh"] is not None:
            health_group.add(make_info_row("Design Capacity", f"{battery['energy_design_wh']:.2f} Wh"))
        if battery["cycle_count"] is not None:
            health_group.add(make_info_row("Cycle Count", str(battery["cycle_count"])))
        self.battery_box.append(health_group)

        # Electrical & Hardware
        hw_group = Adw.PreferencesGroup(title="Electrical & Hardware")
        if battery["voltage_v"] is not None:
            v_str = f"{battery['voltage_v']:.2f} V"
            if battery["voltage_design_v"] is not None:
                v_str += f" (min design {battery['voltage_design_v']:.2f} V)"
            hw_group.add(make_info_row("Voltage", v_str))
        if battery["power_w"] is not None:
            hw_group.add(make_info_row("Power Rate", f"{battery['power_w']:.2f} W"))
        if battery["model"]:
            hw_group.add(make_info_row("Model", battery["model"]))
        if battery["manufacturer"]:
            hw_group.add(make_info_row("Manufacturer", battery["manufacturer"]))
        if battery["technology"]:
            hw_group.add(make_info_row("Technology", battery["technology"]))
        self.battery_box.append(hw_group)


class ChargerApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="dev.omarhanykasban.CheckCharger")
        Gtk.Window.set_default_icon_name("battery-good-charging")

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            win = ChargerWindow(self)
        win.present()


def main():
    parser = argparse.ArgumentParser(description="GUI for check_charger.py")
    parser.add_argument("--dump", action="store_true", help="Print collected power data as text and exit.")
    args, remaining = parser.parse_known_args()

    if args.dump:
        print(collect_power_data())
        return 0

    app = ChargerApp()
    return app.run([sys.argv[0], *remaining])


if __name__ == "__main__":
    sys.exit(main())
