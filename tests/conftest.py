import pytest

import helper
from uhubctl import default, sysfs, utils


@pytest.fixture(autouse=True)
def reset_uhubctl(monkeypatch, tmp_path):
    """Reset the default backend and hide the ports of the host"""
    monkeypatch.setattr(sysfs, "SYSFS_DEVICES", tmp_path / "missing")
    monkeypatch.setattr(utils, "UHUBCTL_BINARY", "uhubctl")
    monkeypatch.setattr(default, "AUTO", default.Auto())
