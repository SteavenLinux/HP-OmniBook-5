"""USB device discovery and descriptor parsing utilities for lsusb-gui."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

SYSFS_USB_DEVICES = Path("/sys/bus/usb/devices")

_LSUSB_LINE_RE = re.compile(
    r"^Bus\s+(\d+)\s+Device\s+(\d+):\s+ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*(.*)$"
)
_TREE_BUS_RE = re.compile(
    r"^/:\s+Bus\s+(\d+)\.Port\s+(\d+):\s+Dev\s+(\d+),\s+Class=([^,]+),\s+Driver=([^,]+),\s+(.+)$"
)
_TREE_NODE_RE = re.compile(
    r"^([\s|]*\|__\s+)(Port\s+\d+:\s+Dev\s+\d+,\s+(?:If\s+\d+,\s+)?Class=[^,]+,\s+Driver=[^,]+,\s+.+)$"
)
_TREE_FIELDS_RE = re.compile(
    r"Port\s+(\d+):\s+Dev\s+(\d+),(?:\s+If\s+(\d+),)?\s+Class=([^,]+),\s+Driver=([^,]+),\s+(.+)$"
)


@dataclass
class UsbInterfaceNode:
    """Represents a single USB interface or child hub port in the lsusb -t tree."""

    port: int
    dev: int
    bus: int
    interface: Optional[int]
    dev_class: str
    driver: str
    speed: str
    indent_level: int
    children: list[UsbInterfaceNode] = field(default_factory=list)


@dataclass
class UsbDevice:
    """Represents a USB device with combined lsusb and sysfs metadata."""

    bus: int
    dev: int
    vid: str
    pid: str
    description: str
    sysfs_name: Optional[str] = None
    sysfs_path: Optional[Path] = None
    manufacturer: str = ""
    product: str = ""
    serial: str = ""
    speed: str = ""
    usb_version: str = ""
    max_power: str = ""
    dev_class: str = ""
    dev_subclass: str = ""
    dev_protocol: str = ""
    num_interfaces: str = ""
    driver: str = ""
    is_root_hub: bool = False
    sysfs_attrs: dict[str, str] = field(default_factory=dict)

    @property
    def id_str(self) -> str:
        return f"{self.vid}:{self.pid}"

    @property
    def bus_dev_key(self) -> tuple[int, int]:
        return (self.bus, self.dev)

    @property
    def display_name(self) -> str:
        if self.product and self.manufacturer:
            return f"{self.manufacturer} {self.product}"
        if self.description:
            return self.description
        return f"USB Device {self.id_str}"


def _read_sysfs_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _run_cmd(args: list[str], timeout: float = 5.0) -> tuple[str, str, int]:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.stdout, proc.stderr, proc.returncode
    except (OSError, subprocess.SubprocessError) as exc:
        return "", str(exc), 1


def _collect_sysfs_devices() -> dict[tuple[int, int], Path]:
    """Map (busnum, devnum) to its /sys/bus/usb/devices/<name> directory."""
    mapping: dict[tuple[int, int], Path] = {}
    if not SYSFS_USB_DEVICES.is_dir():
        return mapping

    for entry in SYSFS_USB_DEVICES.iterdir():
        if ":" in entry.name:
            # Skip interface entries like 3-4:1.0
            continue
        bus_str = _read_sysfs_file(entry / "busnum")
        dev_str = _read_sysfs_file(entry / "devnum")
        if bus_str.isdigit() and dev_str.isdigit():
            mapping[(int(bus_str), int(dev_str))] = entry
    return mapping


def _format_speed(speed_mbps: str) -> str:
    if not speed_mbps:
        return ""
    mapping = {
        "1.5": "1.5 Mbps (Low Speed)",
        "12": "12 Mbps (Full Speed)",
        "480": "480 Mbps (High Speed)",
        "5000": "5 Gbps (SuperSpeed)",
        "10000": "10 Gbps (SuperSpeed+)",
        "20000": "20 Gbps (SuperSpeed+ 2x2)",
    }
    return mapping.get(speed_mbps, f"{speed_mbps} Mbps")


def _enrich_from_sysfs(device: UsbDevice, sysfs_dir: Path) -> None:
    device.sysfs_name = sysfs_dir.name
    device.sysfs_path = sysfs_dir
    device.manufacturer = _read_sysfs_file(sysfs_dir / "manufacturer")
    device.product = _read_sysfs_file(sysfs_dir / "product")
    device.serial = _read_sysfs_file(sysfs_dir / "serial")
    raw_speed = _read_sysfs_file(sysfs_dir / "speed")
    device.speed = _format_speed(raw_speed)
    device.usb_version = _read_sysfs_file(sysfs_dir / "version")
    device.max_power = _read_sysfs_file(sysfs_dir / "bMaxPower")
    device.dev_class = _read_sysfs_file(sysfs_dir / "bDeviceClass")
    device.dev_subclass = _read_sysfs_file(sysfs_dir / "bDeviceSubClass")
    device.dev_protocol = _read_sysfs_file(sysfs_dir / "bDeviceProtocol")
    device.num_interfaces = _read_sysfs_file(sysfs_dir / "bNumInterfaces")

    driver_link = sysfs_dir / "driver"
    if driver_link.is_symlink():
        try:
            device.driver = os.path.basename(os.readlink(driver_link))
        except OSError:
            pass

    attr_names = [
        "busnum",
        "devnum",
        "devpath",
        "idVendor",
        "idProduct",
        "bcdDevice",
        "version",
        "speed",
        "rx_lanes",
        "tx_lanes",
        "bMaxPower",
        "bMaxPacketSize0",
        "bNumConfigurations",
        "bConfigurationValue",
        "bNumInterfaces",
        "bDeviceClass",
        "bDeviceSubClass",
        "bDeviceProtocol",
        "manufacturer",
        "product",
        "serial",
        "authorized",
        "removable",
        "quirks",
        "avoid_reset_quirk",
    ]
    attrs: dict[str, str] = {}
    for name in attr_names:
        val = _read_sysfs_file(sysfs_dir / name)
        if val:
            attrs[name] = val

    for pwr_name in ("control", "runtime_status", "autosuspend_delay_ms", "wakeup"):
        val = _read_sysfs_file(sysfs_dir / "power" / pwr_name)
        if val:
            attrs[f"power/{pwr_name}"] = val

    device.sysfs_attrs = attrs


def list_usb_devices() -> list[UsbDevice]:
    """Return all USB devices discovered via lsusb enriched with sysfs data."""
    stdout, _, _ = _run_cmd(["lsusb"])
    sysfs_map = _collect_sysfs_devices()
    devices: list[UsbDevice] = []

    for line in stdout.splitlines():
        match = _LSUSB_LINE_RE.match(line.strip())
        if not match:
            continue
        bus = int(match.group(1))
        dev = int(match.group(2))
        vid = match.group(3).lower()
        pid = match.group(4).lower()
        desc = match.group(5).strip()
        is_root_hub = vid == "1d6b" or "root hub" in desc.lower()

        device = UsbDevice(
            bus=bus,
            dev=dev,
            vid=vid,
            pid=pid,
            description=desc,
            is_root_hub=is_root_hub,
        )
        sysfs_dir = sysfs_map.get((bus, dev))
        if sysfs_dir:
            _enrich_from_sysfs(device, sysfs_dir)
        devices.append(device)

    devices.sort(key=lambda d: (d.bus, d.dev))
    return devices


def parse_usb_tree() -> list[UsbInterfaceNode]:
    """Parse `lsusb -t` into a hierarchy of root hubs and child ports/interfaces."""
    stdout, _, _ = _run_cmd(["lsusb", "-t"])
    roots: list[UsbInterfaceNode] = []
    stack: list[UsbInterfaceNode] = []

    for raw_line in stdout.splitlines():
        if not raw_line.strip():
            continue

        bus_match = _TREE_BUS_RE.match(raw_line)
        if bus_match:
            bus = int(bus_match.group(1))
            port = int(bus_match.group(2))
            dev = int(bus_match.group(3))
            dev_class = bus_match.group(4).strip()
            driver = bus_match.group(5).strip()
            speed = bus_match.group(6).strip()
            node = UsbInterfaceNode(
                port=port,
                dev=dev,
                bus=bus,
                interface=None,
                dev_class=dev_class,
                driver=driver,
                speed=speed,
                indent_level=0,
            )
            roots.append(node)
            stack = [node]
            continue

        node_match = _TREE_NODE_RE.match(raw_line)
        if node_match and stack:
            prefix = node_match.group(1)
            body = node_match.group(2)
            fields_match = _TREE_FIELDS_RE.match(body)
            if not fields_match:
                continue
            indent_level = max(1, (len(prefix) // 4) - 1)
            port = int(fields_match.group(1))
            dev = int(fields_match.group(2))
            iface_str = fields_match.group(3)
            iface = int(iface_str) if iface_str is not None else None
            dev_class = fields_match.group(4).strip()
            driver = fields_match.group(5).strip()
            speed = fields_match.group(6).strip()
            parent_bus = stack[0].bus

            node = UsbInterfaceNode(
                port=port,
                dev=dev,
                bus=parent_bus,
                interface=iface,
                dev_class=dev_class,
                driver=driver,
                speed=speed,
                indent_level=indent_level,
            )
            while len(stack) > indent_level:
                stack.pop()
            stack[-1].children.append(node)
            stack.append(node)

    return roots


def get_verbose_descriptors(bus: int, dev: int) -> str:
    """Run `lsusb -v -s <bus>:<dev>` and return formatted output."""
    target = f"{bus:03d}:{dev:03d}"
    stdout, stderr, _ = _run_cmd(["lsusb", "-v", "-s", target], timeout=8.0)
    parts: list[str] = []
    if stdout.strip():
        parts.append(stdout.strip())
    if stderr.strip():
        parts.append(f"[Note] {stderr.strip()}")
    return "\n\n".join(parts) if parts else "No descriptor output available."


def get_raw_lsusb_outputs() -> tuple[str, str]:
    """Return raw `lsusb` and `lsusb -t` outputs for export."""
    out_list, _, _ = _run_cmd(["lsusb"])
    out_tree, _, _ = _run_cmd(["lsusb", "-t"])
    return out_list, out_tree
