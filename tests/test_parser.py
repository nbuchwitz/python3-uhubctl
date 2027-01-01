import pytest

import helper
from uhubctl import Hub, Port

HEADER = "Current status for hub 2 [1d6b:0003 Linux xhci-hcd xHCI Host Controller, USB 3.00, 10 ports, ppps]"
USB3_OUTPUT = [
    HEADER,
    "  Port 1: 0203 power 5gbps U0 enable connect [0781:5581 SanDisk Ultra [A] 4C53]",
    "  Port 2: 02a0 power 5gbps Rx.Detect",
    "  Port 3: 0080 off",
    "  Port 10: 0203 power 5gbps U0 enable connect [dead:beef]",
    "  Port 11: 0203 power 5gbps U0 enable connect []",
]


def test_discover_ports(fp):
    fp.register(["uhubctl", "-l", "2"], stdout=USB3_OUTPUT)

    hub = Hub("2", enumerate_ports=True)

    assert [port.port_number for port in hub.ports] == [1, 2, 3, 10, 11]


@pytest.mark.parametrize(
    "line,details",
    [
        (1, (0x0781, 0x5581, "SanDisk Ultra [A] 4C53")),
        (2, (None, None, None)),
        (3, (None, None, None)),
        (4, (0xDEAD, 0xBEEF, "")),
        (5, (None, None, None)),
    ],
)
def test_device_details(fp, line, details):
    fp.register(["uhubctl", "-l", "2"], stdout=[HEADER, USB3_OUTPUT[line]])

    port = Hub("2", enumerate_ports=True).ports[0]

    assert (port.vendor_id(), port.product_id(), port.description()) == details


@pytest.mark.parametrize("line,port_number,status", [(1, 1, True), (2, 2, True), (3, 3, False), (4, 10, True)])
def test_status(fp, line, port_number, status):
    fp.register(["uhubctl", "-v"], stdout="2.6.0")
    fp.register(["uhubctl", "-N", "-l", "2", "-p", str(port_number)], stdout=[HEADER, USB3_OUTPUT[line]])

    assert Port(Hub("2"), port_number).status is status
