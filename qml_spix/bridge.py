"""Bridge layer - translates high-level commands into PySide6 API calls.

All methods run on the Qt main thread (caller is responsible for marshalling).
Uses direct QMouseEvent/QKeyEvent + sendEvent instead of QtTest helpers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QCoreApplication,
    QEvent,
    QPointF,
    Qt,
)
from PySide6.QtGui import (
    QImage,
    QKeyEvent,
    QMouseEvent,
    QWheelEvent,
)
from PySide6.QtQuick import QQuickItem, QQuickWindow


# --- Mouse Events ---

def _send_mouse_event(
    window: QQuickWindow,
    event_type: QEvent.Type,
    local_pos: QPointF,
    button: Qt.MouseButton = Qt.MouseButton.LeftButton,
    buttons: Qt.MouseButton | None = None,
) -> None:
    """Construct and dispatch a QMouseEvent via sendEvent."""
    if buttons is None:
        buttons = (
            Qt.MouseButton.NoButton
            if event_type == QEvent.Type.MouseButtonRelease
            else button
        )
    event = QMouseEvent(
        event_type,
        local_pos,
        window.mapToGlobal(local_pos.toPoint()),
        button,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )
    QCoreApplication.sendEvent(window, event)


def click_item(item: QQuickItem, window: QQuickWindow) -> None:
    """Click the center of a QQuickItem.

    Computes center via mapToScene(), sends move + press + release.
    The move event ensures Qt's hover/containsMouse state is correct
    before the press arrives - without it, MouseArea items that check
    containsMouse or hoverEnabled may not register the click.
    """
    center = item.mapToScene(
        QPointF(item.width() / 2, item.height() / 2)
    )
    _send_mouse_event(window, QEvent.Type.MouseMove, center, Qt.MouseButton.NoButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonPress, center)
    _send_mouse_event(window, QEvent.Type.MouseButtonRelease, center)


def right_click_item(item: QQuickItem, window: QQuickWindow) -> None:
    """Right-click the center of a QQuickItem."""
    center = item.mapToScene(
        QPointF(item.width() / 2, item.height() / 2)
    )
    _send_mouse_event(window, QEvent.Type.MouseMove, center, Qt.MouseButton.NoButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonPress, center, Qt.MouseButton.RightButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonRelease, center, Qt.MouseButton.RightButton)


def click_item_at(
    item: QQuickItem,
    window: QQuickWindow,
    x_frac: float = 0.5,
    y_frac: float = 0.5,
) -> None:
    """Click at a fractional position within a QQuickItem.

    Args:
        x_frac: Horizontal position as fraction of width (0.0=left, 1.0=right).
        y_frac: Vertical position as fraction of height (0.0=top, 1.0=bottom).
    """
    pos = QPointF(item.width() * x_frac, item.height() * y_frac)
    scene_pos = item.mapToScene(pos)
    _send_mouse_event(window, QEvent.Type.MouseMove, scene_pos, Qt.MouseButton.NoButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonPress, scene_pos)
    _send_mouse_event(window, QEvent.Type.MouseButtonRelease, scene_pos)


def scroll_item(
    item: QQuickItem,
    window: QQuickWindow,
    dx: int,
    dy: int,
) -> None:
    """Send a QWheelEvent to window at the center of item.

    Args:
        dx: Horizontal scroll delta in pixels (positive = right).
        dy: Vertical scroll delta in pixels (positive = up, negative = down).
    """
    from PySide6.QtCore import QPoint

    center = item.mapToScene(
        QPointF(item.width() / 2, item.height() / 2)
    )
    global_pos = window.mapToGlobal(center.toPoint())
    pixel_delta = QPoint(dx, dy)
    angle_delta = QPoint(dx, dy)  # 1:1 pixel-to-angle for simplicity

    event = QWheelEvent(
        center,
        QPointF(global_pos),
        pixel_delta,
        angle_delta,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,  # not inverted
    )
    QCoreApplication.sendEvent(window, event)


# --- Key Events ---

# Common key name → Qt.Key mapping
_KEY_MAP: dict[str, Qt.Key] = {
    "enter": Qt.Key.Key_Return,
    "return": Qt.Key.Key_Return,
    "escape": Qt.Key.Key_Escape,
    "esc": Qt.Key.Key_Escape,
    "tab": Qt.Key.Key_Tab,
    "backspace": Qt.Key.Key_Backspace,
    "delete": Qt.Key.Key_Delete,
    "space": Qt.Key.Key_Space,
    "up": Qt.Key.Key_Up,
    "down": Qt.Key.Key_Down,
    "left": Qt.Key.Key_Left,
    "right": Qt.Key.Key_Right,
    "home": Qt.Key.Key_Home,
    "end": Qt.Key.Key_End,
    "pageup": Qt.Key.Key_PageUp,
    "pagedown": Qt.Key.Key_PageDown,
}


def _resolve_key(key_name: str | int) -> tuple[Qt.Key, str]:
    """Convert a key name/code to a Qt key plus event text."""
    if isinstance(key_name, int):
        return Qt.Key(key_name), ""

    qt_key = _KEY_MAP.get(key_name.lower())
    if qt_key is not None:
        text = " " if qt_key == Qt.Key.Key_Space else ""
        return qt_key, text

    if len(key_name) == 1:
        return Qt.Key(ord(key_name.upper())), key_name

    raise ValueError(
        f"Unknown key: '{key_name}'. "
        f"Known keys: {sorted(_KEY_MAP.keys())}"
    )


def _send_key_event(
    window: QQuickWindow,
    event_type: QEvent.Type,
    key: Qt.Key,
    text: str = "",
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    """Construct and dispatch a QKeyEvent via sendEvent."""
    event = QKeyEvent(event_type, key, modifiers, text)
    QCoreApplication.sendEvent(window, event)


def input_text(item: QQuickItem, window: QQuickWindow, text: str) -> None:
    """Type text into a QML item by sending key events per character.

    Calls forceActiveFocus() first to ensure the item receives input.
    """
    item.forceActiveFocus()
    QCoreApplication.processEvents()

    for char in text:
        _send_key_event(
            window, QEvent.Type.KeyPress,
            Qt.Key.Key_unknown, text=char,
        )
        _send_key_event(
            window, QEvent.Type.KeyRelease,
            Qt.Key.Key_unknown, text=char,
        )


def enter_key(
    item: QQuickItem,
    window: QQuickWindow,
    key_name: str | int,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    """Send a named key press to a QML item.

    Args:
        key_name: Key name string (e.g. "enter", "escape", "tab") or
                  Qt key code as int.
    """
    item.forceActiveFocus()
    QCoreApplication.processEvents()

    qt_key, text = _resolve_key(key_name)
    _send_key_event(window, QEvent.Type.KeyPress, qt_key, text=text, modifiers=modifiers)
    _send_key_event(window, QEvent.Type.KeyRelease, qt_key, text=text, modifiers=modifiers)


# --- Properties ---

def get_property(item: QQuickItem, name: str) -> Any:
    """Read a property from a QQuickItem via the QObject property system."""
    return item.property(name)


def set_property(item: QQuickItem, name: str, value: Any) -> bool:
    """Write a property on a QQuickItem. Returns True if successful."""
    return item.setProperty(name, value)


# --- Bounding Box ---

def get_bounding_box(item: QQuickItem, window: QQuickWindow) -> list[int]:
    """Get bounding box in screen coordinates: [x, y, w, h].

    Uses mapToScene() + window.mapToGlobal() for origin.
    """
    scene_pos = item.mapToScene(QPointF(0, 0))
    global_pos = window.mapToGlobal(scene_pos.toPoint())
    return [
        int(global_pos.x()),
        int(global_pos.y()),
        int(item.width()),
        int(item.height()),
    ]


# --- Visibility ---

def exists_and_visible(item: QQuickItem | None) -> bool:
    """Check if an item exists, is visible, and has non-zero opacity."""
    if item is None:
        return False
    return item.isVisible() and item.opacity() > 0


# --- Method Invocation ---

def invoke_method(item: QQuickItem, method_name: str, args: list | None = None) -> Any:
    """Call a method on a QQuickItem via getattr.

    Uses the dispatch callable pattern instead of QMetaObject.invokeMethod
    because the latter is fire-and-forget with QueuedConnection (no return).
    """
    method = getattr(item, method_name, None)
    if method is None:
        raise AttributeError(
            f"Item '{item.objectName()}' has no method '{method_name}'"
        )
    return method(*(args or []))


# --- Screenshots ---

# --- Tree Inspection ---

def list_visual_items(item: QQuickItem) -> list[str]:
    """List objectNames of all visual children (recursive via childItems())."""
    names: list[str] = []
    for child in item.childItems():
        name = child.objectName()
        if name:
            names.append(name)
        names.extend(list_visual_items(child))
    return names


def dump_visual_tree(item: QQuickItem, max_depth: int = 5, _depth: int = 0) -> dict:
    """Dump the visual tree as a nested dict for diagnostics."""
    node = {
        "objectName": item.objectName() or "",
        "type": type(item).__name__,
        "visible": item.isVisible(),
    }
    if _depth < max_depth:
        children = []
        for child in item.childItems():
            children.append(dump_visual_tree(child, max_depth, _depth + 1))
        if children:
            node["children"] = children
    return node


# --- Focus Queries ---

def get_active_focus(item: QQuickItem) -> bool:
    """Return whether the item has active focus."""
    return item.hasActiveFocus()


def find_focus_owner(root: QQuickItem) -> str:
    """Walk visual tree to find the item with activeFocus, return its objectName."""
    if root.hasActiveFocus() and root.objectName():
        return root.objectName()
    for child in root.childItems():
        if isinstance(child, QQuickItem):
            result = find_focus_owner(child)
            if result:
                return result
    return ""


# --- Mouse Drag Events ---

def mouse_press(
    item: QQuickItem,
    window: QQuickWindow,
    pos: QPointF | None = None,
    button: Qt.MouseButton = Qt.MouseButton.LeftButton,
) -> None:
    """Press mouse at position within item (default: center)."""
    if pos is None:
        pos = QPointF(item.width() / 2, item.height() / 2)
    scene_pos = item.mapToScene(pos)
    _send_mouse_event(window, QEvent.Type.MouseMove, scene_pos, Qt.MouseButton.NoButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonPress, scene_pos, button)


def mouse_move(window: QQuickWindow, scene_pos: QPointF) -> None:
    """Move mouse to scene position (with button held)."""
    _send_mouse_event(
        window,
        QEvent.Type.MouseMove,
        scene_pos,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )


def mouse_release(window: QQuickWindow, scene_pos: QPointF) -> None:
    """Release mouse at scene position."""
    _send_mouse_event(window, QEvent.Type.MouseButtonRelease, scene_pos)


def double_click_item(item: QQuickItem, window: QQuickWindow) -> None:
    """Double-click the center of a QQuickItem."""
    center = item.mapToScene(
        QPointF(item.width() / 2, item.height() / 2)
    )
    _send_mouse_event(window, QEvent.Type.MouseMove, center, Qt.MouseButton.NoButton)
    _send_mouse_event(window, QEvent.Type.MouseButtonDblClick, center)
    _send_mouse_event(window, QEvent.Type.MouseButtonRelease, center)


# --- Key Events (window-level, no focus change) ---

def send_key_to_window(
    window: QQuickWindow,
    key_name: str | int,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
) -> None:
    """Send a key event to the window WITHOUT changing focus.

    Unlike enter_key(), this does NOT call forceActiveFocus() on any item.
    The key goes to whatever currently has focus - critical for focus-guard tests.
    """
    qt_key, text = _resolve_key(key_name)
    _send_key_event(window, QEvent.Type.KeyPress, qt_key, text=text, modifiers=modifiers)
    _send_key_event(window, QEvent.Type.KeyRelease, qt_key, text=text, modifiers=modifiers)


def screenshot_window(window: QQuickWindow, file_path: str) -> str:
    """Take a screenshot of the entire window.

    grabWindow() is synchronous - returns QImage immediately.
    """
    image: QImage = window.grabWindow()
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(str(path))
    return str(path)


def _image_to_base64(image: QImage) -> str:
    """Encode a QImage as a base64 PNG string."""
    import base64
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    buf.close()
    return base64.b64encode(ba.data()).decode("ascii")


def screenshot_window_as_base64(window: QQuickWindow) -> str:
    """Take a screenshot of the entire window and return as base64 PNG."""
    return _image_to_base64(window.grabWindow())


def screenshot_item(
    item: QQuickItem,
    window: QQuickWindow,
    file_path: str,
) -> str:
    """Take a screenshot of a specific item by cropping from window grab.

    Uses grabWindow() + crop instead of grabToImage() to avoid async deadlock.
    Accounts for HiDPI/Retina by scaling crop coords with devicePixelRatio.
    """
    image: QImage = window.grabWindow()
    dpr = window.effectiveDevicePixelRatio()

    scene_pos = item.mapToScene(QPointF(0, 0))
    x = int(scene_pos.x() * dpr)
    y = int(scene_pos.y() * dpr)
    w = int(item.width() * dpr)
    h = int(item.height() * dpr)

    cropped = image.copy(x, y, w, h)
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(str(path))
    return str(path)


def screenshot_item_as_base64(item: QQuickItem, window: QQuickWindow) -> str:
    """Take a screenshot of a specific item and return as base64 PNG."""
    image: QImage = window.grabWindow()
    dpr = window.effectiveDevicePixelRatio()

    scene_pos = item.mapToScene(QPointF(0, 0))
    x = int(scene_pos.x() * dpr)
    y = int(scene_pos.y() * dpr)
    w = int(item.width() * dpr)
    h = int(item.height() * dpr)

    cropped = image.copy(x, y, w, h)

    return _image_to_base64(cropped)
