"""Representation classes and helper functions"""

import re
from typing import List, Optional, Tuple

from .utils import UHubCtl, UsbHubError


def discover_hubs() -> List["Hub"]:
    """
    Return list of all by uhubctl supported USB hubs with their ports

    Returns:
        List of hubs

    """
    hubs = []

    pattern = re.compile(r"Current status for hub ([\.\d-]+)")

    for line in UHubCtl.exec():
        regex = pattern.match(line)

        if regex:
            hub = Hub(regex.group(1), enumerate_ports=True)
            hubs.append(hub)

    return hubs


class Hub:
    """
    USB hub representation from uhubctl
    """

    def __init__(self, path: str, enumerate_ports: bool = False) -> None:
        """
        Create new hub instance

        Arguments:
            path: USB hub path identifier
            enumerate_ports: Automatically enumerate ports
        """
        # uhubctl selects all hubs if the path is empty
        if not str(path).strip():
            raise ValueError("Path of the hub is empty")

        self.path: str = str(path)
        self.ports: List[Port] = []

        if enumerate_ports:
            self.discover_ports()

    def add_port(self, port_number: int) -> "Port":
        """
        Add port to hub by port number

        Arguments:
            port_number: Indentification number of port

        Returns:
            Port

        """
        port = Port(self, port_number)
        self.ports.append(port)

        return port

    def add_ports(self, first_port: int, last_port: int):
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

    def query(self, args: list = None, description: bool = False, section: str = "Current") -> List[str]:
        """
        Run uhubctl for this hub

        uhubctl also prints the other half of a USB 2/3 hub, which is skipped here.

        Arguments:
            args: Additional arguments for uhubctl
            description: Query the description of attached devices
            section: "Current" status or "New" status after an action

        Returns:
            Port status lines
        """
        pattern = re.compile(r"(Current|New) status for hub ([\.\d-]+)")
        lines = []
        found = False
        selected = False

        for line in UHubCtl.exec(["-l", self.path] + (args or []), description=description):
            regex = pattern.match(line)

            if regex:
                selected = regex.groups() == (section, self.path)
                found = found or selected
            elif selected and Port.PORT_PATTERN.match(line):
                lines.append(line)

        if not found:
            raise UsbHubError(f"uhubctl did not return the status of hub {self.path}")

        return lines

    def discover_ports(self) -> None:
        """
        Discover ports for this hub instance
        """
        for line in self.query(description=True):
            # create Port object and pre-populate cache with line from autodiscovery
            port = Port(self, Port.PORT_PATTERN.match(line).group("port"), cache=line)
            self.ports.append(port)

    def __str__(self) -> str:
        return f"USB Hub {self.path}"


class Port:
    """
    USB port representation from uhubctl
    """

    PORT_PATTERN = re.compile(
        r"  Port (?P<port>\d+): [0-9a-f]{4}(?P<status>[^\[]*?)"
        r"(?:\s*\[(?:(?P<vid>[0-9a-f]{4}):(?P<pid>[0-9a-f]{4})\s?(?P<description>.*))?\])?\s*$"
    )

    def __init__(self, hub: Hub, port_number: int, cache: str = None):
        """
        Create new port instance

        Arguments:
            hub: Hub to attach port to
            port_number: Number of port to create

        """
        self.hub = hub
        self.port_number = int(port_number)
        self._cache = cache

    def __find(self, lines: List[str]) -> Tuple[str, "re.Match"]:
        """
        Find the status line of this port
        """
        for line in lines:
            reg = self.PORT_PATTERN.match(line)

            if reg and int(reg.group("port")) == self.port_number:
                return line, reg

        raise UsbHubError(f"uhubctl did not return the status of port {self.port_number} of hub {self.hub.path}")

    def __power(self, lines: List[str]) -> bool:
        """
        Get the power status of this port
        """
        _, reg = self.__find(lines)

        return "power" in reg.group("status").split()

    @property
    def status(self) -> bool:
        """
        Port power status
        """
        return self.__power(self.hub.query(["-p", str(self.port_number)]))

    @status.setter
    def status(self, status: bool) -> None:
        action = "on" if status else "off"
        lines = self.hub.query(["-p", str(self.port_number), "-a", action], section="New")

        # uhubctl does not fail if the hub ignores the request
        if self.__power(lines) != bool(status):
            raise UsbHubError(f"Port {self.port_number} of hub {self.hub.path} could not be switched {action}")

    def __attribute(self, name: str, cache: bool = True, result_filter: callable = None) -> str:
        """
        Get attribute from regexp parsed status string
        """

        if name not in ("port", "status", "vid", "pid", "description"):
            raise AttributeError(name)

        # use cache for port details if possible (fetching is slow)
        if cache and self._cache is not None:
            lines = [self._cache]
        else:
            lines = self.hub.query(["-p", str(self.port_number)], description=True)

        self._cache, reg = self.__find(lines)

        if callable(result_filter):
            return result_filter(reg.group(name))

        return reg.group(name)

    def description(self, cached_results=True) -> str:
        """
        Attached device description

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            Device description of the attached device
        """

        return self.__attribute("description", cached_results)

    def vendor_id(self, cached_results=True) -> int:
        """
        Attached device USB vendor id

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            USB vendor id of the attached device
        """

        return self.__attribute("vid", cached_results, lambda x: int(x, 16) if x is not None else None)

    def product_id(self, cached_results=True) -> int:
        """
        Attached device USB product id

        Arguments:
            cached_results (bool): Use cached results instead of querying every time

        Return:
            USB product id of the attached device
        """

        return self.__attribute("pid", cached_results, lambda x: int(x, 16) if x is not None else None)

    @staticmethod
    def from_path(path: str):
        """
        Create new port instance from USB path

        Arguments:
            path: USB path

        Returns:
            Port
        """
        # root hub ports have a dash, e.g. 1-1
        match = re.fullmatch(r"(.+)[.-](\d+)", path)
        if match is None:
            raise ValueError(f"Invalid path of a port: {path}")

        hub = Hub(match.group(1), enumerate_ports=False)
        port = hub.add_port(match.group(2))

        return port

    def __str__(self) -> str:
        separator = "." if "-" in self.hub.path else "-"

        return f"USB Port {self.hub.path}{separator}{self.port_number}"
