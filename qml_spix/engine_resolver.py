"""Resolve any Qt view/window/engine object to a canonical QQuickWindow.

This is the single place where engine-to-window mapping lives.
All downstream code (SpixServer, PathResolver, bridge) receives
a resolved QQuickWindow and never sees the engine directly.
"""

from __future__ import annotations

from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickView, QQuickWindow


def resolve_window(obj: QQuickWindow | QQuickView | QQmlApplicationEngine) -> QQuickWindow:
    """Accept any of QQuickWindow, QQuickView, or QQmlApplicationEngine
    and return a real QQuickWindow.

    For QQmlApplicationEngine: iterates rootObjects() to find the
    QQuickWindow instance (typically an ApplicationWindow).

    Args:
        obj: The Qt object to resolve.

    Returns:
        A QQuickWindow instance.

    Raises:
        RuntimeError: If no QQuickWindow can be found.
        TypeError: If obj is not a supported type.
    """
    if isinstance(obj, QQuickView):
        return obj

    if isinstance(obj, QQuickWindow):
        return obj

    if isinstance(obj, QQmlApplicationEngine):
        for root in obj.rootObjects():
            if isinstance(root, QQuickWindow):
                return root
        raise RuntimeError(
            "QQmlApplicationEngine has no QQuickWindow in rootObjects(). "
            "Ensure your QML root is an ApplicationWindow or Window."
        )

    raise TypeError(
        f"Expected QQuickWindow, QQuickView, or QQmlApplicationEngine, "
        f"got {type(obj).__name__}"
    )
