import pytest

import helper
from uhubctl import Backend, Device, Hub, Port, UsbHubError, discover_hubs


class FakeBackend(Backend):
    """Hub 1-1 with four ports and a device at port 2"""

    def __init__(self):
        self.devices = {1: None, 2: Device(0xDEAD, 0xBEEF, "Disk"), 3: None, 4: None}
        self.power = {number: True for number in self.devices}
        self.calls = []

    def discover_hubs(self):
        return ["1-1"]

    def get_devices(self, path):
        self.calls.append("get_devices")
        return dict(self.devices)

    def get_device(self, path, port_number):
        self.calls.append("get_device")
        return self.devices[port_number]

    def get_power(self, path, port_number):
        return self.power[port_number]

    def set_power(self, path, port_number, status):
        self.calls.append((port_number, status))
        self.power[port_number] = status


@pytest.fixture
def fake():
    return FakeBackend()


def test_device(fake):
    port = Port.from_path("1-1.2", backend=fake)

    assert port.device == Device(0xDEAD, 0xBEEF, "Disk")
    assert port.vendor_id() == 0xDEAD
    assert fake.calls == ["get_device"]

    fake.devices[2] = None
    assert port.vendor_id() == 0xDEAD
    assert port.device is None
    assert port.vendor_id() is None
    assert port.description(cached_results=False) is None


def test_discovered_devices_are_cached(fake):
    (hub,) = discover_hubs(backend=fake)

    assert [port.product_id() for port in hub.ports] == [None, 0xBEEF, None, None]
    assert fake.calls == ["get_devices"]
