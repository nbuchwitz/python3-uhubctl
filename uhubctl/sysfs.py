"""Access to USB hubs with the Linux kernel, which needs version 6.0 or later"""

import ctypes
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

from .backend import Backend, Device, UsbHubError

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # type: ignore[assignment]

SYSFS_DEVICES = Path("/sys/bus/usb/devices")
DEV_USB = Path("/dev/bus/usb")


class NoPermissionError(UsbHubError):
    """The user is not allowed to switch the port"""


class _ControlTransfer(ctypes.Structure):
    """struct usbdevfs_ctrltransfer"""

    _fields_ = [
        ("bRequestType", ctypes.c_uint8),
        ("bRequest", ctypes.c_uint8),
        ("wValue", ctypes.c_uint16),
        ("wIndex", ctypes.c_uint16),
        ("wLength", ctypes.c_uint16),
        ("timeout", ctypes.c_uint32),
        ("data", ctypes.c_void_p),
    ]


USBDEVFS_CONTROL = 0xC0005500 | ctypes.sizeof(_ControlTransfer) << 16


def _read(path: Path) -> str:
    """
    Read an attribute, which is empty if it does not exist
    """
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except FileNotFoundError:
        return ""


def _find_ports(path: Optional[str] = None) -> Dict[str, Dict[int, Path]]:
    """
    Find the directories of all ports or those of one hub

    Returns:
        Directories by hub path and port number
    """
    hubs: Dict[str, Dict[int, Path]] = {}

    for directory in SYSFS_DEVICES.glob("*:*/*-port*"):
        # ports of root hubs are named usb1-port1, others 1-1.4-port1
        match = re.fullmatch(r"(?:usb)?(\d[\d.-]*)-port(\d+)", directory.name)

        if match and path in (None, match.group(1)) and (directory / "disable").exists():
            hubs.setdefault(match.group(1), {})[int(match.group(2))] = directory

    return hubs


def _find_hub(path: str) -> Dict[int, Path]:
    hubs = _find_ports(path)

    if not hubs and not Sysfs.is_available():
        raise UsbHubError("The kernel cannot switch USB ports, this needs Linux 6.0 or later")
    if path not in hubs:
        raise UsbHubError(f"Hub {path} does not exist")

    return dict(sorted(hubs[path].items()))


def _find_port(path: str, port_number: int) -> Path:
    ports = _find_hub(path)

    if port_number not in ports:
        raise UsbHubError(f"Port {port_number} of hub {path} does not exist")

    return ports[port_number]


def _hub_path(port: Path) -> str:
    return port.name.rsplit("-port", maxsplit=1)[0].replace("usb", "")


def _can_switch_power(port: Path) -> bool:
    """
    Check if the hub of a port can switch the power of single ports

    Only the descriptor of the hub tells, and reading it needs write permission.
    """
    hub = port.resolve().parent.parent

    try:
        node = DEV_USB / f"{int(_read(hub / 'busnum')):03}" / f"{int(_read(hub / 'devnum')):03}"
        super_speed = float(_read(hub / "version")) >= 3
        data = ctypes.create_string_buffer(16)
        request = _ControlTransfer(
            bRequestType=0xA0,  # class request to the device, which returns data
            bRequest=6,  # GET_DESCRIPTOR
            wValue=(0x2A if super_speed else 0x29) << 8,
            wLength=len(data),
            timeout=5000,
            data=ctypes.addressof(data),
        )
        device = os.open(node, os.O_RDWR)
        try:
            length = fcntl.ioctl(device, USBDEVFS_CONTROL, request)
        finally:
            os.close(device)
    except PermissionError as exc:
        raise NoPermissionError(f"No permission to check if hub {_hub_path(port)} can switch the power") from exc
    except (OSError, ValueError) as exc:
        raise UsbHubError(f"Could not check if hub {_hub_path(port)} can switch the power: {exc}") from exc

    if length < 5:
        raise UsbHubError(f"Could not check if hub {_hub_path(port)} can switch the power: Invalid descriptor")

    num_ports = data.raw[2]
    mode = data.raw[3] & 0x03

    # With one port, switching all at once is the same
    return mode == 1 or (mode == 0 and num_ports == 1)


def _is_on(port: Path) -> bool:
    try:
        return (port / "disable").read_text(encoding="ascii").strip() == "0"
    except OSError as exc:
        raise UsbHubError(f"Could not read the status of {port.name}: {exc.strerror}") from exc


def _device(port: Path) -> Optional[Device]:
    device = port / "device"

    try:
        vendor_id = int(_read(device / "idVendor"), 16)
        product_id = int(_read(device / "idProduct"), 16)
        names = [_read(device / name) for name in ("manufacturer", "product", "serial")]
    except (OSError, ValueError):
        # empty port, or the device was just removed
        return None

    return Device(vendor_id, product_id, " ".join(name for name in names if name))


def _is_usable(port: Path) -> bool:
    """
    Check if the hub of a port can switch the power, or if this is unknown
    """
    try:
        return _can_switch_power(port)
    except UsbHubError:
        return True


def _switch(port: Path, status: bool) -> None:
    error = f"Port {port.name} could not be switched {'on' if status else 'off'}"

    if _is_on(port) == status:
        return

    try:
        (port / "disable").write_text("0" if status else "1", encoding="ascii")
    except OSError as exc:
        raise UsbHubError(f"{error}: {exc.strerror}") from exc

    if _is_on(port) != status:
        raise UsbHubError(error)


class Sysfs(Backend):
    """
    Access to USB hubs with the Linux kernel
    """

    @staticmethod
    def is_available() -> bool:
        """
        Check if the kernel can switch ports
        """
        return fcntl is not None and bool(_find_ports())

    def discover_hubs(self) -> List[str]:
        """
        Get the paths of all hubs, except those which cannot switch single ports
        """
        hubs = [path for path, ports in _find_ports().items() if _is_usable(next(iter(ports.values())))]

        return sorted(hubs, key=lambda path: [int(number) for number in re.split("[.-]", path)])

    def get_devices(self, path: str) -> Dict[int, Optional[Device]]:
        return {number: _device(port) for number, port in _find_hub(path).items()}

    def get_device(self, path: str, port_number: int) -> Optional[Device]:
        return _device(_find_port(path, port_number))

    def get_power(self, path: str, port_number: int) -> bool:
        return _is_on(_find_port(path, port_number))

    def set_power(self, path: str, port_number: int, status: bool) -> None:
        """
        Switch a port and its other half on a USB 2/3 hub, as both supply the same connector
        """
        port = _find_port(path, port_number)
        ports = [port]

        if (port / "peer" / "disable").exists():
            ports.append((port / "peer").resolve())

        # check both halves before switching one
        for item in ports:
            if not os.access(item / "disable", os.W_OK):
                raise NoPermissionError(f"No permission to switch port {port_number} of hub {path}: {item / 'disable'}")

            if not status and not _can_switch_power(item):
                raise UsbHubError(f"Hub {_hub_path(item)} cannot switch the power of single ports")

        enabled = [item for item in ports if _is_on(item)]

        try:
            for item in ports:
                _switch(item, status)
        except UsbHubError:
            if not status:
                self._restore(enabled)
            raise

    @staticmethod
    def _restore(ports: List[Path]) -> None:
        """
        Switch ports on again after one of them failed, even if they seem to be on
        """
        for port in ports:
            try:
                (port / "disable").write_text("0", encoding="ascii")
            except OSError:
                pass
