"""Integration tests for XML-RPC server + client round-trip.

The main challenge is that the Qt event loop must be pumping for
QueuedConnection dispatch to work. In tests, we run RPC calls from a
background thread and pump events on the main thread while waiting.
"""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

import pytest
from PySide6.QtCore import QCoreApplication, QThread, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


QML_SERVER_TEST = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 300
    height: 200

    property bool buttonClicked: false
    property int clickCount: 0

    Item {
        objectName: "statusHolder"
        property string statusText: "idle"
    }

    Rectangle {
        objectName: "testButton"
        width: 100
        height: 50
        x: 100
        y: 75
        color: "blue"

        Text {
            anchors.centerIn: parent
            text: "Click Me"
            color: "white"
        }

        MouseArea {
            anchors.fill: parent
            onClicked: {
                root.buttonClicked = true
                root.clickCount += 1
            }
        }
    }

    Rectangle {
        objectName: "colorBox"
        width: 50
        height: 50
        x: 10
        y: 10
        color: "#00ff00"

        function greet(name) { return "hello " + name }
    }

    Item {
        objectName: "hiddenItem"
        visible: false
    }

    Item {
        objectName: "delayedItem"
        visible: false

        Timer {
            interval: 200
            running: true
            onTriggered: parent.visible = true
        }
    }
}
"""


_port_counter = 19870


def _next_port():
    global _port_counter
    _port_counter += 1
    return _port_counter


def _call_from_thread(func):
    """Run func in a background thread, pump Qt events while waiting."""
    future = Future()

    def _run():
        try:
            result = func()
            future.set_result(result)
        except Exception as e:
            future.set_exception(e)

    t = threading.Thread(target=_run, daemon=True)
    t.start()

    # Pump Qt events while waiting for the background thread
    deadline = time.monotonic() + 10.0
    while not future.done() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)

    return future.result(timeout=0.1)


@pytest.fixture
def server_view(tmp_path, qapp):
    """Create QQuickView + SpixServer, yield (server, view, proxy)."""
    port = _next_port()
    qml_file = tmp_path / "server_test.qml"
    qml_file.write_text(QML_SERVER_TEST)

    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml_file)))
    assert view.status() == QQuickView.Status.Ready

    server = SpixServer(view, port=port)
    server.start()
    time.sleep(0.1)

    proxy = xmlrpc.client.ServerProxy(
        f"http://127.0.0.1:{port}",
        allow_none=True,
    )

    yield server, view, proxy

    server.stop()
    view.close()


class TestServerStartup:
    """Server binds and responds to introspection calls."""

    def test_list_methods(self, server_view):
        _, _, proxy = server_view
        # listMethods doesn't need dispatch - pure server-side
        methods = proxy.system.listMethods()
        assert "mouseClick" in methods
        assert "inputText" in methods
        assert "existsAndVisible" in methods
        assert "getStringProperty" in methods
        assert "getBoundingBox" in methods
        assert "takeScreenshot" in methods
        assert "wait" in methods
        assert "quit" in methods

    def test_exists_and_visible(self, server_view):
        _, _, proxy = server_view
        result = _call_from_thread(lambda: proxy.existsAndVisible("testButton"))
        assert result is True

    def test_hidden_item_not_visible(self, server_view):
        _, _, proxy = server_view
        result = _call_from_thread(lambda: proxy.existsAndVisible("hiddenItem"))
        assert result is False

    def test_nonexistent_item(self, server_view):
        _, _, proxy = server_view
        result = _call_from_thread(lambda: proxy.existsAndVisible("doesNotExist"))
        assert result is False


class TestThreadMarshalling:
    """Dispatch executes on the main thread."""

    def test_dispatch_runs_on_main_thread(self, server_view):
        server, _, _ = server_view
        main_thread = QCoreApplication.instance().thread()

        def _check():
            return server._dispatch_to_main(lambda: QThread.currentThread())

        result = _call_from_thread(_check)
        assert result == main_thread


class TestMouseClickRoundTrip:
    """Full RPC round-trip: client -> server -> Qt event -> property change."""

    def test_click_changes_property(self, server_view):
        _, view, proxy = server_view
        root = view.rootObject()
        assert root.property("buttonClicked") is False

        _call_from_thread(lambda: proxy.mouseClick("testButton"))
        QCoreApplication.processEvents()

        assert root.property("buttonClicked") is True


class TestGetSetProperty:
    """Property read/write via RPC."""

    def test_get_string_property(self, server_view):
        _, _, proxy = server_view
        val = _call_from_thread(lambda: proxy.getStringProperty("statusHolder", "statusText"))
        assert val == "idle"

    def test_set_string_property(self, server_view):
        _, _, proxy = server_view
        _call_from_thread(lambda: proxy.setStringProperty("statusHolder", "statusText", "modified"))
        QCoreApplication.processEvents()
        val = _call_from_thread(lambda: proxy.getStringProperty("statusHolder", "statusText"))
        assert val == "modified"


class TestRepeatedClicks:
    """Stress test - repeated clicks must all register."""

    def test_ten_clicks_all_counted(self, server_view):
        _, view, proxy = server_view
        root = view.rootObject()
        assert root.property("clickCount") == 0

        for _ in range(10):
            _call_from_thread(lambda: proxy.mouseClick("testButton"))
            QCoreApplication.processEvents()

        assert root.property("clickCount") == 10


class TestScreenshotRPC:
    """Screenshot round-trip via RPC."""

    def test_take_screenshot_to_file(self, server_view, tmp_path):
        _, _, proxy = server_view
        out = str(tmp_path / "shot.png")
        result = _call_from_thread(lambda: proxy.takeScreenshot("", out))
        assert result == out
        assert (tmp_path / "shot.png").exists()
        assert (tmp_path / "shot.png").stat().st_size > 0

    def test_take_screenshot_as_base64(self, server_view):
        _, _, proxy = server_view
        b64 = _call_from_thread(lambda: proxy.takeScreenshotAsBase64(""))
        assert isinstance(b64, str)
        assert len(b64) > 100  # non-trivial base64 string
        # Verify it's valid base64
        import base64
        data = base64.b64decode(b64)
        assert data[:4] == b'\x89PNG'  # PNG magic bytes


class TestInvokeMethod:
    """invokeMethod RPC."""

    def test_invoke_qml_method(self, server_view):
        _, _, proxy = server_view
        result = _call_from_thread(
            lambda: proxy.invokeMethod("colorBox", "greet", ["world"])
        )
        assert result == "hello world"


class TestWaitForItem:
    """waitForItem polls until item becomes visible."""

    def test_wait_for_delayed_item(self, server_view):
        """delayedItem starts hidden, becomes visible after 200ms timer."""
        _, _, proxy = server_view
        # Should return True once the timer fires
        result = _call_from_thread(lambda: proxy.waitForItem("delayedItem", 3000))
        assert result is True

    def test_wait_for_nonexistent_times_out(self, server_view):
        _, _, proxy = server_view
        result = _call_from_thread(lambda: proxy.waitForItem("nope", 300))
        assert result is False


class TestGetErrors:
    """getErrors returns errors from failed RPC calls."""

    def test_errors_populated_after_bad_call(self, server_view):
        _, _, proxy = server_view
        # Trigger an error - resolve a nonexistent path via a method that records
        try:
            _call_from_thread(lambda: proxy.getBoundingBox("doesNotExist"))
        except Exception:
            pass

        errors = _call_from_thread(lambda: proxy.getErrors())
        assert len(errors) >= 1
        assert "ItemNotFoundError" in errors[0]

    def test_errors_cleared_after_get(self, server_view):
        _, _, proxy = server_view
        # Trigger, get, then verify empty
        try:
            _call_from_thread(lambda: proxy.getBoundingBox("nope"))
        except Exception:
            pass
        _call_from_thread(lambda: proxy.getErrors())  # drain
        errors = _call_from_thread(lambda: proxy.getErrors())
        assert errors == []


class TestBoundingBox:
    """getBoundingBox returns [x, y, w, h]."""

    def test_bounding_box_shape(self, server_view):
        _, _, proxy = server_view
        box = _call_from_thread(lambda: proxy.getBoundingBox("testButton"))
        assert isinstance(box, list)
        assert len(box) == 4
        # width and height should match the QML (100x50)
        assert box[2] == 100
        assert box[3] == 50
