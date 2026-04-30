"""Tests for Phase 1: right-click and mouseClick positional clicking."""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


QML_RIGHT_CLICK = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 200
    height: 200

    MouseArea {
        objectName: "clickTarget"
        width: 200
        height: 200
        acceptedButtons: Qt.LeftButton | Qt.RightButton

        property string lastButton: ""

        onClicked: function(mouse) {
            lastButton = mouse.button === Qt.RightButton ? "right" : "left"
        }
    }
}
"""

QML_POSITION_CLICK = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 200
    height: 100

    Row {
        MouseArea {
            objectName: "leftArea"
            width: 100
            height: 100
            property bool wasClicked: false
            onClicked: wasClicked = true
        }
        MouseArea {
            objectName: "rightArea"
            width: 100
            height: 100
            property bool wasClicked: false
            onClicked: wasClicked = true
        }
    }
}
"""

_port_counter = 19980


def _next_port():
    global _port_counter
    _port_counter += 1
    return _port_counter


def _call_from_thread(func):
    future = Future()

    def _run():
        try:
            future.set_result(func())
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


class TestRightClick:

    def test_right_click_fires_right_button(self, tmp_path, qapp):
        """rightClick should fire onClicked with Qt.RightButton."""
        server, view, proxy = _make_server(tmp_path, QML_RIGHT_CLICK, qapp)
        try:
            _call_from_thread(lambda: proxy.rightClick("clickTarget"))
            QCoreApplication.processEvents()

            last_button = _call_from_thread(
                lambda: proxy.getStringProperty("clickTarget", "lastButton")
            )
            assert last_button == "right"
        finally:
            server.stop()
            view.close()

    def test_left_click_fires_left_button(self, tmp_path, qapp):
        """mouseClick should fire onClicked with Qt.LeftButton (control test)."""
        server, view, proxy = _make_server(tmp_path, QML_RIGHT_CLICK, qapp)
        try:
            _call_from_thread(lambda: proxy.mouseClick("clickTarget"))
            QCoreApplication.processEvents()

            last_button = _call_from_thread(
                lambda: proxy.getStringProperty("clickTarget", "lastButton")
            )
            assert last_button == "left"
        finally:
            server.stop()
            view.close()


class TestMouseClickPosition:

    def test_click_at_center_hits_left_area(self, tmp_path, qapp):
        """mouseClick("leftArea") at default center should hit leftArea."""
        server, view, proxy = _make_server(tmp_path, QML_POSITION_CLICK, qapp)
        try:
            _call_from_thread(lambda: proxy.mouseClick("leftArea"))
            QCoreApplication.processEvents()

            was_clicked = _call_from_thread(
                lambda: proxy.getStringProperty("leftArea", "wasClicked")
            )
            assert was_clicked == "True"
        finally:
            server.stop()
            view.close()

    def test_click_at_position(self, tmp_path, qapp):
        """mouseClick with x_frac/y_frac should click at specified position."""
        server, view, proxy = _make_server(tmp_path, QML_POSITION_CLICK, qapp)
        try:
            # Click leftArea at its center (0.5, 0.5)
            _call_from_thread(lambda: proxy.mouseClick("leftArea", 0.5, 0.5))
            QCoreApplication.processEvents()

            was_clicked = _call_from_thread(
                lambda: proxy.getStringProperty("leftArea", "wasClicked")
            )
            assert was_clicked == "True"
        finally:
            server.stop()
            view.close()
