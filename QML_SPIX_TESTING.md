# qml_spix GUI Testing Guide

qml_spix is a pure-Python XML-RPC automation server for PySide6/QML apps. You
embed `SpixServer` in the app under test, then drive the UI from Python with
`SpixClient` or the raw XML-RPC methods.

It is useful for GUI behavior tests, focus tests, smoke tests against a real
process, and screenshot-based checks. It is not a replacement for normal unit
tests of backend logic.

## Supported Scope

- Python 3.9+.
- PySide6/QML apps using `QQuickView`, `QQuickWindow`, or
  `QQmlApplicationEngine` with a `Window`/`ApplicationWindow` root.
- Localhost XML-RPC automation.
- `objectName`-based element paths, plus quoted-text matching for `text`.
- Visual-tree traversal for delegates created by `Repeater`, `TableView`, and
  similar QML components.
- Popup/overlay lookup for `Popup`, `Dialog`, and `ComboBox` content.
- Click, positional click, right-click, double-click, drag, scroll, keyboard
  input, focus inspection, property access, tree inspection, screenshots, and
  basic visual regression helpers.
- Headless execution with `QT_QPA_PLATFORM=offscreen`, subject to normal Qt
  platform/plugin behavior on the host system.

## Installation

For local development from this checkout:

```bash
pip install -e /path/to/qml_spix

# Pytest fixtures and test dependencies:
pip install -e "/path/to/qml_spix[dev]"

# Screenshot comparison helpers:
pip install -e "/path/to/qml_spix[visual]"

# Everything:
pip install -e "/path/to/qml_spix[dev,visual]"
```

For a consumer project, add `qml-spix` to the project's development
dependencies or install it editable while developing the tests.

## App Integration

Start the server only in test mode. `is_spix_enabled()` returns true when
`--spix` is present in `sys.argv` or `QML_SPIX` is set to a non-empty,
non-zero value.

### QQuickView

```python
from qml_spix.server import SpixServer, is_spix_enabled

# After view.setSource(...) has loaded successfully:
spix_server = None
if is_spix_enabled():
    spix_server = SpixServer(view)
    spix_server.start()

# On shutdown, if you manage lifecycle manually:
if spix_server is not None:
    spix_server.stop()
```

### QQmlApplicationEngine

```python
from qml_spix.server import SpixServer, is_spix_enabled

# After engine.load(...) has loaded successfully:
spix_server = None
if is_spix_enabled():
    spix_server = SpixServer(engine)
    spix_server.start()
```

`SpixServer` accepts a `QQuickView`, `QQuickWindow`, or
`QQmlApplicationEngine`. Engine support resolves the first `QQuickWindow` in
`engine.rootObjects()`.

## Element Targeting

qml_spix targets QML objects by `objectName`. Add stable names to every element
that tests need to click, read, or assert.

```qml
Button {
    objectName: "startBtn"
    text: "Start"
    onClicked: controller.start()
}
```

For dynamic delegates, generate names from model data or indexes:

```qml
Repeater {
    model: ["alpha", "beta"]
    delegate: Rectangle {
        objectName: "item_" + modelData
    }
}

TableView {
    delegate: Rectangle {
        objectName: "cell_" + row + "_" + column
    }
}
```

### Path Syntax

| Pattern | Example | Meaning |
|---|---|---|
| Single element | `"startBtn"` | Recursive `objectName` lookup |
| Scoped path | `"settingsPanel/saveBtn"` | Resolve each segment inside the previous scope |
| Text match | `'"Save"'` | Match a child whose `text` property equals `Save` |
| Popup/overlay | `"confirmDialog"` | Search root and QML overlay layer |

The root item is implicit. Do not include the root object's `objectName` as the
first path segment unless it is actually a child of the root scope.

### Resolution Strategy

`PathResolver` tries these strategies for each path segment:

1. `QObject.findChild(QObject, name, Qt.FindChildrenRecursively)`.
2. Recursive `QQuickItem.childItems()` visual-tree walk.
3. `window.contentItem()` fallback for root-level overlay/popup content.
4. If the resolved object is a popup-like `QObject`, return its `contentItem`
   when that content item is a `QQuickItem`.

Popup and overlay paths should generally be single-segment selectors such as
`"confirmDialog"`. Mixed root-to-overlay paths are intentionally not a primary
contract because Qt Quick overlays are separate visual subtrees.

## Client API

```python
from qml_spix.client import SpixClient

client = SpixClient(port=9000)
client.connect()

# Interaction
client.click("startBtn")
client.click("slider", x_frac=0.25, y_frac=0.5)
client.right_click("menuTarget")
client.double_click("editableLabel")
client.fill("nameField", "Jane")
client.press_key("nameField", "enter")
client.send_key("escape")
client.scroll("flickable", dx=0, dy=-120)
client.drag("slider", start_fraction=0.0, end_fraction=0.5)

# Properties and assertions
text = client.get_property("statusLabel", "text")
client.set_property("statusLabel", "text", "Ready")
client.assert_property("statusLabel", "text", "Ready")

# Focus
client.has_active_focus("nameField")
client.focus_owner()

# Visibility and waiting
client.exists("settingsPanel")
client.wait_for("settingsPanel", timeout=5.0)
client.wait_for("spinner", visible=False, timeout=5.0)
client.wait_for_property("statusLabel", "text", "Done", timeout=5.0)

# Tree inspection
client.list_items("settingsPanel")
client.dump_tree("", max_depth=4)

# Popups and overlays
client.select_combo_item("modeCombo", "Advanced")
client.dismiss_popup("confirmDialog")

# Screenshots
client.screenshot("", "/tmp/full.png")
client.screenshot("settingsPanel", "/tmp/settings.png")
client.screenshot_base64("")
client.verify_visual(name="settings_open")

# Other
client.bounding_box("startBtn")
client.invoke("controllerItem", "reset", [])
client.get_errors()
client.quit()
```

### Key Input Choice

| Method | Focus behavior | Use when |
|---|---|---|
| `press_key(path, key)` | Calls `forceActiveFocus()` on `path` first | The test should target a specific item |
| `send_key(key)` | Sends to the current focus owner | The test is checking existing focus behavior |

Single-character keys set `event.text` to that character. `"space"` sends a
space character. Named control keys such as `"escape"`, `"enter"`, and `"tab"`
send empty text, matching normal Qt key-event behavior.

## RPC Methods

The XML-RPC method names are available directly through
`client.proxy.<method>()` or any `xmlrpc.client.ServerProxy`.

| RPC method | Client alias | Notes |
|---|---|---|
| `mouseClick(path, x_frac, y_frac)` | `click()` | Fractions default to center |
| `rightClick(path)` | `right_click()` | Right-click center |
| `mouseDoubleClick(path)` | `double_click()` | Double-click center |
| `mousePress(path, x_frac, y_frac)` | used by `drag()` | Raw press |
| `mouseMove(path, x_frac, y_frac)` | used by `drag()` | Raw move |
| `mouseRelease(path, x_frac, y_frac)` | used by `drag()` | Raw release |
| `scroll(path, dx, dy)` | `scroll()` | Wheel event |
| `inputText(path, text)` | `fill()` | Text input |
| `enterKey(path, key, modifier)` | `press_key()` | Forces focus |
| `sendKeyToWindow(key, modifier)` | `send_key()` | Keeps current focus |
| `getStringProperty(path, prop)` | `get_property()` | Returns `str(value)` or `""` |
| `setStringProperty(path, prop, value)` | `set_property()` | Sends value through XML-RPC |
| `existsAndVisible(path)` | `exists()` | False when missing, invisible, or opacity 0 |
| `hasActiveFocus(path)` | `has_active_focus()` | Focus check |
| `focusOwner()` | `focus_owner()` | Current focus owner's `objectName` |
| `getBoundingBox(path)` | `bounding_box()` | Screen coordinates `[x, y, w, h]` |
| `takeScreenshot(path, file)` | `screenshot()` | Empty path means full window |
| `takeScreenshotAsBase64(path)` | `screenshot_base64()` | PNG base64 |
| `invokeMethod(path, method, args)` | `invoke()` | Calls a Python-exposed Qt method |
| `listItems(path)` | `list_items()` | Recursive visual child names |
| `dumpTree(path, max_depth)` | `dump_tree()` | Nested diagnostic dict |
| `selectComboBoxItem(path, value)` | `select_combo_item()` | Text or index |
| `dismissPopup(path)` | `dismiss_popup()` | Direct close by path, or Escape fallback |
| `wait(ms)` | `wait()` | Sleeps on the server thread |
| `waitForItem(path, timeout_ms)` | none | Polls in milliseconds, returns bool |
| `getErrors()` | `get_errors()` | Returns and clears server errors |
| `quit()` | `quit()` | Calls `QCoreApplication.quit()` |

Client-only helpers include `wait_for()`, `wait_for_property()`,
`assert_property()`, `verify_visual()`, and `drag()`.

## Pytest Fixtures

The fixtures are not auto-registered as a pytest plugin. Consumer repositories
must re-export them in their own `tests/conftest.py`:

```python
from qml_spix.fixtures import spix_app, spix_client, spix_inprocess  # noqa: F401
```

Without that import, pytest will report that the fixture is missing.

### In-Process Fixture

Use `spix_inprocess` for fast integration tests where the test creates the Qt
view/window/engine itself.

```python
import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQuick import QQuickView


def create_view(qapp):
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile("/path/to/app.qml"))
    return view


@pytest.mark.spix_inprocess(create_app=create_view)
def test_button_click(spix_inprocess):
    proxy, view, bg = spix_inprocess

    bg(lambda: proxy.mouseClick("startBtn"))
    value = bg(lambda: proxy.getStringProperty("statusLabel", "text"))

    assert value == "Started"
```

Always run in-process XML-RPC calls through `bg(...)` or
`run_on_bg_thread(...)`. The XML-RPC server dispatches Qt work to the main
thread; calling the proxy directly from that same thread can deadlock.

### Manual In-Process Setup

```python
import xmlrpc.client
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQuick import QQuickView

from qml_spix import allocate_port, run_on_bg_thread
from qml_spix.server import SpixServer


def test_button_click(qapp):
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile("/path/to/app.qml"))
    view.show()
    QCoreApplication.processEvents()

    port = allocate_port()
    server = SpixServer(view, port=port)
    server.start()
    proxy = xmlrpc.client.ServerProxy(f"http://127.0.0.1:{port}", allow_none=True)

    try:
        run_on_bg_thread(lambda: proxy.mouseClick("startBtn"))
        text = run_on_bg_thread(lambda: proxy.getStringProperty("statusLabel", "text"))
        assert text == "Started"
    finally:
        server.stop()
        view.close()
```

### Subprocess Fixture

Use `spix_app` for smoke or acceptance tests against a real app process.

```python
import pytest


@pytest.mark.spix(app="path/to/app.py", port=9000)
def test_settings_panel(spix_app):
    client = spix_app
    client.click("settingsBtn")
    client.wait_for("settingsPanel", timeout=3.0)
    client.assert_property("settingsPanel", "visible", "True")
```

Fixture options:

```python
@pytest.mark.spix(app="path/to/app.py")
@pytest.mark.spix(app="path/to/app.py", port=9010)
@pytest.mark.spix(app="path/to/app.py", mock=True)
@pytest.mark.spix(app="path/to/app.py", engine=True)
@pytest.mark.spix(app="path/to/app.py", args=["--profile", "test"])
@pytest.mark.spix(app="path/to/app.py", env={"APP_MODE": "test"})
```

`spix_app` launches:

```text
sys.executable app_path --spix [--engine] [extra args...]
```

It also sets `QML_SPIX=1`, `SPIX_PORT=<port>`, and optionally
`QML_SPIX_MOCK=1`. The target app must accept the CLI flags that the fixture
passes and must start `SpixServer` after QML has loaded.

## Visual Checks

For ad hoc visual inspection:

```python
path = client.verify_visual(name="settings_open")
print(path)
```

`verify_visual()` writes a PNG under `/tmp/qml_spix_screenshots` and returns
the file path.

For pixel comparison, install the `visual` extra:

```python
from qml_spix.visual import capture, compare, compare_images, diff_image

capture(client, "", "home_screen", baselines_dir="tests/baselines")
score = compare(client, "", "home_screen", baselines_dir="tests/baselines")
assert score >= 0.95
```

The visual comparison uses normalized mean squared error, not SSIM. It is a
lightweight helper for stable screenshots, not a full visual testing framework.

## Common Gotchas

### Properties Are Strings

`getStringProperty()` and `SpixClient.get_property()` return `str(value)` for
non-null values and `""` for `None`/`undefined`.

```python
client.assert_property("panel", "visible", "True")  # correct
client.assert_property("panel", "visible", "true")  # wrong
```

### Wait Units Differ

`SpixClient.wait_for()` and `wait_for_property()` use seconds and raise
`TimeoutError`. The raw `waitForItem()` RPC uses milliseconds and returns
`False` on timeout.

### Offscreen Focus Needs a Shown Window

In `QT_QPA_PLATFORM=offscreen`, `focus: true` does not always produce
`activeFocus` until the window is shown and events are processed. In tests,
call `view.show()` and `QCoreApplication.processEvents()` before focus
assertions, or use `press_key(path, key)` when forcing focus is intended.

### Delegates Must Exist Before Lookup

`Repeater`, `TableView`, and similar delegates may not exist until the view has
been shown and events have run. Use `view.show()`, process events, and inspect
`dump_tree()` when path lookup fails.

### Popups Live In The Overlay Layer

QML popups and dialogs are not ordinary children of your root item. Use stable
popup `objectName` values and target them by top-level names such as
`"confirmDialog"`.

### Ports Are Local Only By Default

`SpixServer` binds to `127.0.0.1` by default. Use explicit ports for manual
smoke tests or `allocate_port()` for test fixtures that create their own
server.

### Optional Visual Dependencies

`qml_spix.visual` imports without Pillow/numpy installed, but visual operations
raise an `ImportError` until the `visual` extra is installed.

## Running qml_spix's Own Tests

From the qml_spix checkout:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest tests -q
```

For a clean isolated run with `uv`:

```bash
QT_QPA_PLATFORM=offscreen uv run --isolated --python 3.12 \
  --with PySide6 --with pytest --with pytest-qt --with numpy --with Pillow \
  python -m pytest tests -q
```

## Useful Imports

| Import | Description |
|---|---|
| `from qml_spix import SpixServer` | Server to embed in an app |
| `from qml_spix import SpixClient` | Python client |
| `from qml_spix import resolve_window` | Normalize Qt view/engine objects |
| `from qml_spix import run_on_bg_thread` | In-process XML-RPC helper |
| `from qml_spix import allocate_port` | Allocate a localhost port |
| `from qml_spix import PathResolver` | Direct item resolution |
| `from qml_spix.fixtures import spix_app` | Subprocess pytest fixture |
| `from qml_spix.fixtures import spix_inprocess` | In-process pytest fixture |
| `from qml_spix.visual import compare_images` | Pixel similarity helper |
