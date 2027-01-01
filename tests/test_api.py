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


def test_switch(fake):
    port = Port.from_path("1-1.2", backend=fake)

    port.off()
    assert port.status is False
    port.on()
    assert port.status is True


def test_cycle(fake, monkeypatch):
    monkeypatch.setattr("time.sleep", fake.calls.append)

    Port.from_path("1-1.2", backend=fake).cycle(delay=5)

    assert fake.calls == [(2, False), 5, (2, True)]


def test_failed_cycle(fake, monkeypatch):
    def fail(path, port_number, status):
        fake.power[port_number] = status
        if not status:
            raise UsbHubError("Only one half was switched off")

    monkeypatch.setattr(fake, "set_power", fail)

    with pytest.raises(UsbHubError, match="one half"):
        Port.from_path("1-1.2", backend=fake).cycle()

    assert fake.power[2] is True


def test_interrupted_cycle(fake, monkeypatch):
    def interrupt(_):
        raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", interrupt)

    with pytest.raises(KeyboardInterrupt):
        Port.from_path("1-1.2", backend=fake).cycle()

    assert fake.power[2] is True


def test_ports_are_discovered_on_first_use(fake):
    hub = Hub("1-1", backend=fake)
    assert fake.calls == []

    assert hub.find_port(2).port_number == 2
    assert len(hub.ports) == 4
    assert fake.calls == ["get_devices"]


def test_added_ports_are_not_extended(fake):
    hub = Hub("1-1", backend=fake)
    hub.add_port(2)

    assert [port.port_number for port in hub.ports] == [2]
    assert hub.find_port(1) is None
    assert fake.calls == []


def test_ports_are_listed_once(fake):
    hub = Hub("1-1", backend=fake)
    port = hub.add_port(2)

    assert hub.add_port("2") is port
    hub.discover_ports()
    hub.discover_ports()

    assert sorted(port.port_number for port in hub.ports) == [1, 2, 3, 4]
    assert hub.find_port(2) is port


def test_ports_can_be_replaced(fake):
    hub = Hub("1-1", backend=fake)
    hub.ports.clear()
    assert hub.ports == []

    hub.ports.append(Port(hub, 3))
    assert [port.port_number for port in hub.ports] == [3]
    assert fake.calls == ["get_devices"]


def test_failed_discovery_is_repeated(fake, monkeypatch):
    def fail(_):
        raise UsbHubError

    hub = Hub("1-1", backend=fake)

    with monkeypatch.context() as patch:
        patch.setattr(fake, "get_devices", fail)
        with pytest.raises(UsbHubError):
            hub.ports  # pylint: disable=pointless-statement

    assert len(hub.ports) == 4


def test_compare_and_repr(fake):
    port = Port.from_path("1-1.2")

    assert repr(port) == "Port(Hub('1-1'), 2)"
    assert port == Hub("1-1", backend=fake).find_port(2)
    assert len({port, Port.from_path("1-1.2"), Port.from_path("1-1.3")}) == 2
    assert port != Port.from_path("1-2.2")
    assert Hub("1-1") == Hub("1-1", backend=fake)
    assert Hub("1-1") != "1-1"


def test_subclass_from_path(fake):
    class MyPort(Port):
        pass

    port = MyPort.from_path("1-1.2", backend=fake)

    assert isinstance(port, MyPort)
    assert len(port.hub.ports) == 1
    assert port.hub.ports[0] is port


@pytest.mark.parametrize("previous", [True, False])
@pytest.mark.parametrize("name,status", [("powered_on", True), ("powered_off", False)])
def test_switch_for_a_block(fake, previous, name, status):
    fake.power[2] = previous
    port = Port.from_path("1-1.2", backend=fake)

    with getattr(port, name)():
        assert port.status is status

    assert port.status is previous


def test_status_is_restored_after_an_error(fake):
    port = Port.from_path("1-1.2", backend=fake)

    with pytest.raises(RuntimeError):
        with port.powered_off():
            assert port.status is False
            raise RuntimeError

    assert port.status is True


def test_nested_blocks(fake):
    port = Port.from_path("1-1.2", backend=fake)

    with port.powered_off():
        with port.powered_on():
            assert port.status is True
        assert port.status is False

    assert port.status is True


def test_wait_for_device(fake, monkeypatch):
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            fake.devices[1] = Device(1, 2, "Serial")

    monkeypatch.setattr("time.sleep", sleep)

    assert Port.from_path("1-1.1", backend=fake).wait_for_device() == Device(1, 2, "Serial")
    assert len(sleeps) == 3


@pytest.mark.parametrize("timeout,sleeps", [(0, []), (0.25, [0.1, 0.1, 0.05])])
def test_wait_for_missing_device(fake, monkeypatch, timeout, sleeps):
    now = [0.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    monkeypatch.setattr("time.monotonic", lambda: now[0])
    monkeypatch.setattr("time.sleep", sleep)

    with pytest.raises(UsbHubError, match="No device at USB Port 1-1.1"):
        Port.from_path("1-1.1", backend=fake).wait_for_device(timeout)

    assert slept == pytest.approx(sleeps)
    assert fake.calls == ["get_device"] * (len(sleeps) + 1)
