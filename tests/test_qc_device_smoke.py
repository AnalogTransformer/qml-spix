"""Optional smoke test for any already-running qml_spix-enabled app.

Requires an application to be running with qml_spix enabled.

Usage:
    1. Start an app: python app.py --spix
    2. Run tests:    pytest tests/test_qc_device_smoke.py -v

Environment:
    SPIX_PORT: server port, defaults to 9000.
    SPIX_SMOKE_VISIBLE: optional objectName expected to be visible.
    SPIX_SMOKE_CLICK: optional objectName to click.

Tests auto-skip if no qml_spix server is running on the selected port.
"""

import os

import pytest

from qml_spix.client import SpixClient


@pytest.fixture
def client():
    """Connect to a running qml_spix server."""
    port = int(os.environ.get("SPIX_PORT", "9000"))
    c = SpixClient(port=port, retry_timeout=3.0)
    try:
        c.connect()
    except ConnectionError:
        pytest.skip(f"qml_spix server not running on port {port}")
    yield c


@pytest.mark.spix
class TestRunningAppSmoke:
    """Basic smoke tests for a running qml_spix-enabled app."""

    def test_configured_visible_element(self, client):
        name = os.environ.get("SPIX_SMOKE_VISIBLE")
        if not name:
            pytest.skip("Set SPIX_SMOKE_VISIBLE to check a specific objectName")
        assert client.exists(name) is True

    def test_configured_click(self, client):
        name = os.environ.get("SPIX_SMOKE_CLICK")
        if not name:
            pytest.skip("Set SPIX_SMOKE_CLICK to click a specific objectName")
        client.click(name)

    def test_screenshot(self, client, tmp_path):
        """Take a screenshot of the running app."""
        out = tmp_path / "qml_spix_smoke.png"
        client.screenshot("", str(out))
        assert out.exists()
        assert out.stat().st_size > 0
