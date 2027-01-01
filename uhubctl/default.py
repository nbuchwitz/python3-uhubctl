"""Default backend"""

import shlex
import sys
import warnings
from typing import Dict, List

from . import utils
from .backend import Backend, Device
from .utils import UHubCtl


def _warn_deprecated() -> None:
    """
    Warn about UHUBCTL_BINARY at the first caller outside of this package
    """
    level = 1
    frame = sys._getframe()  # pylint: disable=protected-access
    while frame.f_back is not None and frame.f_globals.get("__package__") == __package__:
        frame = frame.f_back
        level += 1

    warnings.warn(
        "UHUBCTL_BINARY is deprecated, use backend=UHubCtl([...]) instead", DeprecationWarning, stacklevel=level
    )


class Auto(Backend):
    """
    Use uhubctl with the command in the deprecated variable UHUBCTL_BINARY
    """

    def __init__(self) -> None:
        self._command = "uhubctl"
        self._uhubctl = UHubCtl()

    def _get_uhubctl(self) -> UHubCtl:
        if utils.UHUBCTL_BINARY != self._command:
            self._command = utils.UHUBCTL_BINARY
            self._uhubctl = UHubCtl(shlex.split(self._command))

            if self._command != "uhubctl":
                _warn_deprecated()

        return self._uhubctl

    def select(self) -> Backend:
        """
        Get the backend to use
        """
        return self._get_uhubctl()

    def discover_hubs(self) -> List[str]:
        return self.select().discover_hubs()

    def get_devices(self, path: str) -> Dict[int, Device]:
        return self.select().get_devices(path)

    def get_device(self, path: str, port_number: int) -> Device:
        return self.select().get_device(path, port_number)

    def get_power(self, path: str, port_number: int) -> bool:
        return self.select().get_power(path, port_number)

    def set_power(self, path: str, port_number: int, status: bool) -> None:
        self.select().set_power(path, port_number, status)


AUTO = Auto()
