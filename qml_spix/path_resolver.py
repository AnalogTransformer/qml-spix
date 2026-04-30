"""Path resolution for QML object trees using objectName properties.

Given a slash-separated path like "titleBar/settingsButton", walks the QML
object tree from the root using recursive findChild() lookups.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt
from PySide6.QtQuick import QQuickItem, QQuickView, QQuickWindow


class ItemNotFoundError(Exception):
    """Raised when a QML item cannot be found at the given path."""

    def __init__(self, path: str, resolved: list[str], failed_segment: str,
                 available: list[str], scope_name: str = ""):
        self.path = path
        self.resolved = resolved
        self.failed_segment = failed_segment
        self.available = available
        parts = [f"Item not found: '{path}'"]
        if resolved:
            parts.append(f"  Resolved: {'/'.join(resolved)}")
        parts.append(f"  Failed at segment: '{failed_segment}'")
        scope_label = f" (under '{scope_name}')" if scope_name else " (at root)"
        parts.append(f"  Available children{scope_label}: {available}")
        super().__init__("\n".join(parts))


class PathResolver:
    """Resolves slash-separated objectName paths to QQuickItems.

    Resolution steps:
    1. Root discovery - get root QQuickItem from QQuickView or QQuickWindow.
    2. Segment parsing - split path on '/'.
    3. Match - for each segment, findChild() with FindChildrenRecursively
       on the current scope. Lenient: segments don't need to be direct
       parent-child.

    The root is implicit - paths do NOT name the root item.
    """

    def __init__(self, view_or_window: QQuickView | QQuickWindow):
        self._window = self._get_window(view_or_window)
        self._root = self._discover_root(view_or_window)
        if self._root is None:
            raise RuntimeError(
                "Cannot discover root item. Ensure QML is loaded before "
                "creating PathResolver."
            )

    @staticmethod
    def _get_window(view_or_window: QQuickView | QQuickWindow) -> QQuickWindow:
        """Get the QQuickWindow from a view or window."""
        if isinstance(view_or_window, QQuickView):
            return view_or_window
        if isinstance(view_or_window, QQuickWindow):
            return view_or_window
        raise TypeError(
            f"Expected QQuickView or QQuickWindow, got {type(view_or_window).__name__}"
        )

    @staticmethod
    def _discover_root(view_or_window: QQuickView | QQuickWindow) -> QQuickItem | None:
        """Get the root QQuickItem from a view or window.

        For QQuickView: tries rootObject() first, falls back to contentItem().
        TableView delegates may live under contentItem rather than rootObject.
        """
        if isinstance(view_or_window, QQuickView):
            root = view_or_window.rootObject()
            if root is None:
                root = view_or_window.contentItem()
            return root
        if isinstance(view_or_window, QQuickWindow):
            return view_or_window.contentItem()
        raise TypeError(
            f"Expected QQuickView or QQuickWindow, got {type(view_or_window).__name__}"
        )

    @property
    def root(self) -> QQuickItem:
        return self._root

    @property
    def window(self) -> QQuickWindow:
        return self._window

    def resolve(self, path: str) -> QQuickItem:
        """Resolve a slash-separated path to a QQuickItem.

        Args:
            path: Slash-separated objectName path, e.g. "titleBar/settingsButton".
                  The root item is implicit and should not be included.

        Resolution strategy per segment:
        1. QObject.findChild() with FindChildrenRecursively (fast, covers most cases)
        2. Visual-tree walk via QQuickItem.childItems() (for TableView/Repeater delegates
           which are visual children but not QObject children)

        Returns:
            The resolved QQuickItem.

        Raises:
            ItemNotFoundError: If any segment cannot be found.
            ValueError: If path is empty.
        """
        if not path or not path.strip():
            raise ValueError("Path cannot be empty")

        segments = self._parse_segments(path)
        scope: QObject = self._root
        resolved: list[str] = []

        for segment in segments:
            is_text_match = segment.startswith('"') and segment.endswith('"')
            if is_text_match:
                text_value = segment[1:-1]
                child = self._find_by_text_property(scope, text_value)
            else:
                # Strategy 1: QObject tree
                child = scope.findChild(QObject, segment, Qt.FindChildOption.FindChildrenRecursively)
                # Strategy 2: visual-tree fallback for delegates
                if child is None and isinstance(scope, QQuickItem):
                    child = self._find_in_visual_tree(scope, segment)

            # Strategy 3: Overlay fallback - only for root-level segments
            if child is None and scope == self._root:
                content_item = self._window.contentItem()
                if content_item is not None:
                    child = content_item.findChild(
                        QObject, segment,
                        Qt.FindChildOption.FindChildrenRecursively,
                    )
                    if child is None:
                        child = self._find_in_visual_tree(content_item, segment)

            if child is None:
                available = self._list_children_names(scope)
                scope_name = scope.objectName() if scope != self._root else ""
                raise ItemNotFoundError(
                    path=path,
                    resolved=resolved,
                    failed_segment=segment,
                    available=available,
                    scope_name=scope_name,
                )
            resolved.append(segment)
            scope = child

        if not isinstance(scope, QQuickItem):
            # Handle QQuickPopup/Dialog - QObject, not QQuickItem.
            # PySide6 doesn't expose popupItem, but contentItem works.
            content = scope.property("contentItem")
            if content is not None and isinstance(content, QQuickItem):
                return content
            raise ItemNotFoundError(
                path=path,
                resolved=resolved[:-1],
                failed_segment=segments[-1],
                available=self._list_children_names(scope.parent() or self._root),
                scope_name=segments[-1],
            )

        return scope

    @staticmethod
    def _parse_segments(path: str) -> list[str]:
        """Split path on '/' and strip whitespace from segments."""
        segments = [s.strip() for s in path.split("/") if s.strip()]
        if not segments:
            raise ValueError(f"Path has no valid segments: '{path}'")
        return segments

    @staticmethod
    def _find_by_text_property(scope: QObject, text_value: str) -> QObject | None:
        """Find a child whose 'text' property matches text_value."""
        for child in scope.findChildren(QObject):
            if hasattr(child, 'property'):
                val = child.property("text")
                if val is not None and str(val) == text_value:
                    return child
        return None

    @staticmethod
    def _find_in_visual_tree(scope: QQuickItem, name: str) -> QQuickItem | None:
        """Walk visual-tree via childItems() looking for matching objectName.

        TableView/Repeater delegates are visual children but NOT QObject
        children, so findChild() misses them. This recursive walk covers that.
        """
        for child in scope.childItems():
            if child.objectName() == name:
                return child
            # Recurse into visual subtree
            found = PathResolver._find_in_visual_tree(child, name)
            if found is not None:
                return found
        return None

    @staticmethod
    def _list_children_names(obj: QObject, max_depth: int = 2) -> list[str]:
        """List objectNames of direct and near children for diagnostics."""
        names: list[str] = []
        for child in obj.children():
            name = child.objectName()
            if name:
                names.append(name)
            if max_depth > 1:
                for grandchild in child.children():
                    gname = grandchild.objectName()
                    if gname:
                        names.append(f"  {gname}")
        return names
