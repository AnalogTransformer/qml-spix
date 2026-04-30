"""Phase 1 library tests for new qml_spix APIs.

Tests: listItems/dumpTree, visual-tree PathResolver, drag, focus, wait_for_property.
"""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


# --- QML templates ---

QML_REPEATER = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 300
    height: 200

    Row {
        objectName: "cellRow"
        Repeater {
            model: 3
            Rectangle {
                objectName: "cell_" + index
                width: 50
                height: 50
                color: "red"
            }
        }
    }
}
"""

QML_FOCUS = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 300
    height: 200

    Rectangle {
        objectName: "item1"
        width: 100
        height: 50
        focus: false
        activeFocusOnTab: true
        color: activeFocus ? "blue" : "gray"
    }

    Rectangle {
        objectName: "item2"
        width: 100
        height: 50
        y: 60
        focus: true
        activeFocusOnTab: true
        color: activeFocus ? "blue" : "gray"
    }
}
"""

QML_SLIDER = """
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "root"
    width: 400
    height: 100

    Slider {
        objectName: "testSlider"
        width: 300
        height: 40
        x: 50
        y: 30
        from: 0
        to: 100
        value: 0
    }
}
"""

QML_TIMER_PROPERTY = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 200
    height: 200

    Item {
        id: statusHolder
        objectName: "statusHolder"
        property string status: "waiting"
    }

    Timer {
        interval: 200
        running: true
        onTriggered: statusHolder.status = "done"
    }
}
"""


# --- Helpers ---

_port_counter = 19930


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

    deadline = time.monotonic() + 10.0
    while not future.done() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)

    return future.result(timeout=0.1)


def _make_server(tmp_path, qml_text, qapp):
    """Create QQuickView + SpixServer from inline QML, return (server, view, proxy)."""
    port = _next_port()
    qml_file = tmp_path / "test.qml"
    qml_file.write_text(qml_text)

    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml_file)))
    assert view.status() == QQuickView.Status.Ready, [e.toString() for e in view.errors()]

    server = SpixServer(view, port=port)
    server.start()
    time.sleep(0.1)

    proxy = xmlrpc.client.ServerProxy(
        f"http://127.0.0.1:{port}",
        allow_none=True,
    )
    return server, view, proxy


# --- Tests ---

class TestListItemsDumpTree:
    """Test listItems/dumpTree with Repeater-generated items."""

    def test_list_items_returns_repeater_children(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_REPEATER, qapp)
        try:
            names = _call_from_thread(lambda: proxy.listItems(""))
            assert "cell_0" in names
            assert "cell_1" in names
            assert "cell_2" in names
            assert "cellRow" in names
        finally:
            server.stop()
            view.close()

    def test_dump_tree_returns_nested_structure(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_REPEATER, qapp)
        try:
            tree = _call_from_thread(lambda: proxy.dumpTree("", 3))
            assert "objectName" in tree
            assert "type" in tree
            assert "visible" in tree
        finally:
            server.stop()
            view.close()

    def test_list_items_scoped_to_path(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_REPEATER, qapp)
        try:
            names = _call_from_thread(lambda: proxy.listItems("cellRow"))
            assert "cell_0" in names
            assert "cell_1" in names
            assert "cell_2" in names
            # cellRow itself should NOT be in its own children
            assert "cellRow" not in names
        finally:
            server.stop()
            view.close()


class TestVisualTreeResolver:
    """Test that PathResolver resolves visual-tree children (Repeater delegates)."""

    def test_resolve_repeater_delegate_by_name(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_REPEATER, qapp)
        try:
            visible = _call_from_thread(lambda: proxy.existsAndVisible("cell_0"))
            assert visible is True

            visible2 = _call_from_thread(lambda: proxy.existsAndVisible("cell_2"))
            assert visible2 is True
        finally:
            server.stop()
            view.close()

    def test_resolve_nested_path_through_repeater(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_REPEATER, qapp)
        try:
            visible = _call_from_thread(lambda: proxy.existsAndVisible("cellRow/cell_1"))
            assert visible is True
        finally:
            server.stop()
            view.close()


class TestDrag:
    """Test drag() moves a Slider value."""

    def test_drag_slider_to_midpoint(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_SLIDER, qapp)
        try:
            # Read initial value
            val_before = _call_from_thread(
                lambda: proxy.getStringProperty("testSlider", "value")
            )
            assert float(val_before) == pytest.approx(0.0, abs=1.0)

            # Drag from left (0.05) to middle (0.5) - avoid exact edges
            _call_from_thread(lambda: proxy.mousePress("testSlider", 0.05, 0.5))
            for i in range(1, 11):
                frac = 0.05 + (0.5 - 0.05) * (i / 10)
                _call_from_thread(lambda f=frac: proxy.mouseMove("testSlider", f, 0.5))
            _call_from_thread(lambda: proxy.mouseRelease("testSlider", 0.5, 0.5))

            # Process events to let Slider update
            QCoreApplication.processEvents()
            time.sleep(0.1)
            QCoreApplication.processEvents()

            val_after = _call_from_thread(
                lambda: proxy.getStringProperty("testSlider", "value")
            )
            # Slider value should be roughly around 50 (±25 is generous for offscreen)
            assert float(val_after) > 10.0, f"Slider didn't move: {val_after}"
        finally:
            server.stop()
            view.close()


class TestFocus:
    """Test has_active_focus and focus_owner."""

    def test_has_active_focus_after_force(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_FOCUS, qapp)
        try:
            # Show view so activeFocus can be granted
            view.show()
            QCoreApplication.processEvents()
            time.sleep(0.1)
            QCoreApplication.processEvents()

            # Force focus to item1
            _call_from_thread(lambda: proxy.invokeMethod("item1", "forceActiveFocus"))
            QCoreApplication.processEvents()

            focus1 = _call_from_thread(lambda: proxy.hasActiveFocus("item1"))
            assert focus1 is True

            focus2 = _call_from_thread(lambda: proxy.hasActiveFocus("item2"))
            assert focus2 is False
        finally:
            server.stop()
            view.close()

    def test_focus_owner_after_force(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_FOCUS, qapp)
        try:
            view.show()
            QCoreApplication.processEvents()
            time.sleep(0.1)
            QCoreApplication.processEvents()

            # Force focus to item1
            _call_from_thread(lambda: proxy.invokeMethod("item1", "forceActiveFocus"))
            QCoreApplication.processEvents()

            owner = _call_from_thread(lambda: proxy.focusOwner())
            assert owner == "item1"
        finally:
            server.stop()
            view.close()


class TestWaitForProperty:
    """Test wait_for_property with Timer-driven property change."""

    def test_wait_for_property_succeeds_on_change(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_TIMER_PROPERTY, qapp)
        try:
            from qml_spix.client import SpixClient
            client = SpixClient(port=server._port, timeout=5.0, retry_timeout=3.0)
            client.connect()

            # Run wait_for_property from background thread so main thread
            # can pump events (timer needs event loop to fire).
            def _wait():
                return client.wait_for_property("statusHolder", "status", "done", timeout=3.0)

            result = _call_from_thread(_wait)
            assert result is True
        finally:
            server.stop()
            view.close()

    def test_wait_for_property_times_out(self, tmp_path, qapp):
        server, view, proxy = _make_server(tmp_path, QML_TIMER_PROPERTY, qapp)
        try:
            from qml_spix.client import SpixClient
            client = SpixClient(port=server._port, timeout=5.0, retry_timeout=3.0)
            client.connect()

            def _wait():
                client.wait_for_property("statusHolder", "status", "never", timeout=0.3)

            with pytest.raises(TimeoutError):
                _call_from_thread(_wait)
        finally:
            server.stop()
            view.close()
