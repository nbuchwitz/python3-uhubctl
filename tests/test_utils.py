import sys
import time

import pytest

import helper
from uhubctl import UsbHubError, utils
from uhubctl.utils import UHubCtl


@pytest.mark.parametrize(
    "version,supported",
    [("2.4.0", False), ("2.5.0\n", True), ("2.10.0-3-gabcdef12", True), ("3.0.0", True), ("unknown", False)],
)
def test_supports_nodesc(fp, version, supported):
    fp.register(["uhubctl", "-v"], stdout=version)

    assert UHubCtl.supports_nodesc() is supported


def test_timeout(monkeypatch):
    monkeypatch.setattr(utils, "UHUBCTL_BINARY", f"'{sys.executable}' -c 'import time; time.sleep(30)'")
    monkeypatch.setattr(utils, "TIMEOUT", 0.2)
    start = time.monotonic()

    with pytest.raises(UsbHubError, match="did not finish"):
        UHubCtl.exec(description=True)

    assert time.monotonic() - start < 10


def test_timeout_without_permission_to_kill(monkeypatch):
    processes = []

    def kill(process):
        processes.append(process)
        raise PermissionError

    monkeypatch.setattr(utils, "UHUBCTL_BINARY", f"'{sys.executable}' -c 'import time; time.sleep(30)'")
    monkeypatch.setattr(utils, "TIMEOUT", 0.2)

    with monkeypatch.context() as patch:
        patch.setattr(utils.subprocess.Popen, "kill", kill)
        with pytest.raises(UsbHubError, match="did not finish"):
            UHubCtl.exec(description=True)

    for process in processes:
        process.kill()
        process.wait()


def test_failure(fp):
    fp.register(["uhubctl"], stderr="Error initializing USB!", returncode=1)

    with pytest.raises(UsbHubError, match="Error initializing USB!"):
        UHubCtl.exec(description=True)


def test_invalid_utf8(fp):
    fp.register(["uhubctl"], stdout=b"\xff")

    assert UHubCtl.exec(description=True) == ["\ufffd"]


def test_binary_with_spaces(fp, monkeypatch):
    monkeypatch.setattr(utils, "UHUBCTL_BINARY", "sudo '/opt/my tools/uhubctl'")
    fp.register(["sudo", "/opt/my tools/uhubctl"], stdout="ok")

    assert UHubCtl.exec(description=True) == ["ok"]
