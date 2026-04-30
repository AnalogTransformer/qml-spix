"""Tests for PathResolver - QObject tree traversal via objectName."""

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQuick import QQuickView

from qml_spix.path_resolver import PathResolver, ItemNotFoundError


QML_TREE = """
import QtQuick

Item {
    objectName: "root"

    Item {
        objectName: "titleBar"

        Item {
            objectName: "settingsButton"
        }

        Item {
            objectName: "closeButton"
        }
    }

    Item {
        objectName: "content"

        Item {
            objectName: "panel"

            Item {
                objectName: "deepChild"
            }
        }
    }
}
"""


@pytest.fixture
def view(tmp_path, qapp):
    """Create a QQuickView with a test QML tree (no display needed)."""
    qml_file = tmp_path / "test_tree.qml"
    qml_file.write_text(QML_TREE)
    v = QQuickView()
    v.setSource(QUrl.fromLocalFile(str(qml_file)))
    assert v.status() == QQuickView.Status.Ready, (
        f"QML load failed: {[e.toString() for e in v.errors()]}"
    )
    yield v
    v.close()


@pytest.fixture
def resolver(view):
    return PathResolver(view)


class TestPathResolver:
    """Path resolution against a real QML object tree."""

    def test_single_segment(self, resolver):
        item = resolver.resolve("titleBar")
        assert item.objectName() == "titleBar"

    def test_two_segments(self, resolver):
        item = resolver.resolve("titleBar/settingsButton")
        assert item.objectName() == "settingsButton"

    def test_deep_path(self, resolver):
        item = resolver.resolve("content/panel/deepChild")
        assert item.objectName() == "deepChild"

    def test_skip_level(self, resolver):
        """findChild with FindChildrenRecursively allows skipping levels."""
        item = resolver.resolve("content/deepChild")
        assert item.objectName() == "deepChild"

    def test_sibling_selection(self, resolver):
        btn = resolver.resolve("titleBar/closeButton")
        assert btn.objectName() == "closeButton"

    def test_root_is_implicit(self, resolver):
        """Paths should NOT include the root objectName."""
        item = resolver.resolve("titleBar")
        assert item is not None


class TestItemNotFoundError:
    """Error diagnostics for missing items."""

    def test_nonexistent_path(self, resolver):
        with pytest.raises(ItemNotFoundError) as exc_info:
            resolver.resolve("nonexistent")
        err = exc_info.value
        assert err.failed_segment == "nonexistent"
        assert "titleBar" in str(err) or len(err.available) > 0

    def test_nonexistent_nested(self, resolver):
        with pytest.raises(ItemNotFoundError) as exc_info:
            resolver.resolve("titleBar/nonexistent")
        err = exc_info.value
        assert err.resolved == ["titleBar"]
        assert err.failed_segment == "nonexistent"

    def test_error_includes_available_children(self, resolver):
        with pytest.raises(ItemNotFoundError) as exc_info:
            resolver.resolve("titleBar/missing")
        msg = str(exc_info.value)
        assert "settingsButton" in msg or "closeButton" in msg

    def test_empty_path_raises_value_error(self, resolver):
        with pytest.raises(ValueError):
            resolver.resolve("")

    def test_whitespace_path_raises_value_error(self, resolver):
        with pytest.raises(ValueError):
            resolver.resolve("   ")


QML_TEXT_TREE = """
import QtQuick

Item {
    objectName: "root"

    Text {
        objectName: "label1"
        text: "Click Me"
    }

    Text {
        objectName: "label2"
        text: "Settings"
    }

    Item {
        objectName: "container"

        Text {
            objectName: "nestedLabel"
            text: "Nested Text"
        }
    }
}
"""


@pytest.fixture
def text_view(tmp_path, qapp):
    """QML tree with text properties for quoted-text selector tests."""
    qml_file = tmp_path / "text_tree.qml"
    qml_file.write_text(QML_TEXT_TREE)
    v = QQuickView()
    v.setSource(QUrl.fromLocalFile(str(qml_file)))
    assert v.status() == QQuickView.Status.Ready
    yield v
    v.close()


@pytest.fixture
def text_resolver(text_view):
    return PathResolver(text_view)


class TestQuotedTextSelector:
    """Quoted segments match items by their 'text' property."""

    def test_find_by_text(self, text_resolver):
        item = text_resolver.resolve('"Click Me"')
        assert item.objectName() == "label1"

    def test_find_different_text(self, text_resolver):
        item = text_resolver.resolve('"Settings"')
        assert item.objectName() == "label2"

    def test_quoted_text_scoped_under_parent(self, text_resolver):
        item = text_resolver.resolve('container/"Nested Text"')
        assert item.objectName() == "nestedLabel"

    def test_quoted_text_not_found_raises(self, text_resolver):
        with pytest.raises(ItemNotFoundError) as exc_info:
            text_resolver.resolve('"Does Not Exist"')
        assert exc_info.value.failed_segment == '"Does Not Exist"'
