"""Pythonic client for the Spix XML-RPC server.

Wraps xmlrpc.client.ServerProxy with retry-on-connect, timeout,
convenience aliases, and context manager support.
"""

from __future__ import annotations

import time
import xmlrpc.client
from typing import Any


class _TimeoutTransport(xmlrpc.client.Transport):
    """Transport with configurable socket timeout."""

    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def make_connection(self, host):
        conn = super().make_connection(host)
        conn.timeout = self._timeout
        return conn


class SpixClient:
    """Pythonic client for the Spix XML-RPC server.

    Args:
        host: Server hostname (default "127.0.0.1").
        port: Server port (default 9000).
        timeout: Connection/call timeout in seconds.
        retry_timeout: How long to retry connecting on startup (default 5s).
        quit_on_exit: Whether to call quit() when used as context manager.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9000,
        timeout: float = 10.0,
        retry_timeout: float = 5.0,
        quit_on_exit: bool = False,
    ):
        self._url = f"http://{host}:{port}"
        self._timeout = timeout
        self._retry_timeout = retry_timeout
        self._quit_on_exit = quit_on_exit
        self._proxy: xmlrpc.client.ServerProxy | None = None

    def connect(self) -> None:
        """Connect to the server, retrying until retry_timeout."""
        transport = _TimeoutTransport(timeout=self._timeout)
        self._proxy = xmlrpc.client.ServerProxy(
            self._url,
            transport=transport,
            allow_none=True,
        )

        deadline = time.monotonic() + self._retry_timeout
        last_error = None

        while time.monotonic() < deadline:
            try:
                self._proxy.system.listMethods()
                return
            except (ConnectionRefusedError, OSError) as e:
                last_error = e
                time.sleep(0.1)

        raise ConnectionError(
            f"Could not connect to Spix server at {self._url} "
            f"after {self._retry_timeout}s: {last_error}"
        )

    @property
    def proxy(self) -> xmlrpc.client.ServerProxy:
        """Raw XML-RPC proxy for direct method calls."""
        if self._proxy is None:
            self.connect()
        return self._proxy

    # --- Context Manager ---

    def __enter__(self) -> SpixClient:
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._quit_on_exit:
            try:
                self.quit()
            except Exception:
                pass
        self._proxy = None

    # --- Pythonic Aliases ---

    def click(self, path: str, x_frac: float = 0.5, y_frac: float = 0.5) -> bool:
        """Click the item at path at fractional position (default: center)."""
        return self.proxy.mouseClick(path, x_frac, y_frac)

    def right_click(self, path: str) -> bool:
        """Right-click the center of the item at path."""
        return self.proxy.rightClick(path)

    def select_combo_item(self, path: str, value: str | int) -> bool:
        """Select an item in a ComboBox by text or index."""
        return self.proxy.selectComboBoxItem(path, value)

    def dismiss_popup(self, path: str = "") -> bool:
        """Dismiss an open popup by sending Escape key."""
        return self.proxy.dismissPopup(path)

    def scroll(self, path: str, dx: int = 0, dy: int = 0) -> bool:
        """Send a scroll/wheel event at the center of the item at path.

        Args:
            dx: Horizontal scroll delta in pixels (positive = right).
            dy: Vertical scroll delta in pixels (positive = up, negative = down).
        """
        return self.proxy.scroll(path, dx, dy)

    def fill(self, path: str, text: str) -> bool:
        """Type text into the item at path."""
        return self.proxy.inputText(path, text)

    def press_key(self, path: str, key: str | int, modifier: int = 0) -> bool:
        """Press a key on the item at path."""
        return self.proxy.enterKey(path, key, modifier)

    def get_property(self, path: str, prop: str) -> str:
        """Get a property value as string."""
        return self.proxy.getStringProperty(path, prop)

    def set_property(self, path: str, prop: str, value: str) -> bool:
        """Set a property value from string."""
        return self.proxy.setStringProperty(path, prop, value)

    def exists(self, path: str) -> bool:
        """Check if item exists and is visible."""
        return self.proxy.existsAndVisible(path)

    def bounding_box(self, path: str) -> list[int]:
        """Get bounding box [x, y, w, h] in screen coordinates."""
        return self.proxy.getBoundingBox(path)

    def screenshot(self, path: str, file_path: str) -> str:
        """Take screenshot of item (or window if path is empty)."""
        return self.proxy.takeScreenshot(path, file_path)

    def screenshot_base64(self, path: str = "") -> str:
        """Take screenshot and return as base64 PNG string."""
        return self.proxy.takeScreenshotAsBase64(path)

    def invoke(self, path: str, method: str, args: list | None = None) -> Any:
        """Invoke a method on the item at path."""
        return self.proxy.invokeMethod(path, method, args)

    # --- Tree Inspection ---

    def list_items(self, path: str = "") -> list[str]:
        """List objectNames of all visual children under item at path."""
        return self.proxy.listItems(path)

    def dump_tree(self, path: str = "", max_depth: int = 5) -> dict:
        """Dump visual tree as nested dict for diagnostics."""
        return self.proxy.dumpTree(path, max_depth)

    # --- Drag ---

    def drag(
        self,
        path: str,
        start_fraction: float = 0.0,
        end_fraction: float = 1.0,
        steps: int = 10,
    ) -> bool:
        """Drag within an item from start_fraction to end_fraction of its width.

        Args:
            path: Item path (e.g. a Slider).
            start_fraction: Starting x position as fraction of width (0.0 = left).
            end_fraction: Ending x position as fraction of width (1.0 = right).
            steps: Number of intermediate mouse move events.
        """
        self.proxy.mousePress(path, start_fraction, 0.5)
        for i in range(1, steps + 1):
            frac = start_fraction + (end_fraction - start_fraction) * (i / steps)
            self.proxy.mouseMove(path, frac, 0.5)
        self.proxy.mouseRelease(path, end_fraction, 0.5)
        return True

    # --- Double Click ---

    def double_click(self, path: str) -> bool:
        """Double-click the center of the item at path."""
        return self.proxy.mouseDoubleClick(path)

    # --- Focus ---

    def has_active_focus(self, path: str) -> bool:
        """Check if item at path has active focus."""
        return self.proxy.hasActiveFocus(path)

    def focus_owner(self) -> str:
        """Return objectName of the item that currently has activeFocus."""
        return self.proxy.focusOwner()

    # --- Window-level Key ---

    def send_key(self, key: str | int, modifier: int = 0) -> bool:
        """Send key to current focus owner WITHOUT changing focus.

        Unlike press_key(path, key) which forces focus to path first,
        this sends the key to whatever currently has focus.
        """
        return self.proxy.sendKeyToWindow(key, modifier)

    # --- Wait Helpers ---

    def wait(self, ms: int) -> bool:
        """Wait for ms milliseconds (server-side sleep)."""
        return self.proxy.wait(ms)

    def wait_for(
        self,
        path: str,
        visible: bool = True,
        timeout: float = 5.0,
    ) -> bool:
        """Wait for an item to become visible (or invisible).

        Args:
            path: Item path.
            visible: If True, wait for visible; if False, wait for invisible.
            timeout: Max seconds to wait.

        Returns:
            True if condition met.

        Raises:
            TimeoutError: If condition not met within timeout.
        """
        deadline = time.monotonic() + timeout
        poll_interval = 0.05

        while time.monotonic() < deadline:
            is_visible = self.exists(path)
            if is_visible == visible:
                return True
            time.sleep(poll_interval)

        raise TimeoutError(
            f"wait_for('{path}', visible={visible}) timed out after {timeout}s"
        )

    def wait_for_property(
        self,
        path: str,
        prop: str,
        expected: str,
        timeout: float = 5.0,
    ) -> bool:
        """Wait until a property matches the expected value.

        Polls the property at 50ms intervals. Returns True when matched.
        Raises TimeoutError if not matched within timeout.
        """
        deadline = time.monotonic() + timeout
        poll_interval = 0.05
        actual = ""

        while time.monotonic() < deadline:
            actual = self.get_property(path, prop)
            if actual == expected:
                return True
            time.sleep(poll_interval)

        raise TimeoutError(
            f"wait_for_property('{path}', '{prop}', '{expected}') "
            f"timed out after {timeout}s. Last value: '{actual}'"
        )

    # --- Visual Verification ---

    def verify_visual(
        self,
        path: str = "",
        name: str = "screenshot",
        output_dir: str = "/tmp/qml_spix_screenshots",
    ) -> str:
        """Take a screenshot and save it for external visual inspection.

        Args:
            path: QML item path (empty for full window).
            name: Screenshot name (becomes the filename).
            output_dir: Where to save. Defaults to /tmp/qml_spix_screenshots.

        Returns:
            Absolute path to the saved PNG.
        """
        from pathlib import Path
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        file_path = str(out / f"{name}.png")
        self.screenshot(path, file_path)
        return file_path

    # --- Assertions ---

    def assert_property(self, path: str, prop: str, expected: str) -> None:
        """Assert that a property has the expected value.

        Raises AssertionError with a descriptive message on failure.
        """
        actual = self.get_property(path, prop)
        if actual != expected:
            raise AssertionError(
                f"Property '{prop}' on '{path}': "
                f"expected '{expected}', got '{actual}'"
            )

    # --- Lifecycle ---

    def get_errors(self) -> list[str]:
        """Return accumulated server errors."""
        return self.proxy.getErrors()

    def quit(self) -> bool:
        """Quit the application."""
        return self.proxy.quit()
