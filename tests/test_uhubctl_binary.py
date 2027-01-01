import pytest

import helper
import uhubctl
from uhubctl import Hub, UHubCtl, UsbHubError


def test_uhubctl_binary_invalid():
    with pytest.raises(UsbHubError, match="Could not run invalid-uhubctl"):
        uhubctl.discover_hubs(backend=UHubCtl(["invalid-uhubctl"]))


def test_uhubctl_binary_echo():
    assert uhubctl.discover_hubs(backend=UHubCtl(["/bin/echo"])) == []


def test_deprecated_variable(fp):
    hub = Hub("1-1")
    uhubctl.utils.UHUBCTL_BINARY = "sudo '/opt/my tools/uhubctl'"
    fp.register(["sudo", "/opt/my tools/uhubctl", "-v"], stdout="2.4.0")
    fp.register(
        ["sudo", "/opt/my tools/uhubctl", "-l", "1-1", "-p", "1"],
        stdout=["Current status for hub 1-1 [x]", "  Port 1: 0100 power"],
    )

    with pytest.warns(DeprecationWarning, match="UHUBCTL_BINARY") as warnings:
        assert hub.add_port(1).status is True

    assert [warning.filename for warning in warnings] == [__file__]


def test_deprecated_variable_resets_version(fp):
    fp.register(["uhubctl", "-v"], stdout="2.6.0")
    fp.register(["uhubctl", "-N"], stdout="")
    fp.register(["old-uhubctl", "-v"], stdout="2.4.0")
    fp.register(["old-uhubctl"], stdout="")

    assert uhubctl.discover_hubs() == []
    uhubctl.utils.UHUBCTL_BINARY = "old-uhubctl"
    with pytest.warns(DeprecationWarning):
        assert uhubctl.discover_hubs() == []
