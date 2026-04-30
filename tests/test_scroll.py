"""Tests for Phase 1: scroll/wheel events."""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


QML_FLICKABLE = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 200
    height: 200

    Flickable {
        objectName: "flickable"
        width: 200
        height: 200
        contentHeight: 1000
        contentWidth: 200

        Rectangle {
            width: 200
            height: 1000
            gradient: Gradient {
                GradientStop { position: 0.0; color: "red" }
                GradientStop { position: 1.0; color: "blue" }
            }
        }
    }
}
"""

_port_counter = 19990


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


class TestScroll:

    def test_scroll_down_changes_content_y(self, tmp_path, qapp):
        """Scrolling down (negative dy) should increase Flickable contentY."""
        server, view, proxy = _make_server(tmp_path, QML_FLICKABLE, qapp)
        try:
            # Verify initial contentY is 0
            initial_y = _call_from_thread(
                lambda: proxy.getStringProperty("flickable", "contentY")
            )
            assert float(initial_y) == 0.0

            # Scroll down (negative dy = scroll content down)
            _call_from_thread(lambda: proxy.scroll("flickable", 0, -120))
            # Give Flickable time to process the scroll
            for _ in range(10):
                QCoreApplication.processEvents()
                time.sleep(0.02)

            final_y = _call_from_thread(
                lambda: proxy.getStringProperty("flickable", "contentY")
            )
            assert float(final_y) > 0, f"contentY should be > 0 after scroll, got {final_y}"
        finally:
            server.stop()
            view.close()

    def test_scroll_no_change_when_at_boundary(self, tmp_path, qapp):
        """Scrolling up when already at top should keep contentY at 0."""
        server, view, proxy = _make_server(tmp_path, QML_FLICKABLE, qapp)
        try:
            # Scroll up (positive dy) - already at top
            _call_from_thread(lambda: proxy.scroll("flickable", 0, 120))
            for _ in range(5):
                QCoreApplication.processEvents()
                time.sleep(0.02)

            content_y = _call_from_thread(
                lambda: proxy.getStringProperty("flickable", "contentY")
            )
            assert float(content_y) == 0.0
        finally:
            server.stop()
            view.close()
