import ctypes
import os

import pytest

import helper
import uhubctl
from uhubctl import Hub, Port, Sysfs, UHubCtl, UsbHubError, default, sysfs, utils


class FakeSysfs:
    def __init__(self, root, dev):
        self.root = root
        self.dev = dev
        self.num_hubs = 0

    def add_hub(self, path, num_ports, super_speed=False):
        name = path if "-" in path else f"usb{path}"
        interface = f"{path}:1.0" if "-" in path else f"{path}-0:1.0"
        hub = self.root / name
        hub.mkdir()
        (hub / "busnum").write_text("1\n")
        self.num_hubs += 1
        (hub / "devnum").write_text(f"{self.num_hubs}\n")
        (hub / "version").write_text(" 3.10\n" if super_speed else " 2.00\n")

        for number in range(1, num_ports + 1):
            port = hub / interface / f"{name}-port{number}"
            port.mkdir(parents=True)
            (port / "disable").write_text("0\n")

        (self.root / interface).symlink_to(hub / interface)
        self.set_descriptor(path, num_ports, mode=1)

    def node(self, path):
        """Device node of a hub, which contains its descriptor here"""
        name = path if "-" in path else f"usb{path}"
        return self.dev / "001" / f"{int((self.root / name / 'devnum').read_text()):03}"

    def set_descriptor(self, path, num_ports, mode):
        node = self.node(path)
        node.parent.mkdir(parents=True, exist_ok=True)
        node.write_bytes(bytes([9, 0x29, num_ports, mode, 0, 50, 0, 0, 0]))

    def port(self, path, number):
        return next(self.root.glob(f"*:1.0/*{path}-port{number}"))

    def attach(self, path, number, **attributes):
        device = self.root / f"device-{path}-{number}"
        device.mkdir()
        for name, value in attributes.items():
            (device / name).write_text(f"{value}\n")
        (self.port(path, number) / "device").symlink_to(device)

    def pair(self, first, second):
        (self.port(*first) / "peer").symlink_to(self.port(*second).resolve())
        (self.port(*second) / "peer").symlink_to(self.port(*first).resolve())

    def disabled(self, path, number):
        return (self.port(path, number) / "disable").read_text().strip()


@pytest.fixture
def fake(tmp_path, monkeypatch):
    devices = tmp_path / "devices"
    devices.mkdir()
    monkeypatch.setattr(sysfs, "SYSFS_DEVICES", devices)
    monkeypatch.setattr(sysfs, "DEV_USB", tmp_path / "dev")
    monkeypatch.setattr(default, "MODEL", tmp_path / "model")
    monkeypatch.setattr(default, "_has_uhubctl", lambda: False)

    requests = []

    def ioctl(device, request, transfer):
        assert request == sysfs.USBDEVFS_CONTROL
        requests.append((transfer.bRequestType, transfer.bRequest, transfer.wValue))
        data = os.read(device, transfer.wLength)
        ctypes.memmove(transfer.data, data, len(data))
        return len(data)

    monkeypatch.setattr(sysfs.fcntl, "ioctl", ioctl)

    fake_sysfs = FakeSysfs(devices, tmp_path / "dev")
    fake_sysfs.requests = requests
    fake_sysfs.add_hub("1", 12)
    fake_sysfs.add_hub("1-1.4", 4)
    fake_sysfs.add_hub("2", 4, super_speed=True)

    return fake_sysfs


def test_discover_hubs(fake):
    hubs = uhubctl.discover_hubs()

    assert [hub.path for hub in hubs] == ["1", "1-1.4", "2"]
    assert [port.port_number for port in hubs[0].ports] == list(range(1, 13))


@pytest.mark.parametrize("num_ports,mode,supported", [(4, 1, True), (4, 0, False), (1, 0, True), (4, 2, False)])
def test_power_switching_mode(fake, num_ports, mode, supported):
    fake.set_descriptor("1-1.4", num_ports, mode)
    port = Port(Hub("1-1.4"), 1)

    assert ("1-1.4" in [hub.path for hub in uhubctl.discover_hubs()]) is supported

    if supported:
        port.status = False
    else:
        with pytest.raises(UsbHubError, match="Hub 1-1.4 cannot switch"):
            port.status = False

    assert port.status is not supported


def test_descriptor_request(fake):
    Port(Hub("1"), 1).status = False
    Port(Hub("2"), 1).status = False

    assert fake.requests == [(0xA0, 6, 0x2900), (0xA0, 6, 0x2A00)]


def test_other_half_cannot_switch_power(fake):
    fake.pair(("1", 3), ("2", 1))
    fake.set_descriptor("2", 4, mode=0)

    with pytest.raises(UsbHubError, match="Hub 2 cannot switch"):
        Port(Hub("1"), 3).status = False

    assert (fake.disabled("1", 3), fake.disabled("2", 1)) == ("0", "0")


@pytest.mark.parametrize("descriptor", [None, b"", b"\x09\x29"])
def test_unknown_power_switching_mode(fake, descriptor):
    if descriptor is None:
        fake.node("1").unlink()
    else:
        fake.node("1").write_bytes(descriptor)
    port = Port(Hub("1"), 3)

    assert "1" in [hub.path for hub in uhubctl.discover_hubs()]
    with pytest.raises(UsbHubError, match="if hub 1 can switch"):
        port.status = False
    assert port.status is True

    # switching on does no harm
    (fake.port("1", 3) / "disable").write_text("1")
    port.status = True
    assert port.status is True


def test_no_permission_for_the_hub(fake, monkeypatch):
    def deny(*_):
        raise PermissionError(13, "Permission denied")

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", deny)
        with pytest.raises(sysfs.NoPermissionError, match="if hub 1 can switch"):
            sysfs._can_switch_power(fake.port("1", 3))


def test_ioctl_number():
    # values of USBDEVFS_CONTROL for 64 and 32 bit systems
    expected = {8: 0xC0185500, 4: 0xC0105500}

    assert sysfs.USBDEVFS_CONTROL == expected[ctypes.sizeof(ctypes.c_void_p)]


def test_device(fake):
    fake.attach("1-1.4", 2, idVendor="dead", idProduct="beef", manufacturer="ACME", product="Disk")
    hub = Hub("1-1.4", enumerate_ports=True)
    port = hub.find_port(2)

    assert (port.vendor_id(), port.product_id(), port.description()) == (0xDEAD, 0xBEEF, "ACME Disk")
    assert hub.find_port(1).vendor_id() is None
    assert hub.find_port(1).description(cached_results=False) is None


def test_switch(fake):
    port = Port.from_path("1-1.4.2")

    assert port.status is True
    port.status = False
    assert port.status is False
    assert fake.disabled("1-1.4", 2) == "1"
    assert fake.disabled("1-1.4", 1) == "0"
    port.status = True
    assert port.status is True


def test_switch_both_halves(fake):
    fake.pair(("1", 3), ("2", 1))

    Port(Hub("1"), 3).status = False
    assert (fake.disabled("1", 3), fake.disabled("2", 1)) == ("1", "1")

    Port(Hub("2"), 1).status = True
    assert (fake.disabled("1", 3), fake.disabled("2", 1)) == ("0", "0")


def test_request_is_ignored(fake, monkeypatch):
    monkeypatch.setattr(sysfs, "_is_on", lambda _: True)

    with pytest.raises(UsbHubError, match="could not be switched off"):
        Port(Hub("1"), 1).status = False


def test_failure_of_the_other_half_is_reverted(fake, monkeypatch):
    fake.pair(("1", 3), ("2", 1))
    is_on = sysfs._is_on
    monkeypatch.setattr(sysfs, "_is_on", lambda port: "usb2" in port.name or is_on(port))

    with pytest.raises(UsbHubError, match="could not be switched off"):
        Port(Hub("1"), 3).status = False

    assert (fake.disabled("1", 3), fake.disabled("2", 1)) == ("0", "0")


@pytest.mark.parametrize("path,port", [("9", 1), ("1", 13), ("../1", 1), ("*", 1)])
def test_missing(fake, path, port):
    with pytest.raises(UsbHubError, match="does not exist"):
        Port(Hub(path), port).status  # pylint: disable=expression-not-assigned
    with pytest.raises(UsbHubError, match="does not exist"):
        Port(Hub(path), port).status = False


def test_no_permission(fake, monkeypatch):
    fake.pair(("1", 3), ("2", 1))
    peer = str(fake.port("2", 1).resolve() / "disable")
    monkeypatch.setattr(os, "access", lambda path, _: str(path) != peer)

    with pytest.raises(UsbHubError, match="No permission"):
        Port(Hub("1"), 3).status = False

    assert fake.disabled("1", 3) == "0"


def test_no_permission_falls_back_to_uhubctl(fake, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "access", lambda *_: False)
    monkeypatch.setattr(default, "_has_uhubctl", lambda: True)
    monkeypatch.setattr(UHubCtl, "set_power", lambda _, *args: calls.append(args))

    Port(Hub("1"), 3).status = False
    assert calls == [("1", 3, False)]

    with pytest.raises(UsbHubError, match="No permission"):
        Port(Hub("1", backend=Sysfs()), 3).status = False


def test_select_backend(fake, monkeypatch):
    def selected():
        return type(default.AUTO.select())

    assert selected() is Sysfs

    default.MODEL.write_text("Raspberry Pi 5 Model B Rev 1.0\0")
    assert selected() is Sysfs
    monkeypatch.setattr(default, "_has_uhubctl", lambda: True)
    assert selected() is UHubCtl
    default.MODEL.unlink()
    assert selected() is Sysfs

    with monkeypatch.context() as patch:
        patch.setattr(utils, "UHUBCTL_BINARY", "sudo uhubctl")
        with pytest.warns(DeprecationWarning):
            assert selected() is UHubCtl

    assert selected() is Sysfs
    monkeypatch.setattr(sysfs, "SYSFS_DEVICES", fake.root / "missing")
    assert selected() is UHubCtl


def test_kernel_without_support(fake, monkeypatch):
    monkeypatch.setattr(sysfs, "SYSFS_DEVICES", fake.root / "missing")

    with pytest.raises(UsbHubError, match="needs Linux 6.0"):
        Port.from_path("1-3", backend=Sysfs()).status = False


def test_backends_are_independent(fake, fp):
    status = ["Current status for hub 1 [x]", "  Port 3: 0000 off"]
    fp.register(["uhubctl", "-v"], stdout="2.6.0")
    fp.register(["uhubctl", "-N", "-l", "1", "-p", "3"], stdout=status)

    assert Port.from_path("1-3", backend=UHubCtl()).status is False
    assert Port.from_path("1-3", backend=Sysfs()).status is True
