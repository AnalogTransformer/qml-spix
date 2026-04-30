"""Tests for Phase 2: Overlay & Popup resolution, ComboBox selection, dismissPopup."""

import threading
import time
import xmlrpc.client
from concurrent.futures import Future

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer


QML_POPUP = """
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "root"
    width: 300
    height: 300

    Button {
        objectName: "openButton"
        text: "Open Popup"
        onClicked: testPopup.open()
    }

    Popup {
        id: testPopup
        objectName: "testPopup"
        x: 50
        y: 50
        width: 200
        height: 200
        modal: false

        Rectangle {
            objectName: "popupContent"
            anchors.fill: parent
            color: "lightyellow"

            Text {
                objectName: "popupLabel"
                text: "I am a popup"
                anchors.centerIn: parent
            }
        }
    }
}
"""

QML_COMBOBOX = """
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "root"
    width: 300
    height: 300

    ComboBox {
        objectName: "testCombo"
        model: ["Alpha", "Beta", "Gamma"]
        width: 200
    }
}
"""

QML_DIALOG = """
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "root"
    width: 300
    height: 300

    Button {
        objectName: "openDialog"
        text: "Open Dialog"
        onClicked: testDialog.open()
    }

    Dialog {
        id: testDialog
        objectName: "testDialog"
        title: "Test Dialog"
        width: 200
        height: 150
        x: 50
        y: 50
        modal: false
        closePolicy: Popup.CloseOnEscape

        Label {
            text: "Dialog content"
        }
    }
}
"""

_port_counter = 20010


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


class TestPopupResolution:

    def test_popup_visible_after_open(self, tmp_path, qapp):
        """Popup objectName should be resolvable after opening."""
        server, view, proxy = _make_server(tmp_path, QML_POPUP, qapp)
        try:
            # Click button to open popup
            _call_from_thread(lambda: proxy.mouseClick("openButton"))
            for _ in range(10):
                QCoreApplication.processEvents()
                time.sleep(0.02)

            # Popup content items should be visible (resolved via Overlay)
            visible_after = _call_from_thread(
                lambda: proxy.existsAndVisible("popupContent")
            )
            assert visible_after, "Popup content should be visible after opening"

            # Popup objectName should also resolve (to contentItem)
            visible_popup = _call_from_thread(
                lambda: proxy.existsAndVisible("testPopup")
            )
            assert visible_popup, "Popup should be resolvable after opening"
        finally:
            server.stop()
            view.close()


class TestSelectComboBoxItem:

    def test_select_by_text(self, tmp_path, qapp):
        """selectComboBoxItem should change currentText."""
        server, view, proxy = _make_server(tmp_path, QML_COMBOBOX, qapp)
        try:
            # Initial state
            initial = _call_from_thread(
                lambda: proxy.getStringProperty("testCombo", "currentText")
            )
            assert initial == "Alpha"

            # Select by text
            _call_from_thread(
                lambda: proxy.selectComboBoxItem("testCombo", "Beta")
            )
            QCoreApplication.processEvents()

            current = _call_from_thread(
                lambda: proxy.getStringProperty("testCombo", "currentText")
            )
            assert current == "Beta"
        finally:
            server.stop()
            view.close()

    def test_select_by_index(self, tmp_path, qapp):
        """selectComboBoxItem with int should set currentIndex."""
        server, view, proxy = _make_server(tmp_path, QML_COMBOBOX, qapp)
        try:
            _call_from_thread(
                lambda: proxy.selectComboBoxItem("testCombo", 2)
            )
            QCoreApplication.processEvents()

            current = _call_from_thread(
                lambda: proxy.getStringProperty("testCombo", "currentText")
            )
            assert current == "Gamma"
        finally:
            server.stop()
            view.close()


class TestDismissPopup:

    def test_dismiss_dialog(self, tmp_path, qapp):
        """dismissPopup should close an open dialog."""
        server, view, proxy = _make_server(tmp_path, QML_DIALOG, qapp)
        try:
            # Open dialog
            _call_from_thread(lambda: proxy.mouseClick("openDialog"))
            for _ in range(10):
                QCoreApplication.processEvents()
                time.sleep(0.02)

            # Verify dialog is open
            visible = _call_from_thread(
                lambda: proxy.existsAndVisible("testDialog")
            )
            assert visible, "Dialog should be visible after opening"

            # Dismiss by name - directly sets visible=false on the Dialog
            _call_from_thread(lambda: proxy.dismissPopup("testDialog"))
            for _ in range(10):
                QCoreApplication.processEvents()
                time.sleep(0.02)

            # Verify dialog is closed
            visible_after = _call_from_thread(
                lambda: proxy.existsAndVisible("testDialog")
            )
            assert not visible_after, "Dialog should be closed after dismissPopup"
        finally:
            server.stop()
            view.close()
