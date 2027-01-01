"""Interface to access USB hubs"""

from abc import ABC, abstractmethod
from typing import Dict, List, NamedTuple, Optional


class UsbHubError(Exception):
    """A hub could not be accessed or returned an unexpected result"""


class Device(NamedTuple):
    """
    USB device attached to a port, all fields are None for an empty port
    """

    vendor_id: Optional[int] = None
    product_id: Optional[int] = None
    description: Optional[str] = None


class Backend(ABC):
    """
    Access to USB hubs by their path

    All methods raise UsbHubError on failure.
    """

    @abstractmethod
    def discover_hubs(self) -> List[str]:
        """
        Get the paths of all supported hubs
        """

    @abstractmethod
    def get_devices(self, path: str) -> Dict[int, Device]:
        """
        Get all ports of a hub with their devices
        """

    @abstractmethod
    def get_device(self, path: str, port_number: int) -> Device:
        """
        Get the device attached to a port
        """

    @abstractmethod
    def get_power(self, path: str, port_number: int) -> bool:
        """
        Get the power status of a port
        """

    @abstractmethod
    def set_power(self, path: str, port_number: int, status: bool) -> None:
        """
        Switch a port
        """
