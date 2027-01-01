"""Representation classes and helper functions"""

import re
import time
from contextlib import contextmanager
from typing import ContextManager, Iterator, List, Optional, Type, TypeVar

from . import default
from .backend import Backend, Device, UsbHubError

PortT = TypeVar("PortT", bound="Port")


def discover_hubs(backend: Optional[Backend] = None) -> List["Hub"]:
    """
    Return list of all supported USB hubs with their ports

    Arguments:
        backend: Backend to access the hubs, selected automatically by default

    Returns:
        List of hubs

    """
    if backend is None:
        backend = default.AUTO

    return [Hub(path, enumerate_ports=True, backend=backend) for path in backend.discover_hubs()]


class Hub:
    """
    USB hub representation
    """

    def __init__(self, path: str, enumerate_ports: bool = False, backend: Optional[Backend] = None) -> None:
        """
        Create new hub instance

        Arguments:
            path: USB hub path identifier
            enumerate_ports: Enumerate ports now instead of on first use
            backend: Backend to access the hub, selected automatically by default
        """
        # uhubctl selects all hubs if the path is empty
        if not str(path).strip():
            raise ValueError("Path of the hub is empty")

        self.path: str = str(path)
        self._ports: List[Port] = []
        self._has_ports = False
        self.backend: Backend = default.AUTO if backend is None else backend

        if enumerate_ports:
            self.discover_ports()

    @property
    def ports(self) -> List["Port"]:
        """
        Ports of this hub, discovered on first use unless some were added
        """
        if not self._has_ports:
            self.discover_ports()

        return self._ports

    def add_port(self, port_number: int) -> "Port":
        """
        Add port to hub by port number, or get it if already added

        Arguments:
            port_number: Indentification number of port

        Returns:
            Port

        """
        port = Port(self, port_number)

        for known_port in self._ports:
            if known_port.port_number == port.port_number:
                return known_port

        self._attach(port)

        return port

    def _attach(self, port: "Port") -> None:
        self._ports.append(port)
        self._has_ports = True

    def add_ports(self, first_port: int, last_port: int) -> None:
        """
        Add multiple ports to hub

        Arguments:
            first_port: First port's indentification number
            last_port: Last port's ndentification number
        """
        for port_number in range(first_port, last_port + 1):
            self.add_port(port_number)

    def find_port(self, port_number: int) -> Optional["Port"]:
        """
        Find port by port number

        Arguments:
            port_number: Identification number of port to find

        Returns:
            Port or None
        """

        for port in self.ports:
            if port.port_number == int(port_number):
                return port

        return None

    def discover_ports(self) -> None:
        """
        Discover ports for this hub instance
        """
        devices = self.backend.get_devices(self.path)
        self._has_ports = True

        for port_number, device in devices.items():
            port = self.add_port(port_number)
            port._remember(device)  # pylint: disable=protected-access

    def __str__(self) -> str:
        return f"USB Hub {self.path}"

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.path!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Hub):
            return NotImplemented

        return self.path == other.path

    def __hash__(self) -> int:
        return hash(self.path)


class Port:
    """
    USB port representation
    """

    def __init__(self, hub: Hub, port_number: int) -> None:
        """
        Create new port instance

        Arguments:
            hub: Hub to attach port to
            port_number: Number of port to create

        """
        self.hub = hub
        self.port_number = int(port_number)
        self._cache: Optional[Device] = None
        self._is_cached = False

    @property
    def status(self) -> bool:
        """
        Port power status
        """
        return self.hub.backend.get_power(self.hub.path, self.port_number)

    @status.setter
    def status(self, status: bool) -> None:
        self.hub.backend.set_power(self.hub.path, self.port_number, bool(status))

    def on(self) -> None:  # pylint: disable=invalid-name
        """
        Switch the port on
        """
        self.status = True

    def off(self) -> None:
        """
        Switch the port off
        """
        self.status = False

    def cycle(self, delay: float = 2) -> None:
        """
        Switch the port off and on again

        Arguments:
            delay: Seconds to wait before the port is switched on
        """
        try:
            self.off()
            time.sleep(delay)
        finally:
            self.on()

    @contextmanager
    def __switched(self, status: bool) -> Iterator[None]:
        previous = self.status
        try:
            self.status = status
            yield
        finally:
            self.status = previous

    def powered_on(self) -> ContextManager[None]:
        """
        Switch the port on for a with block and restore the previous status afterwards
        """
        return self.__switched(True)

    def powered_off(self) -> ContextManager[None]:
        """
        Switch the port off for a with block and restore the previous status afterwards
        """
        return self.__switched(False)

    @property
    def device(self) -> Optional[Device]:
        """
        Attached device, None if the port is empty
        """
        device = self.hub.backend.get_device(self.hub.path, self.port_number)
        self._remember(device)

        return device

    def wait_for_device(self, timeout: float = 10) -> Device:
        """
        Wait until a device is attached, e.g. after the port was switched on

        On a USB 2/3 hub, USB 3 devices have the path of the USB 3 half.

        Arguments:
            timeout: Seconds to wait before UsbHubError is raised

        Returns:
            Attached device
        """
        end = time.monotonic() + timeout

        while True:
            device = self.device
            if device is not None:
                return device

            remaining = end - time.monotonic()
            if remaining <= 0:
                raise UsbHubError(f"No device at {self} after {timeout} seconds")

            time.sleep(min(0.1, remaining))

    def _remember(self, device: Optional[Device]) -> None:
        self._cache = device
        self._is_cached = True

    def __cached_device(self, cached_results: bool) -> Optional[Device]:
        """
        Get the attached device, from the cache if possible as fetching is slow
        """
        return self._cache if cached_results and self._is_cached else self.device

    def description(self, cached_results: bool = True) -> Optional[str]:
        """
        Attached device description

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            Device description of the attached device
        """

        device = self.__cached_device(cached_results)

        return None if device is None else device.description

    def vendor_id(self, cached_results: bool = True) -> Optional[int]:
        """
        Attached device USB vendor id

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            USB vendor id of the attached device
        """

        device = self.__cached_device(cached_results)

        return None if device is None else device.vendor_id

    def product_id(self, cached_results: bool = True) -> Optional[int]:
        """
        Attached device USB product id

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            USB product id of the attached device
        """

        device = self.__cached_device(cached_results)

        return None if device is None else device.product_id

    @classmethod
    def from_path(cls: Type[PortT], path: str, backend: Optional[Backend] = None) -> PortT:
        """
        Create new port instance from USB path

        Arguments:
            path: USB path
            backend: Backend to access the hub, selected automatically by default

        Returns:
            Port
        """
        # root hub ports have a dash, e.g. 1-1
        match = re.fullmatch(r"(.+)[.-](\d+)", path)
        if match is None:
            raise ValueError(f"Invalid path of a port: {path}")

        port = cls(Hub(match.group(1), backend=backend), int(match.group(2)))
        port.hub._attach(port)  # pylint: disable=protected-access

        return port

    def __str__(self) -> str:
        separator = "." if "-" in self.hub.path else "-"

        return f"USB Port {self.hub.path}{separator}{self.port_number}"

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.hub!r}, {self.port_number})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Port):
            return NotImplemented

        return (self.hub, self.port_number) == (other.hub, other.port_number)

    def __hash__(self) -> int:
        return hash((self.hub, self.port_number))
