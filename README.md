# HP-OmniBook-5

Linux fixes and utilities for the **HP OmniBook 5 Flip (14-km0xxx)**.

## 1. Audio Mute LEDs (`audio-leds/`)

Syncs both the **speaker mute** and **microphone mute** keyboard LEDs with PipeWire state and restores them after suspend/resume.

### How it works

- [`audio-leds/hp-audio-leds.py`](audio-leds/hp-audio-leds.py) listens for PipeWire events (`pactl subscribe`) and `systemd-logind` resume events (`gdbus monitor`), then queries mute state via `wpctl get-volume`.
- Updates the Realtek HDA codec directly through `/dev/snd/hwC0D0`:
  - **Speaker mute LED**: sets processing coefficient index `0x0B`, bit `0x0008`.
  - **Mic mute LED**: disables the kernel `hda::micmute` sysfs trigger and toggles AFG GPIO bit `0x04` (active-low).
- [`audio-leds/hp-audio-leds.service`](audio-leds/hp-audio-leds.service) runs the daemon as a system service while querying PipeWire under the target desktop user's UID/GID.

### Requirements

- `python3`
- `pipewire` / `wireplumber` (`wpctl`)
- `pulseaudio-utils` / `pipewire-pulse` (`pactl`)
- `glib2` (`gdbus`)
- `systemd`

### Install

```bash
./audio-leds/install.sh
```

If needed, specify the desktop user whose PipeWire session should be monitored:

```bash
./audio-leds/install.sh --user your-username
```

### Uninstall

```bash
./audio-leds/uninstall.sh
```

---

## 2. Charger & Power Status (`check-charger/`)

CLI, GTK4/libadwaita GUI, and optional desktop notification daemon to inspect negotiated USB-C Power Delivery (PD) wattage, voltage, current, Type-C port roles, and battery health from `/sys/class/power_supply` and `/sys/class/typec`.

| Charger Tab | Battery Tab |
| :---: | :---: |
| ![Charger Tab](check-charger/screenshots/charger-tab.png) | ![Battery Tab](check-charger/screenshots/battery-tab.png) |

### Components

- [`check-charger/check_charger_gui.py`](check-charger/check_charger_gui.py) — GTK4 / libadwaita GUI app with live 2-second refresh (`--dump` prints raw collected data).
- [`check-charger/check_charger.py`](check-charger/check_charger.py) — Terminal CLI report for charger, USB-C PD ports, and battery health.
- [`check-charger/charger_notify.py`](check-charger/charger_notify.py) — Watches `udevadm monitor` for `power_supply` events and sends `notify-send` notifications with negotiated wattage (`--once` for a single check).
- [`check-charger/check-charger.desktop`](check-charger/check-charger.desktop) — Desktop launcher entry.
- [`check-charger/charger-notify.service`](check-charger/charger-notify.service) — Optional `systemd --user` service for `charger_notify.py`.

### Requirements

- `python3`
- `python3-gobject` / PyGObject with `Gtk 4.0` and `Adw 1` (`libadwaita`) for the GUI
- `udev` (`udevadm`) and `libnotify` (`notify-send`) for `charger_notify.py`

### Install

Installs to `~/.local/bin` and `~/.local/share/applications`:

```bash
./check-charger/install.sh
```

To also install and enable the background charger notification service (`charger-notify.service`):

```bash
./check-charger/install.sh --with-notify
```

### Uninstall

```bash
./check-charger/uninstall.sh
```

---

## 3. USB Devices — lsusb GUI (`lsusb-gui/`)

PyQt5 desktop GUI for inspecting connected USB devices, bus topology (`lsusb -t`), verbose descriptors (`lsusb -v`), and Linux `/sys/bus/usb/devices` attributes.

### Components

- [`lsusb-gui/lsusb-gui`](lsusb-gui/lsusb-gui) — PyQt5 application with list/tree views, search filter, 2-second auto-refresh toggle, descriptor search, and `.txt`/`.json` report export.
- [`lsusb-gui/usb_info.py`](lsusb-gui/usb_info.py) — USB device discovery, `lsusb -t` tree parser, and sysfs metadata collector.
- [`lsusb-gui/lsusb-gui.desktop`](lsusb-gui/lsusb-gui.desktop) — Desktop launcher entry.

### Requirements

- `python3`
- `python3-pyqt5` (`PyQt5`)
- `usbutils` (`lsusb`)

### Install

Installs to `~/.local/bin` and `~/.local/share/applications`:

```bash
./lsusb-gui/install.sh
```

### Uninstall

```bash
./lsusb-gui/uninstall.sh
```
