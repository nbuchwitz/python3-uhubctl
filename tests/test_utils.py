import pytest

import helper
from uhubctl.utils import UHubCtl


@pytest.mark.parametrize(
    "version,supported",
    [("2.4.0", False), ("2.5.0\n", True), ("2.10.0-3-gabcdef12", True), ("3.0.0", True), ("unknown", False)],
)
def test_supports_nodesc(fp, version, supported):
    fp.register(["uhubctl", "-v"], stdout=version)

    assert UHubCtl.supports_nodesc() is supported
