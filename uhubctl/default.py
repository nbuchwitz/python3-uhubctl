"""Default backend"""

import shlex
import shutil
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Optional

from . import utils
from .backend import Backend, Device
from .sysfs import NoPermissionError, Sysfs
from .utils import UHubCtl

MODEL = Path("/sys/firmware/devicetree/base/model")


def _has_uhubctl() -> bool:
    return shutil.which("uhubctl") is not None


def _needs_uhubctl() -> bool:
    """
    Check for boards where only uhubctl knows which hubs belong together
    """
    try:
        model = MODEL.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False

    return "Raspberry Pi 4 Model B" in model or "Raspberry Pi 5" in model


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
    Use the Linux kernel if it can switch ports and uhubctl otherwise
    """

    def __init__(self) -> None:
        self._command = "uhubctl"
        self._uhubctl = UHubCtl()
        self._sysfs = Sysfs()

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
        uhubctl = self._get_uhubctl()

        # A custom command was set on purpose, e.g. to use sudo
        if self._command != "uhubctl" or not self._sysfs.is_available():
            return uhubctl

        if _needs_uhubctl() and _has_uhubctl():
            return uhubctl

        return self._sysfs

    def discover_hubs(self) -> List[str]:
        return self.select().discover_hubs()

    def get_devices(self, path: str) -> Dict[int, Optional[Device]]:
        return self.select().get_devices(path)

    def get_device(self, path: str, port_number: int) -> Optional[Device]:
        return self.select().get_device(path, port_number)

    def get_power(self, path: str, port_number: int) -> bool:
        return self.select().get_power(path, port_number)

    def set_power(self, path: str, port_number: int, status: bool) -> None:
        """
        Switch a port, with uhubctl if the user has no permission for the kernel
        """
        try:
            self.select().set_power(path, port_number, status)
        except NoPermissionError:
            if not _has_uhubctl():
                raise

            self._get_uhubctl().set_power(path, port_number, status)


AUTO = Auto()
