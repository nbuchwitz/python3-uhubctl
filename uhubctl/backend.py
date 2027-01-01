"""Interface to access USB hubs"""

from abc import ABC, abstractmethod
from typing import Dict, List, NamedTuple, Optional


class UsbHubError(Exception):
    """A hub could not be accessed or returned an unexpected result"""


class Device(NamedTuple):
    """
    USB device attached to a port
    """

    vendor_id: int
    product_id: int
    description: str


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
    def get_devices(self, path: str) -> Dict[int, Optional[Device]]:
        """
        Get all ports of a hub with their devices, None for empty ports
        """

    @abstractmethod
    def get_device(self, path: str, port_number: int) -> Optional[Device]:
        """
        Get the device attached to a port, None if it is empty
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
