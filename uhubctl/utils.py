"""Utilities around uhubctl binary"""

import re
import subprocess
from typing import Dict, List, Optional, Sequence

from .backend import Backend, Device, UsbHubError

# Deprecated, use Hub(path, backend=UHubCtl([...]))
UHUBCTL_BINARY = "uhubctl"


class UHubCtl(Backend):
    """
    Access to USB hubs with the uhubctl binary
    """

    HUB_PATTERN = re.compile(r"(Current|New) status for hub ([\.\d-]+)")
    PORT_PATTERN = re.compile(
        r"  Port (?P<port>\d+): [0-9a-f]{4}(?P<status>[^\[]*?)"
        r"(?:\s*\[(?:(?P<vid>[0-9a-f]{4}):(?P<pid>[0-9a-f]{4})\s?(?P<description>.*))?\])?\s*$"
    )

    def __init__(self, command: Sequence[str] = ("uhubctl",), timeout: Optional[float] = 60) -> None:
        """
        Create new backend instance

        Arguments:
            command: Command to run uhubctl, e.g. ["sudo", "uhubctl"]
            timeout: Seconds to wait for uhubctl, None for no limit
        """
        self.command = [command] if isinstance(command, str) else list(command)
        self.timeout = timeout
        self._version: Optional[str] = None

    def _run(self, args: List[str]) -> str:
        """
        Run uhubctl and return its output
        """
        # subprocess.run() would wait for uhubctl even after a timeout. We can't kill it if it runs
        # with sudo or hangs in the kernel.
        try:
            # pylint: disable-next=consider-using-with
            process = subprocess.Popen(self.command + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as exc:
            raise UsbHubError(f"Could not run {self.command[0]}: {exc.strerror}") from exc

        try:
            stdout, stderr = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            try:
                process.kill()
                process.wait(timeout=1)
            except (PermissionError, subprocess.TimeoutExpired):
                pass
            raise UsbHubError(f"uhubctl did not finish within {self.timeout} seconds") from exc

        if process.returncode != 0:
            message = stderr.decode(errors="replace")

            if message.startswith("No compatible devices detected"):
                return ""

            raise UsbHubError(f"uhubctl failed: {message}")

        return stdout.decode(errors="replace")

    def version(self) -> str:
        """
        Get the version of uhubctl
        """
        if self._version is None:
            self._version = self._run(["-v"]).split("-", maxsplit=1)[0].strip()

        return self._version

    def supports_nodesc(self) -> bool:
        """
        Check for -N (skip device descriptions), added in uhubctl 2.5.0
        """
        match = re.match(r"(\d+)\.(\d+)", self.version())

        return match is not None and (int(match.group(1)), int(match.group(2))) >= (2, 5)

    def exec(self, args: Optional[List[str]] = None, description: bool = False) -> List[str]:
        """
        Run uhubctl and return the lines of its output

        Arguments:
            args: Arguments for uhubctl
            description: Query the description of attached devices
        """
        cmd = []

        if not description and self.supports_nodesc():
            cmd.append("-N")

        if args is not None:
            cmd += args

        stdout = self._run(cmd)

        return stdout.split("\n") if stdout else []

    def _query_hubs(self, args: List[str], description: bool = False) -> Dict[str, Dict[int, "re.Match[str]"]]:
        """
        Run uhubctl for a hub

        uhubctl also handles the other half of a USB 2/3 hub, which has its own path.

        Arguments:
            args: Arguments for uhubctl
            description: Query the description of attached devices

        Returns:
            Matches of PORT_PATTERN by hub path and port number, taken after an action
        """
        hubs: Dict[str, Dict[int, "re.Match[str]"]] = {}
        section = "New" if "-a" in args else "Current"
        ports: Dict[int, "re.Match[str]"] = {}

        for line in self.exec(args, description=description):
            hub = self.HUB_PATTERN.match(line)
            port = self.PORT_PATTERN.match(line)

            if hub:
                ports = hubs.setdefault(hub.group(2), {}) if hub.group(1) == section else {}
            elif port:
                ports[int(port.group("port"))] = port

        return hubs

    @staticmethod
    def _select(path: str, port_number: Optional[int] = None) -> List[str]:
        """
        Get the arguments to select a hub or port

        uhubctl selects all hubs if the path is empty and accepts several ports.
        """
        if not re.fullmatch(r"\d+(-\d+(\.\d+)*)?", path):
            raise UsbHubError(f"Invalid path of a hub: {path!r}")

        if port_number is None:
            return ["-l", path]

        if not isinstance(port_number, int) or port_number < 1:
            raise UsbHubError(f"Invalid number of a port: {port_number!r}")

        return ["-l", path, "-p", str(port_number)]

    def _query_port(self, path: str, port_number: int, description: bool = False) -> "re.Match[str]":
        """
        Run uhubctl for a single port
        """
        ports = self._query_hubs(self._select(path, port_number), description).get(path, {})

        if port_number not in ports:
            raise UsbHubError(f"uhubctl did not return the status of port {port_number} of hub {path}")

        return ports[port_number]

    @staticmethod
    def _is_on(port: "re.Match[str]") -> bool:
        return "power" in port.group("status").split()

    @staticmethod
    def _device(port: "re.Match[str]") -> Optional[Device]:
        if port.group("vid") is None:
            return None

        return Device(int(port.group("vid"), 16), int(port.group("pid"), 16), port.group("description"))

    def discover_hubs(self) -> List[str]:
        return [match.group(2) for match in map(self.HUB_PATTERN.match, self.exec()) if match]

    def get_devices(self, path: str) -> Dict[int, Optional[Device]]:
        hubs = self._query_hubs(self._select(path), description=True)

        if path not in hubs:
            raise UsbHubError(f"uhubctl did not return the status of hub {path}")

        return {number: self._device(port) for number, port in hubs[path].items()}

    def get_device(self, path: str, port_number: int) -> Optional[Device]:
        return self._device(self._query_port(path, port_number, description=True))

    def get_power(self, path: str, port_number: int) -> bool:
        return self._is_on(self._query_port(path, port_number))

    def set_power(self, path: str, port_number: int, status: bool) -> None:
        action = "on" if status else "off"
        hubs = self._query_hubs(self._select(path, port_number) + ["-a", action])

        if port_number not in hubs.get(path, {}):
            raise UsbHubError(f"uhubctl did not return the status of port {port_number} of hub {path}")

        # uhubctl does not fail if one of the halves ignores the request
        for hub, ports in hubs.items():
            if port_number in ports and self._is_on(ports[port_number]) != status:
                raise UsbHubError(f"Port {port_number} of hub {hub} could not be switched {action}")
