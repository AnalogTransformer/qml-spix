"""XML-RPC server for Spix-compatible GUI automation.

Runs on a background daemon thread. Marshals all Qt operations to the
main thread via Signal/Slot dispatch (QueuedConnection).
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from typing import Any, Callable
from xmlrpc.server import SimpleXMLRPCServer

from PySide6.QtCore import QCoreApplication, QObject, Qt, QThread, Signal, Slot
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem, QQuickView, QQuickWindow

from qml_spix import bridge
from qml_spix.engine_resolver import resolve_window
from qml_spix.path_resolver import ItemNotFoundError, PathResolver

logger = logging.getLogger("qml_spix")


class _DispatchRequest:
    """Container for a callable + result + synchronization."""

    __slots__ = ("func", "result", "error", "event")

    def __init__(self, func: Callable[[], Any]):
        self.func = func
        self.result: Any = None
        self.error: Exception | None = None
        self.event = threading.Event()


class _MainThreadDispatcher(QObject):
    """Receives dispatch requests on the Qt main thread via signal/slot."""

    dispatch_signal = Signal(object)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.dispatch_signal.connect(self._execute, type=Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _execute(self, request: _DispatchRequest) -> None:
        try:
            request.result = request.func()
        except Exception as e:
            request.error = e
        finally:
            request.event.set()


class _ReusableXMLRPCServer(SimpleXMLRPCServer):
    """SimpleXMLRPCServer with SO_REUSEADDR enabled."""
    allow_reuse_address = True


def is_spix_enabled() -> bool:
    """Check if Spix server should be activated."""
    return "--spix" in sys.argv or os.environ.get("QML_SPIX", "").strip() not in ("", "0")


class SpixServer:
    """Spix-compatible XML-RPC server that embeds into a PySide6 app.

    Args:
        window: The QQuickWindow or QQuickView to automate.
        host: Bind address (default 127.0.0.1 - local only).
        port: TCP port (default 9000, override via SPIX_PORT env var).
        timeout: Max seconds to wait for main-thread dispatch (default 5).
    """

    def __init__(
        self,
        window: QQuickWindow | QQuickView | QQmlApplicationEngine,
        host: str = "127.0.0.1",
        port: int | None = None,
        timeout: float = 5.0,
    ):
        self._window = resolve_window(window)
        self._host = host
        self._port = port or int(os.environ.get("SPIX_PORT", "9000"))
        self._timeout = timeout
        self._errors: list[str] = []
        self._resolver = PathResolver(self._window)
        self._dispatcher = _MainThreadDispatcher()
        self._server: _ReusableXMLRPCServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the XML-RPC server on a background daemon thread."""
        try:
            self._server = _ReusableXMLRPCServer(
                (self._host, self._port),
                logRequests=False,
                allow_none=True,
            )
        except OSError as e:
            logger.error(
                "Failed to bind Spix server on %s:%d - %s. "
                "Is another instance running?",
                self._host, self._port, e,
            )
            raise

        self._register_methods()

        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="spix-xmlrpc",
            daemon=True,
        )
        self._thread.start()
        logger.info("Spix server listening on %s:%d", self._host, self._port)

    def stop(self) -> None:
        """Shut down the server and close the socket."""
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    # --- Main-thread dispatch ---

    def _dispatch_to_main(self, func: Callable[[], Any]) -> Any:
        """Execute func on the Qt main thread and return the result.

        If already on the main thread, execute directly.
        """
        if QThread.currentThread() == QCoreApplication.instance().thread():
            return func()

        request = _DispatchRequest(func)
        self._dispatcher.dispatch_signal.emit(request)

        if not request.event.wait(timeout=self._timeout):
            raise TimeoutError(
                f"Spix dispatch timed out after {self._timeout}s"
            )

        if request.error is not None:
            raise request.error

        return request.result

    def _dispatch_to_main_with_errors(self, func: Callable[[], Any]) -> Any:
        """Dispatch to main thread, recording any errors."""
        try:
            return self._dispatch_to_main(func)
        except Exception as e:
            self._errors.append(f"{type(e).__name__}: {e}")
            raise

    # --- Path resolution helper ---

    def _resolve(self, path: str) -> QQuickItem:
        """Resolve path on the main thread."""
        return self._dispatch_to_main(lambda: self._resolver.resolve(path))

    # --- RPC Methods ---

    def _register_methods(self) -> None:
        """Register all Spix-compatible RPC methods."""
        self._server.register_function(self.mouseClick, "mouseClick")
        self._server.register_function(self.rightClick, "rightClick")
        self._server.register_function(self.scroll, "scroll")
        self._server.register_function(self.selectComboBoxItem, "selectComboBoxItem")
        self._server.register_function(self.dismissPopup, "dismissPopup")
        self._server.register_function(self.inputText, "inputText")
        self._server.register_function(self.enterKey, "enterKey")
        self._server.register_function(self.getStringProperty, "getStringProperty")
        self._server.register_function(self.setStringProperty, "setStringProperty")
        self._server.register_function(self.existsAndVisible, "existsAndVisible")
        self._server.register_function(self.getBoundingBox, "getBoundingBox")
        self._server.register_function(self.takeScreenshot, "takeScreenshot")
        self._server.register_function(self.takeScreenshotAsBase64, "takeScreenshotAsBase64")
        self._server.register_function(self.invokeMethod, "invokeMethod")
        self._server.register_function(self.wait, "wait")
        self._server.register_function(self.waitForItem, "waitForItem")
        self._server.register_function(self.getErrors, "getErrors")
        self._server.register_function(self.quit, "quit")
        self._server.register_function(self.listItems, "listItems")
        self._server.register_function(self.dumpTree, "dumpTree")
        self._server.register_function(self.mousePress, "mousePress")
        self._server.register_function(self.mouseMove, "mouseMove")
        self._server.register_function(self.mouseRelease, "mouseRelease")
        self._server.register_function(self.mouseDoubleClick, "mouseDoubleClick")
        self._server.register_function(self.sendKeyToWindow, "sendKeyToWindow")
        self._server.register_function(self.hasActiveFocus, "hasActiveFocus")
        self._server.register_function(self.focusOwner, "focusOwner")
        self._server.register_introspection_functions()

    def mouseClick(self, path: str, x_frac: float = 0.5, y_frac: float = 0.5) -> bool:
        """Click the item at path at fractional position (default: center)."""
        def _do():
            item = self._resolver.resolve(path)
            if x_frac == 0.5 and y_frac == 0.5:
                bridge.click_item(item, self._window)
            else:
                bridge.click_item_at(item, self._window, x_frac, y_frac)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def rightClick(self, path: str) -> bool:
        """Right-click the center of the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            bridge.right_click_item(item, self._window)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def scroll(self, path: str, dx: int, dy: int) -> bool:
        """Send a wheel/scroll event at the center of the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            bridge.scroll_item(item, self._window, dx, dy)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def selectComboBoxItem(self, path: str, value: str | int) -> bool:
        """Select an item in a ComboBox by text or index.

        Opens the ComboBox popup, finds the item, and selects it.
        """
        def _do():
            item = self._resolver.resolve(path)
            if isinstance(value, int):
                item.setProperty("currentIndex", value)
            else:
                # Find index by text
                model = item.property("model")
                if model is not None:
                    for i, text_val in enumerate(model):
                        if str(text_val) == value:
                            item.setProperty("currentIndex", i)
                            break
                    else:
                        raise ValueError(
                            f"Value '{value}' not found in ComboBox model: {list(model)}"
                        )
            QCoreApplication.processEvents()
            return True
        return self._dispatch_to_main_with_errors(_do)

    def dismissPopup(self, path: str = "") -> bool:
        """Dismiss an open popup/dialog.

        If path is given, closes that specific popup by setting visible=false.
        If path is empty, sends Escape key to the window.
        """
        def _do():
            if path:
                # Find the Popup QObject and close it directly
                from PySide6.QtCore import QObject as _QObject
                popup = self._resolver.root.findChild(
                    _QObject, path,
                    Qt.FindChildOption.FindChildrenRecursively,
                )
                if popup is None:
                    # Try overlay
                    content_item = self._window.contentItem()
                    if content_item:
                        popup = content_item.findChild(
                            _QObject, path,
                            Qt.FindChildOption.FindChildrenRecursively,
                        )
                if popup is not None:
                    popup.setProperty("visible", False)
                    QCoreApplication.processEvents()
                    return True
            # Fallback: send Escape
            bridge.send_key_to_window(self._window, "escape")
            QCoreApplication.processEvents()
            return True
        return self._dispatch_to_main_with_errors(_do)

    def inputText(self, path: str, text: str) -> bool:
        """Type text into the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            bridge.input_text(item, self._window, text)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def enterKey(self, path: str, key_code: str | int, modifier: int = 0) -> bool:
        """Press a key on the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            from PySide6.QtCore import Qt
            bridge.enter_key(item, self._window, key_code, Qt.KeyboardModifier(modifier))
            return True
        return self._dispatch_to_main_with_errors(_do)

    def getStringProperty(self, path: str, prop_name: str) -> str:
        """Get a property value as string."""
        def _do():
            item = self._resolver.resolve(path)
            val = bridge.get_property(item, prop_name)
            return str(val) if val is not None else ""
        return self._dispatch_to_main_with_errors(_do)

    def setStringProperty(self, path: str, prop_name: str, value: str) -> bool:
        """Set a property value from string."""
        def _do():
            item = self._resolver.resolve(path)
            return bridge.set_property(item, prop_name, value)
        return self._dispatch_to_main_with_errors(_do)

    def existsAndVisible(self, path: str) -> bool:
        """Check if item at path exists and is visible."""
        def _do():
            try:
                item = self._resolver.resolve(path)
            except ItemNotFoundError:
                return False
            return bridge.exists_and_visible(item)
        return self._dispatch_to_main_with_errors(_do)

    def getBoundingBox(self, path: str) -> list[int]:
        """Get bounding box [x, y, w, h] in screen coordinates."""
        def _do():
            item = self._resolver.resolve(path)
            return bridge.get_bounding_box(item, self._window)
        return self._dispatch_to_main_with_errors(_do)

    def takeScreenshot(self, path: str, file_path: str) -> str:
        """Take screenshot of item at path (or window if path is empty)."""
        def _do():
            if not path:
                return bridge.screenshot_window(self._window, file_path)
            item = self._resolver.resolve(path)
            return bridge.screenshot_item(item, self._window, file_path)
        return self._dispatch_to_main_with_errors(_do)

    def takeScreenshotAsBase64(self, path: str) -> str:
        """Take screenshot and return as base64 PNG string."""
        def _do():
            if not path:
                return bridge.screenshot_window_as_base64(self._window)
            item = self._resolver.resolve(path)
            return bridge.screenshot_item_as_base64(item, self._window)
        return self._dispatch_to_main_with_errors(_do)

    def invokeMethod(self, path: str, method_name: str, args: list | None = None) -> Any:
        """Invoke a method on the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            return bridge.invoke_method(item, method_name, args)
        return self._dispatch_to_main_with_errors(_do)

    def listItems(self, path: str) -> list[str]:
        """List objectNames of all visual children under item at path."""
        def _do():
            if not path:
                root = self._resolver.root
            else:
                root = self._resolver.resolve(path)
            return bridge.list_visual_items(root)
        return self._dispatch_to_main_with_errors(_do)

    def dumpTree(self, path: str, max_depth: int = 5) -> dict:
        """Dump visual tree as nested dict for diagnostics."""
        def _do():
            if not path:
                root = self._resolver.root
            else:
                root = self._resolver.resolve(path)
            return bridge.dump_visual_tree(root, max_depth)
        return self._dispatch_to_main_with_errors(_do)

    def mousePress(self, path: str, x_frac: float = 0.5, y_frac: float = 0.5) -> bool:
        """Press mouse at fractional position within item."""
        def _do():
            item = self._resolver.resolve(path)
            from PySide6.QtCore import QPointF
            pos = QPointF(item.width() * x_frac, item.height() * y_frac)
            bridge.mouse_press(item, self._window, pos)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def mouseMove(self, path: str, x_frac: float, y_frac: float) -> bool:
        """Move mouse to fractional position within item (button held)."""
        def _do():
            item = self._resolver.resolve(path)
            from PySide6.QtCore import QPointF
            pos = QPointF(item.width() * x_frac, item.height() * y_frac)
            scene_pos = item.mapToScene(pos)
            bridge.mouse_move(self._window, scene_pos)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def mouseRelease(self, path: str, x_frac: float = 0.5, y_frac: float = 0.5) -> bool:
        """Release mouse at fractional position within item."""
        def _do():
            item = self._resolver.resolve(path)
            from PySide6.QtCore import QPointF
            pos = QPointF(item.width() * x_frac, item.height() * y_frac)
            scene_pos = item.mapToScene(pos)
            bridge.mouse_release(self._window, scene_pos)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def mouseDoubleClick(self, path: str) -> bool:
        """Double-click the center of the item at path."""
        def _do():
            item = self._resolver.resolve(path)
            bridge.double_click_item(item, self._window)
            return True
        return self._dispatch_to_main_with_errors(_do)

    def sendKeyToWindow(self, key_name: str, modifier: int = 0) -> bool:
        """Send key to current focus owner WITHOUT changing focus."""
        def _do():
            from PySide6.QtCore import Qt
            bridge.send_key_to_window(self._window, key_name, Qt.KeyboardModifier(modifier))
            return True
        return self._dispatch_to_main_with_errors(_do)

    def hasActiveFocus(self, path: str) -> bool:
        """Check if item at path has active focus."""
        def _do():
            item = self._resolver.resolve(path)
            return bridge.get_active_focus(item)
        return self._dispatch_to_main_with_errors(_do)

    def focusOwner(self) -> str:
        """Return objectName of the item that currently has activeFocus."""
        def _do():
            return bridge.find_focus_owner(self._resolver.root)
        return self._dispatch_to_main_with_errors(_do)

    def wait(self, ms: int) -> bool:
        """Wait for ms milliseconds. Runs on server thread - does NOT block main thread."""
        time.sleep(ms / 1000.0)
        return True

    def waitForItem(self, path: str, timeout_ms: int = 5000) -> bool:
        """Wait for item to become visible. Polls from server thread.

        Each iteration dispatches a single existsAndVisible probe to the
        main thread, then sleeps on the server thread if not found.
        Critical: sleep on server thread, NOT main thread.
        """
        deadline = time.monotonic() + (timeout_ms / 1000.0)
        poll_interval = 0.05  # 50ms

        while time.monotonic() < deadline:
            if self.existsAndVisible(path):
                return True
            time.sleep(poll_interval)

        return False

    def getErrors(self) -> list[str]:
        """Return accumulated errors and clear the list."""
        errors = list(self._errors)
        self._errors.clear()
        return errors

    def quit(self) -> bool:
        """Quit the application."""
        def _do():
            QCoreApplication.quit()
            return True
        return self._dispatch_to_main_with_errors(_do)
