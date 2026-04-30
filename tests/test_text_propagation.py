"""Tests for Phase 0: text propagation in enter_key and send_key_to_window.

Verifies that single-character keys send the character as event.text
so QML Keys.onPressed handlers can read it.
"""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


# --- QML template ---

QML_KEY_TEXT = """
import QtQuick

Item {
    id: root
    objectName: "root"
    width: 200
    height: 200

    Rectangle {
        objectName: "keyTarget"
        width: 100
        height: 100
        focus: true
        color: "lightblue"

        property string lastText: ""
        property string lastKeyName: ""

        Keys.onPressed: function(event) {
            lastText = event.text
            lastKeyName = event.key.toString()
        }
    }
}
"""


# --- Helpers ---

_port_counter = 19960


def _next_port():
    global _port_counter
    _port_counter += 1
    return _port_counter


def _call_from_thread(func):
    """Run func in a background thread, pump Qt events while waiting."""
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
    """Create QQuickView + SpixServer from inline QML."""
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

class TestEnterKeyTextPropagation:
    """Verify enter_key sends character text via event.text."""

    def test_single_char_sends_text(self, tmp_path, qapp):
        """enterKey("keyTarget", "a") should produce event.text == "a"."""
        server, view, proxy = _make_server(tmp_path, QML_KEY_TEXT, qapp)
        try:
            _call_from_thread(lambda: proxy.enterKey("keyTarget", "a"))
            QCoreApplication.processEvents()

            last_text = _call_from_thread(
                lambda: proxy.getStringProperty("keyTarget", "lastText")
            )
            assert last_text == "a", f"Expected 'a', got '{last_text}'"
        finally:
            server.stop()
            view.close()

    def test_space_key_sends_space_text(self, tmp_path, qapp):
        """enterKey("keyTarget", "space") should produce event.text == " "."""
        server, view, proxy = _make_server(tmp_path, QML_KEY_TEXT, qapp)
        try:
            _call_from_thread(lambda: proxy.enterKey("keyTarget", "space"))
            QCoreApplication.processEvents()

            last_text = _call_from_thread(
                lambda: proxy.getStringProperty("keyTarget", "lastText")
            )
            assert last_text == " ", f"Expected ' ', got '{last_text}'"
        finally:
            server.stop()
            view.close()

    def test_named_key_sends_empty_text(self, tmp_path, qapp):
        """enterKey("keyTarget", "escape") should produce event.text == ""."""
        server, view, proxy = _make_server(tmp_path, QML_KEY_TEXT, qapp)
        try:
            _call_from_thread(lambda: proxy.enterKey("keyTarget", "escape"))
            QCoreApplication.processEvents()

            last_text = _call_from_thread(
                lambda: proxy.getStringProperty("keyTarget", "lastText")
            )
            assert last_text == "", f"Expected '', got '{last_text}'"
        finally:
            server.stop()
            view.close()


class TestSendKeyToWindowTextPropagation:
    """Verify sendKeyToWindow sends character text via event.text."""

    def test_single_char_sends_text(self, tmp_path, qapp):
        """sendKeyToWindow("a") should produce event.text == "a" on focused item."""
        server, view, proxy = _make_server(tmp_path, QML_KEY_TEXT, qapp)
        try:
            # Use enterKey to establish active focus (it calls forceActiveFocus)
            _call_from_thread(lambda: proxy.enterKey("keyTarget", "escape"))
            QCoreApplication.processEvents()
            # Reset lastText after the escape key
            _call_from_thread(lambda: proxy.setStringProperty("keyTarget", "lastText", ""))
            QCoreApplication.processEvents()

            _call_from_thread(lambda: proxy.sendKeyToWindow("a"))
            QCoreApplication.processEvents()

            last_text = _call_from_thread(
                lambda: proxy.getStringProperty("keyTarget", "lastText")
            )
            assert last_text == "a", f"Expected 'a', got '{last_text}'"
        finally:
            server.stop()
            view.close()

    def test_space_key_sends_space_text(self, tmp_path, qapp):
        """sendKeyToWindow("space") should produce event.text == " "."""
        server, view, proxy = _make_server(tmp_path, QML_KEY_TEXT, qapp)
        try:
            _call_from_thread(lambda: proxy.enterKey("keyTarget", "escape"))
            QCoreApplication.processEvents()
            _call_from_thread(lambda: proxy.setStringProperty("keyTarget", "lastText", ""))
            QCoreApplication.processEvents()

            _call_from_thread(lambda: proxy.sendKeyToWindow("space"))
            QCoreApplication.processEvents()

            last_text = _call_from_thread(
                lambda: proxy.getStringProperty("keyTarget", "lastText")
            )
            assert last_text == " ", f"Expected ' ', got '{last_text}'"
        finally:
            server.stop()
            view.close()
