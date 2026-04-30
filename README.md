# qml-spix

Pure-Python GUI automation for PySide6/QML applications. A Spix-compatible XML-RPC server with zero C++ dependencies. Synthesises real `QMouseEvent`/`QKeyEvent` via PySide6's `sendEvent` to click elements, read properties, take screenshots, and verify UI state entirely headless.

Built for testing desktop Qt/QML apps from Python without needing a display, a C++ toolchain, or Spix's native binaries.

For fixture setup, app integration patterns, and common Qt/QML gotchas, see
[QML_SPIX_TESTING.md](QML_SPIX_TESTING.md).

### Extra Python APIs

Implements the core Spix-style automation flow, plus Python-first helpers for common QML test cases:

- **Scroll/wheel events** — native `QWheelEvent` dispatch
- **Popup & overlay handling** — `dismiss_popup()`, `select_combo_item()`, overlay layer auto-search
- **Focus inspection** — `has_active_focus()`, `focus_owner()`, `send_key()` to current focus owner without stealing focus
- **Visual tree inspection** — `list_items()`, `dump_tree()` for debugging element hierarchies
- **QQmlApplicationEngine support** — auto-resolves the window from `rootObjects()`, not just `QQuickView`
- **Property polling** — `wait_for_property()` blocks until a value matches, no manual sleep loops
- **Base64 screenshots** — return screenshots as base64 strings without file I/O
- **In-process pytest fixtures** — run tests in the same process as the app, no subprocess overhead
- **Vision-model friendly** — `verify_visual()` saves screenshots for external visual review

### TODO

- Touch events (multi-touch sequences)
- Drag-and-drop with MIME data (`mouseBeginDrag` / `mouseEndDrag` / `mouseDropUrls`)

## Install

```bash
python -m pip install "qml-spix @ git+https://github.com/AnalogTransformer/qml-spix.git"

# With visual regression support:
python -m pip install "qml-spix[visual] @ git+https://github.com/AnalogTransformer/qml-spix.git"

# With dev/test dependencies:
python -m pip install "qml-spix[dev] @ git+https://github.com/AnalogTransformer/qml-spix.git"
```

The package is not on PyPI yet, so install from GitHub for now.

Install extras:

- No extra: core `SpixServer`/`SpixClient` automation.
- `[visual]`: adds Pillow and numpy for screenshot comparison helpers.
- `[dev]`: adds pytest/pytest-qt plus visual dependencies for running this repo's tests.

Requires Python 3.9+ and PySide6.

## Quick Start

### 1. Add objectNames to your QML

```qml
Button {
    objectName: "startBtn"
    text: "Start"
    onClicked: controller.start()
}
```

### 2. Embed the server (3 lines)

```python
# In main.py, after QML is loaded:
from qml_spix.server import SpixServer, is_spix_enabled
if is_spix_enabled():  # --spix flag or QML_SPIX=1
    SpixServer(view).start()  # accepts QQuickView, QQuickWindow, or QQmlApplicationEngine
```

### 3. Write tests

```python
from qml_spix.client import SpixClient

client = SpixClient(port=9000)
client.connect()

client.click("startBtn")
client.assert_property("statusLabel", "text", "Running")
client.screenshot("", "/tmp/screenshot.png")
```

## Architecture

```
SpixClient (test process)
    | XML-RPC over localhost
SpixServer._dispatch_to_main()
    | QueuedConnection signal
bridge.* functions (Qt main thread)
    | sendEvent / property access
QQuickItem tree (resolved by PathResolver)
```

All Qt operations run on the main thread via signal dispatch. The server handles thread marshalling automatically.

## API

### Client Methods

| Method | Description |
|--------|-------------|
| `click(path)` | Click center of element |
| `click(path, x_frac, y_frac)` | Click at fractional position |
| `right_click(path)` | Right-click element |
| `fill(path, text)` | Type text into input |
| `press_key(path, key)` | Press a key on element |
| `scroll(path, dx, dy)` | Scroll element by pixel delta |
| `get_property(path, prop)` | Read a QML property |
| `set_property(path, prop, val)` | Set a QML property |
| `assert_property(path, prop, val)` | Assert property value |
| `exists(path)` | Check visibility |
| `wait_for(path, timeout)` | Wait until visible |
| `select_combo_item(path, val)` | Select ComboBox item by text or index |
| `dismiss_popup(path)` | Close a popup/dialog |
| `screenshot(path, file)` | Save screenshot to file |
| `screenshot_base64()` | Full window as base64 PNG |
| `verify_visual(name)` | Screenshot for visual verification |
| `bounding_box(path)` | Get element bounds |
| `invoke(path, method, args)` | Call a QML method |
| `quit()` | Quit the application |

### Element Paths

- Single: `"buttonName"`
- Nested: `"panel/button"` (recursive within scope)
- By text: `'"Click Me"'` (matches `text` property)
- Popup/overlay: `"popupName"` (single-segment, searched in overlay layer)

## Supported App Types

| Type | Support | Tested |
|------|---------|--------|
| QQuickView | Full | Covered by test suite |
| QQuickWindow | Full | Covered by resolver tests |
| QQmlApplicationEngine | Implemented (auto-resolves window from rootObjects) | Covered by engine tests |

## In-Process Testing

For fast integration tests without subprocess overhead:

```python
import pytest

@pytest.mark.spix_inprocess(create_app=my_create_func)
def test_button(spix_inprocess):
    proxy, view, bg = spix_inprocess
    bg(lambda: proxy.mouseClick("myButton"))
    val = bg(lambda: proxy.getStringProperty("label", "text"))
    assert val == "clicked"
```

Use `run_on_bg_thread` for RPC calls in in-process tests to avoid Qt event loop deadlock.

## Running Tests

```bash
# All library tests (headless):
QT_QPA_PLATFORM=offscreen python -m pytest tests/ -v

# Against a running app:
python app.py --spix    # terminal 1
pytest tests/smoke.py   # terminal 2
```

## License

MIT
