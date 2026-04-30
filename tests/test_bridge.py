"""Tests for bridge layer - Qt interaction functions."""

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQuick import QQuickView

from qml_spix import bridge


QML_BRIDGE_TEST = """
import QtQuick

Item {
    objectName: "root"
    width: 200
    height: 200

    property bool wasClicked: false
    property string testString: "hello"
    property int testInt: 42
    property real testFloat: 3.14
    property bool testBool: true

    Rectangle {
        objectName: "clickTarget"
        width: 100
        height: 50
        x: 50
        y: 50
        color: "red"

        MouseArea {
            anchors.fill: parent
            onClicked: root.wasClicked = true
        }
    }

    Rectangle {
        objectName: "colorBox"
        width: 50
        height: 50
        color: "#00ff00"
    }
}
"""


@pytest.fixture
def view(tmp_path, qapp):
    """Create a QQuickView with bridge test QML."""
    qml_file = tmp_path / "bridge_test.qml"
    qml_file.write_text(QML_BRIDGE_TEST)
    v = QQuickView()
    v.setSource(QUrl.fromLocalFile(str(qml_file)))
    assert v.status() == QQuickView.Status.Ready, (
        f"QML load failed: {[e.toString() for e in v.errors()]}"
    )
    yield v
    v.close()


@pytest.fixture
def root(view):
    return view.rootObject()


class TestGetSetProperty:
    """Property read/write round-trips."""

    def test_string_property(self, root):
        assert bridge.get_property(root, "testString") == "hello"
        bridge.set_property(root, "testString", "world")
        assert bridge.get_property(root, "testString") == "world"

    def test_int_property(self, root):
        assert bridge.get_property(root, "testInt") == 42
        bridge.set_property(root, "testInt", 99)
        assert bridge.get_property(root, "testInt") == 99

    def test_float_property(self, root):
        val = bridge.get_property(root, "testFloat")
        assert abs(val - 3.14) < 0.01
        bridge.set_property(root, "testFloat", 2.71)
        assert abs(bridge.get_property(root, "testFloat") - 2.71) < 0.01

    def test_bool_property(self, root):
        assert bridge.get_property(root, "testBool") is True
        bridge.set_property(root, "testBool", False)
        assert bridge.get_property(root, "testBool") is False


class TestExistsAndVisible:
    """Visibility checks."""

    def test_visible_item(self, root):
        assert bridge.exists_and_visible(root) is True

    def test_none_item(self):
        assert bridge.exists_and_visible(None) is False


class TestScreenshot:
    """Screenshot to file (Verify - offscreen may produce empty images)."""

    def test_screenshot_window_creates_file(self, view, tmp_path):
        out = tmp_path / "screenshot.png"
        result = bridge.screenshot_window(view, str(out))
        assert result == str(out)
        assert out.exists()
        assert out.stat().st_size > 0
