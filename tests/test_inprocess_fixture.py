"""Tests for Phase 4: In-process fixture and port allocator."""

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.fixtures import allocate_port, run_on_bg_thread


QML_SIMPLE = """
import QtQuick

Item {
    width: 200
    height: 200

    Rectangle {
        objectName: "testRect"
        width: 100
        height: 50
        color: "blue"
        property string label: "hello"
    }

    Rectangle {
        objectName: "clickTarget"
        x: 0; y: 60
        width: 100; height: 50
        color: "red"
        property bool wasClicked: false

        MouseArea {
            anchors.fill: parent
            onClicked: parent.wasClicked = true
        }
    }
}
"""


def create_simple_view(qapp, qml_text=None):
    """Factory for creating a QQuickView with inline QML."""
    import tempfile
    from pathlib import Path
    tmp_dir = tempfile.mkdtemp()
    qml_file = Path(tmp_dir) / "test.qml"
    qml_file.write_text(qml_text or QML_SIMPLE)
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml_file)))
    return view


class TestRunOnBgThread:

    def test_returns_value(self, qapp):
        """run_on_bg_thread returns the function's return value."""
        result = run_on_bg_thread(lambda: 42)
        assert result == 42

    def test_raises_exception(self, qapp):
        """run_on_bg_thread propagates exceptions from the function."""
        def _fail():
            raise ValueError("test error")

        with pytest.raises(ValueError, match="test error"):
            run_on_bg_thread(_fail)

    def test_timeout(self, qapp):
        """run_on_bg_thread raises TimeoutError when function takes too long."""
        import time

        def _slow():
            time.sleep(5)
            return "done"

        with pytest.raises(TimeoutError):
            run_on_bg_thread(_slow, timeout=0.2)


class TestAllocatePort:

    def test_returns_int(self):
        """allocate_port returns an integer."""
        port = allocate_port()
        assert isinstance(port, int)
        assert 1024 <= port <= 65535

    def test_unique_ports(self):
        """allocate_port returns unique ports across 50 calls."""
        ports = [allocate_port() for _ in range(50)]
        assert len(set(ports)) == 50, f"Got {len(set(ports))} unique out of 50"


class TestSpixInprocess:

    @pytest.mark.spix_inprocess(create_app=create_simple_view)
    def test_click_and_read_property(self, spix_inprocess):
        """In-process fixture allows click and property read."""
        proxy, view, bg_thread = spix_inprocess

        # Read initial property
        label = bg_thread(lambda: proxy.getStringProperty("testRect", "label"))
        assert label == "hello"

        # Click and verify
        bg_thread(lambda: proxy.mouseClick("clickTarget"))
        QCoreApplication.processEvents()
        clicked = bg_thread(
            lambda: proxy.getStringProperty("clickTarget", "wasClicked")
        )
        assert clicked == "True"

    @pytest.mark.spix_inprocess(create_app=create_simple_view)
    def test_exists_and_visible(self, spix_inprocess):
        """In-process fixture can check element visibility."""
        proxy, view, bg_thread = spix_inprocess

        visible = bg_thread(lambda: proxy.existsAndVisible("testRect"))
        assert visible

        missing = bg_thread(lambda: proxy.existsAndVisible("nonexistent"))
        assert not missing
