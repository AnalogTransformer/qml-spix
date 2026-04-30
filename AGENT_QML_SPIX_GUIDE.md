# qml_spix Agent Guide

Shared quick reference for coding assistants and contributors when using or
reviewing qml_spix in PySide6/QML repos. Treat `README.md` as the package
overview and `QML_SPIX_TESTING.md` as the full testing manual; this file is
the short operational checklist.

## What qml_spix Is

qml_spix embeds a local XML-RPC automation server into a running PySide6/QML app. Tests or agents connect with `SpixClient` or a raw XML-RPC proxy to click QML items, read stringified properties, set properties, send keys, inspect the visual tree, and capture screenshots. All Qt operations are dispatched back onto the Qt main thread by the server.

Use it for GUI behavior, render, focus, objectName, and workflow verification. Do not use it as a substitute for pure backend/unit tests.

## Source Docs

- `README.md`: install, minimal server embed, high-level API, supported app types.
- `QML_SPIX_TESTING.md`: public testing guide, fixture setup, RPC/client method differences, objectName conventions, screenshots, focus/key handling, and consumer-repo gotchas.
- Live code is authoritative if docs drift: check `qml_spix/client.py`, `qml_spix/server.py`, `qml_spix/fixtures.py`, and `qml_spix/path_resolver.py`.

## Consumer Repo Integration Checklist

1. Install qml_spix into the target repo environment, usually editable:

```bash
pip install -e /path/to/qml_spix
pip install -e "/path/to/qml_spix[dev,visual]"
```

2. Add stable `objectName` values to every QML element a test or agent must reach.

3. Embed the server after QML is loaded:

```python
from qml_spix.server import SpixServer, is_spix_enabled

if is_spix_enabled():
    SpixServer(view_or_engine).start()
```

4. Target apps launched by `spix_app` must accept `--spix`; `spix_app` launches `sys.executable app_path --spix`, optionally adds `--engine`, and sets `QML_SPIX=1` plus `SPIX_PORT=<port>`.

5. On headless/macOS automation, expect `QT_QPA_PLATFORM=offscreen`. For hardware apps, pass mock env explicitly, for example `env={"QC_HARDWARE_MODE": "mock"}`.

6. Consumer pytest suites must re-export fixtures themselves unless they have another explicit plugin setup:

```python
from qml_spix.fixtures import spix_app, spix_client, spix_inprocess  # noqa: F401
```

## Fixture Rules

Use `spix_app` for subprocess smoke/acceptance tests. It yields a `SpixClient` and is configured with `@pytest.mark.spix(app="path/to/app.py", ...)`.

Use `spix_inprocess` for fast integration tests where the test creates a `QQuickView`, `QQuickWindow`, or `QQmlApplicationEngine`. It is configured with `@pytest.mark.spix_inprocess(create_app=create_func)` and yields:

```python
proxy, view_or_engine, bg = spix_inprocess
```

In in-process tests, every XML-RPC call must run through `bg(...)` / `run_on_bg_thread(...)`. Calling the XML-RPC proxy directly from the Qt/test main thread can deadlock because the RPC dispatch waits for main-thread Qt work.

## API Gotchas

- `get_property()` / `getStringProperty()` return strings. Compare booleans as `"True"` / `"False"` unless the local proxy layer returns native bool for a specific method.
- `assert_property()` compares stringified values.
- `wait_for()` is a `SpixClient` helper that uses seconds and raises `TimeoutError`.
- `waitForItem()` is a server RPC that uses milliseconds and returns false on timeout.
- `press_key(path, key)` / `enterKey(path, key)` forces focus to the path first.
- `send_key(key)` / `sendKeyToWindow(key)` sends to the current focus owner and is the right tool for focus-guard tests.
- `verify_visual()` saves a screenshot under `/tmp/qml_spix_screenshots` for agent visual review.
- `compare_images()` from `qml_spix.visual` uses normalized mean squared error, not SSIM.

## Review And Planning Checklist

When assessing a GUI-test plan that mentions qml_spix, verify these against live repo state:

- The app actually imports qml_spix or starts `SpixServer` through `--spix` / `QML_SPIX=1`.
- The app launch path accepts any CLI flags that fixtures pass.
- The target QML elements have stable `objectName` values; Repeater/TableView delegates may need generated names.
- Tests refer to current controls, not deleted/stale objectNames.
- Editable fields expose readable QML properties or model getters/signals so tests can observe state after changes.
- Async UI or hardware actions are checked after a completion signal, property wait, or visible state change, not immediately after a click.
- Consumer tests distinguish high-level `SpixClient` methods from raw XML-RPC proxy methods.
- Screenshots are used for layout/render claims when visual correctness matters.

Do not assume qml_spix integration exists in a target project. Start by
searching that repo for `qml_spix`, `SpixServer`, `QML_SPIX`, `--spix`, and
relevant `objectName` coverage.

## Useful Commands

Run qml_spix library tests:

```bash
cd /path/to/qml_spix
QT_QPA_PLATFORM=offscreen python -m pytest tests/ -v
```

Manual two-terminal smoke pattern:

```bash
python app.py --spix
pytest tests/gui/test_smoke.py
```

Targeted consumer-repo pattern:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest tests/gui -q
```

## Common Failures

- `fixture spix_app not found`: consumer repo did not re-export fixtures in `tests/conftest.py`.
- App exits before server starts: target argparse does not accept `--spix`, or the server was not embedded after QML load.
- In-process test hangs: XML-RPC proxy was called directly on the main thread instead of via `bg(...)`.
- `ItemNotFoundError`: missing/stale `objectName`, delegate not instantiated, popup not open, or lookup path too broad.
- Key test passes incorrectly: `press_key` forced focus; use `send_key` for current-focus behavior.
- Visual claim is unverified: capture a screenshot with `verify_visual()` or `screenshot()` and inspect it.
