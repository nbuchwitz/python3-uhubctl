import pytest

import helper
from uhubctl import default, utils


@pytest.fixture(autouse=True)
def reset_uhubctl(monkeypatch):
    """Reset the default backend for each test"""
    monkeypatch.setattr(utils, "UHUBCTL_BINARY", "uhubctl")
    monkeypatch.setattr(default, "AUTO", default.Auto())
