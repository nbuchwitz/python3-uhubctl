import sys
import time
from subprocess import Popen

import pytest

import helper
from uhubctl import Hub, Port, UHubCtl, UsbHubError, discover_hubs

SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


@pytest.mark.parametrize(
    "version,supported",
    [("2.4.0", False), ("2.5.0\n", True), ("2.10.0-3-gabcdef12", True), ("3.0.0", True), ("unknown", False)],
)
def test_supports_nodesc(fp, version, supported):
    fp.register(["uhubctl", "-v"], stdout=version)

    assert UHubCtl().supports_nodesc() is supported


def test_timeout():
    start = time.monotonic()

    with pytest.raises(UsbHubError, match="did not finish"):
        UHubCtl(SLEEP, timeout=0.2).exec(description=True)

    assert time.monotonic() - start < 10


def test_timeout_without_permission_to_kill(monkeypatch):
    processes = []

    def kill(process):
        processes.append(process)
        raise PermissionError

    with monkeypatch.context() as patch:
        patch.setattr(Popen, "kill", kill)
        with pytest.raises(UsbHubError, match="did not finish"):
            UHubCtl(SLEEP, timeout=0.2).exec(description=True)

    assert len(processes) == 1
    for process in processes:
        process.kill()
        process.wait()


def test_failure(fp):
    fp.register(["uhubctl"], stderr="Error initializing USB!", returncode=1)

    with pytest.raises(UsbHubError, match="Error initializing USB!"):
        UHubCtl().exec(description=True)


def test_invalid_utf8(fp):
    fp.register(["uhubctl"], stdout=b"\xff")

    assert UHubCtl().exec(description=True) == ["\ufffd"]


def test_command(fp):
    fp.register(["/opt/my tools/uhubctl"], stdout="ok", occurrences=2)

    assert UHubCtl(["/opt/my tools/uhubctl"]).exec(description=True) == ["ok"]
    assert UHubCtl("/opt/my tools/uhubctl").exec(description=True) == ["ok"]


def test_process_is_reaped_after_timeout(monkeypatch):
    processes = []
    kill = Popen.kill

    def record(process):
        processes.append(process)
        kill(process)

    monkeypatch.setattr(Popen, "kill", record)

    with pytest.raises(UsbHubError, match="did not finish"):
        UHubCtl(SLEEP, timeout=0.2).exec(description=True)

    assert [process.returncode for process in processes] == [-9]


@pytest.mark.parametrize("path,port", [("", 1), (" ", 1), ("1-1,1-2", 1), ("1-1", "1,2"), ("1-1", 0)])
def test_invalid_selection_is_not_executed(fp, path, port):
    with pytest.raises(UsbHubError, match="Invalid"):
        UHubCtl().set_power(path, port, False)

    assert len(fp.calls) == 0


def test_other_half_ignores_the_request(fp):
    fp.register(["uhubctl", "-v"], stdout="2.6.0")
    fp.register(
        ["uhubctl", "-N", "-l", "1-1", "-p", "1", "-a", "off"],
        stdout=[
            "Current status for hub 1-1 [x]",
            "  Port 1: 0100 power",
            "New status for hub 1-1 [x]",
            "  Port 1: 0000 off",
            "Current status for hub 2-1 [x]",
            "  Port 1: 02a0 power 5gbps Rx.Detect",
            "New status for hub 2-1 [x]",
            "  Port 1: 02a0 power 5gbps Rx.Detect",
        ],
    )

    with pytest.raises(UsbHubError, match="hub 2-1 could not be switched off"):
        UHubCtl().set_power("1-1", 1, False)


def test_backend_is_used_by_hubs_and_ports(fp):
    backend = UHubCtl(["sudo", "uhubctl"])
    stdout = ["Current status for hub 1-1 [x]", "  Port 1: 0100 power"]
    fp.register(["sudo", "uhubctl", "-v"], stdout="2.6.0")
    fp.register(["sudo", "uhubctl", "-N"], stdout=stdout)
    fp.register(["sudo", "uhubctl", "-l", "1-1"], stdout=stdout)
    fp.register(["sudo", "uhubctl", "-N", "-l", "1-1", "-p", "1"], stdout=stdout, occurrences=2)

    assert discover_hubs(backend=backend)[0].ports[0].status is True
    assert Port.from_path("1-1.1", backend=backend).status is True
    assert Hub("1-1", backend=backend).backend is backend
