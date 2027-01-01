import pytest

import helper
from uhubctl import utils


@pytest.fixture(autouse=True)
def reset_uhubctl(monkeypatch):
    """Reset the binary and its cached version for each test"""
    monkeypatch.setattr(utils, "UHUBCTL_BINARY", "uhubctl")
    monkeypatch.setattr(utils.UHubCtl, "_version", None)
