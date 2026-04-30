"""Tests for Phase 3: QQmlApplicationEngine support."""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickView, QQuickWindow

from qml_spix.engine_resolver import resolve_window
from qml_spix.server import SpixServer


QML_APP_WINDOW = """
import QtQuick
import QtQuick.Controls

ApplicationWindow {
    id: root
    objectName: "appRoot"
    width: 400
    height: 300
    visible: true

    Rectangle {
        objectName: "mainRect"
        width: 200
        height: 100
        color: "lightblue"

        property string testProp: "hello"

        Text {
            objectName: "mainLabel"
            text: "Engine App"
            anchors.centerIn: parent
        }
    }

    Button {
        objectName: "testButton"
        text: "Click Me"
        y: 120
        property bool wasClicked: false
        onClicked: wasClicked = true
    }
}
"""

_port_counter = 20030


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


class TestResolveWindow:

    def test_quickview_returns_self(self, tmp_path, qapp):
        """resolve_window(QQuickView) returns the view itself."""
        qml_file = tmp_path / "test.qml"
        qml_file.write_text('import QtQuick\nItem { width: 100; height: 100 }')
        view = QQuickView()
        view.setSource(QUrl.fromLocalFile(str(qml_file)))
        try:
            result = resolve_window(view)
            assert result is view
        finally:
            view.close()

    def test_engine_returns_window(self, tmp_path, qapp):
        """resolve_window(QQmlApplicationEngine) returns the QQuickWindow root."""
        qml_file = tmp_path / "test.qml"
        qml_file.write_text(QML_APP_WINDOW)
        engine = QQmlApplicationEngine()
        engine.load(QUrl.fromLocalFile(str(qml_file)))
        QCoreApplication.processEvents()
        try:
            result = resolve_window(engine)
            assert isinstance(result, QQuickWindow)
        finally:
            # Clean up
            for root in engine.rootObjects():
                if isinstance(root, QQuickWindow):
                    root.close()

    def test_engine_no_window_raises(self, tmp_path, qapp):
        """resolve_window(engine with no window) raises RuntimeError."""
        qml_file = tmp_path / "test.qml"
        qml_file.write_text('import QtQuick\nQtObject { }')
        engine = QQmlApplicationEngine()
        engine.load(QUrl.fromLocalFile(str(qml_file)))
        QCoreApplication.processEvents()
        try:
            import pytest
            with pytest.raises(RuntimeError, match="no QQuickWindow"):
                resolve_window(engine)
        finally:
            pass


class TestSpixServerWithEngine:

    def test_server_starts_with_engine(self, tmp_path, qapp):
        """SpixServer should accept QQmlApplicationEngine and start."""
        qml_file = tmp_path / "test.qml"
        qml_file.write_text(QML_APP_WINDOW)
        engine = QQmlApplicationEngine()
        engine.load(QUrl.fromLocalFile(str(qml_file)))
        QCoreApplication.processEvents()

        port = _next_port()
        server = SpixServer(engine, port=port)
        server.start()
        time.sleep(0.1)

        proxy = xmlrpc.client.ServerProxy(
            f"http://127.0.0.1:{port}",
            allow_none=True,
        )
        try:
            # Verify basic operations work
            visible = _call_from_thread(
                lambda: proxy.existsAndVisible("mainRect")
            )
            assert visible, "mainRect should be visible"

            # Verify property read
            text = _call_from_thread(
                lambda: proxy.getStringProperty("mainLabel", "text")
            )
            assert text == "Engine App"

            # Verify click works
            _call_from_thread(lambda: proxy.mouseClick("testButton"))
            QCoreApplication.processEvents()
            clicked = _call_from_thread(
                lambda: proxy.getStringProperty("testButton", "wasClicked")
            )
            assert clicked == "True"
        finally:
            server.stop()
            for root in engine.rootObjects():
                if isinstance(root, QQuickWindow):
                    root.close()
