import pytest

import helper
from uhubctl import Hub, Port, UsbHubError

USB2 = "1-1 [05e3:0610 GenesysLogic USB2.1 Hub, USB 2.10, 2 ports, ppps]"
USB3 = "2-1 [05e3:0626 GenesysLogic USB3.1 Hub, USB 3.20, 2 ports, ppps]"


@pytest.fixture(autouse=True)
def version(fp):
    fp.register(["uhubctl", "-v"], stdout="2.6.0")


def test_ports_of_the_other_half_are_ignored(fp):
    stdout = [
        f"Current status for hub {USB3}",
        "  Port 1: 0203 power 5gbps U0 enable connect [0781:5581 SanDisk Ultra]",
        "  Port 2: 02a0 power 5gbps Rx.Detect",
        f"Current status for hub {USB2}",
        "  Port 1: 0100 power",
        "  Port 2: 0100 power",
    ]
    fp.register(["uhubctl", "-l", "1-1"], stdout=stdout)
    fp.register(["uhubctl", "-l", "2-1"], stdout=stdout)

    usb2 = Hub("1-1", enumerate_ports=True)
    usb3 = Hub("2-1", enumerate_ports=True)

    assert [port.port_number for port in usb2.ports] == [1, 2]
    assert [port.port_number for port in usb3.ports] == [1, 2]
    assert usb2.ports[0].vendor_id() is None
    assert usb3.ports[0].vendor_id() == 0x0781


def test_status_of_the_other_half_is_ignored(fp):
    fp.register(
        ["uhubctl", "-N", "-l", "1-1", "-p", "1"],
        stdout=[
            f"Current status for hub {USB2}",
            "  Port 1: 0000 off",
            f"Current status for hub {USB3}",
            "  Port 1: 02a0 power 5gbps Rx.Detect",
        ],
    )

    assert Port(Hub("1-1"), 1).status is False


@pytest.mark.parametrize("result,success", [("0000 off", True), ("0100 power", False)])
def test_switch_off(fp, result, success):
    fp.register(
        ["uhubctl", "-N", "-l", "1-1", "-p", "1", "-a", "off"],
        stdout=[
            f"Current status for hub {USB2}",
            "  Port 1: 0100 power",
            "Sent power off request",
            f"New status for hub {USB2}",
            f"  Port 1: {result}",
        ],
    )
    port = Port(Hub("1-1"), 1)

    if success:
        port.status = False
    else:
        with pytest.raises(UsbHubError, match="could not be switched off"):
            port.status = False


def test_missing_hub(fp):
    fp.register(
        ["uhubctl", fp.any()], stderr="No compatible devices detected at location 9-9!\n", returncode=1, occurrences=4
    )
    port = Port(Hub("9-9"), 1)

    with pytest.raises(UsbHubError, match="hub 9-9"):
        Hub("9-9", enumerate_ports=True)
    with pytest.raises(UsbHubError, match="hub 9-9"):
        port.vendor_id()
    with pytest.raises(UsbHubError, match="hub 9-9"):
        port.status  # pylint: disable=pointless-statement
    with pytest.raises(UsbHubError, match="hub 9-9"):
        port.status = False


def test_missing_port(fp):
    fp.register(["uhubctl", "-N", "-l", "1-1", "-p", "7"], stdout=[f"Current status for hub {USB2}"])

    with pytest.raises(UsbHubError, match="port 7 of hub 1-1"):
        Port(Hub("1-1"), 7).status  # pylint: disable=expression-not-assigned


@pytest.mark.parametrize("path", ["", " "])
def test_empty_path(path):
    with pytest.raises(ValueError):
        Hub(path)
