"""Pytest fixtures for qml_spix - launch apps and connect clients.

Provides:
- spix_app: Launch an app as subprocess with --spix, yield connected client.
- spix_client: Connect to an already-running app (manual dev workflow).
- spix_inprocess: In-process fixture for fast integration tests.
- run_on_bg_thread: Run a function on a background thread while pumping Qt events.
- allocate_port: Get a unique available port for test servers.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

from qml_spix.client import SpixClient
from qml_spix.testing import allocate_port, run_on_bg_thread


def _detect_headless() -> bool:
    """Check if running without a display (CI/headless Linux/macOS offscreen).

    Returns True on macOS too - offscreen mode works fine and is needed for
    CI and test automation where no window should appear.
    """
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return True
    if sys.platform == "darwin":
        return True  # Default to offscreen for test automation
    return os.environ.get("DISPLAY") is None and os.environ.get("WAYLAND_DISPLAY") is None


@pytest.fixture
def spix_app(request):
    """Launch an application with --spix and yield a connected SpixClient.

    Configure via @pytest.mark.spix:
        @pytest.mark.spix(app="path/to/app.py", port=9000, mock=True)
        @pytest.mark.spix(app="path/to/app.py", engine=True)

    Args (via marker):
        app: Path to the Python app to launch (required).
        port: Server port (default 9000).
        mock: If True, set QML_SPIX_MOCK=1 env var.
        engine: If True, pass --engine flag so the app uses QQmlApplicationEngine.
        args: Additional command-line arguments.
    """
    marker = request.node.get_closest_marker("spix")
    if marker is None:
        pytest.skip("spix_app requires @pytest.mark.spix(app=...)")

    app_path = marker.kwargs.get("app")
    if not app_path:
        pytest.skip("spix_app requires @pytest.mark.spix(app='path/to/app.py')")

    port = marker.kwargs.get("port", 9000)
    mock = marker.kwargs.get("mock", False)
    extra_args = marker.kwargs.get("args", [])
    user_env = marker.kwargs.get("env", {})

    env = os.environ.copy()
    env["QML_SPIX"] = "1"
    env["SPIX_PORT"] = str(port)
    if mock:
        env["QML_SPIX_MOCK"] = "1"
    if _detect_headless():
        env["QT_QPA_PLATFORM"] = "offscreen"
    # Apply user-provided env overrides last (can override anything above)
    env.update(user_env)

    engine = marker.kwargs.get("engine", False)

    cmd = [sys.executable, app_path, "--spix"]
    if engine:
        cmd.append("--engine")
    cmd.extend(list(extra_args))
    proc = subprocess.Popen(cmd, env=env)

    client = SpixClient(port=port, retry_timeout=10.0)
    try:
        client.connect()
    except ConnectionError:
        proc.terminate()
        proc.wait(timeout=5)
        raise

    yield client

    try:
        client.quit()
    except Exception:
        pass

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


@pytest.fixture
def spix_client(request):
    """Connect to an already-running Spix server.

    For manual dev workflow: start the app yourself, then run tests.

    Configure via @pytest.mark.spix:
        @pytest.mark.spix(port=9000)
    """
    marker = request.node.get_closest_marker("spix")
    port = 9000
    if marker:
        port = marker.kwargs.get("port", 9000)

    client = SpixClient(port=port, retry_timeout=5.0)
    client.connect()
    yield client


@pytest.fixture
def spix_inprocess(request, qapp):
    """In-process fixture for fast integration tests.

    Function-scoped: each test gets a fresh app/server to avoid state leakage.

    Configure via @pytest.mark.spix_inprocess:
        @pytest.mark.spix_inprocess(create_app=my_create_func)
        @pytest.mark.spix_inprocess(create_app=my_create_func, app_kwargs={"config": cfg})

    The create_app callable receives (qapp, **app_kwargs) and must return
    a QQuickView, QQuickWindow, or QQmlApplicationEngine with QML loaded.

    Yields:
        Tuple of (proxy, view_or_window, run_on_bg_thread) where proxy is an
        xmlrpc.client.ServerProxy connected to the embedded SpixServer.
    """
    import xmlrpc.client

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQuick import QQuickView, QQuickWindow

    from qml_spix.server import SpixServer

    marker = request.node.get_closest_marker("spix_inprocess")
    if marker is None:
        pytest.skip("spix_inprocess requires @pytest.mark.spix_inprocess(create_app=...)")

    create_app = marker.kwargs.get("create_app")
    if create_app is None:
        pytest.skip("spix_inprocess requires create_app callable")

    app_kwargs = marker.kwargs.get("app_kwargs", {})
    port = allocate_port()

    view_or_engine = create_app(qapp, **app_kwargs)

    # Show the window if it's a QQuickView or QQuickWindow
    if isinstance(view_or_engine, (QQuickView, QQuickWindow)):
        view_or_engine.show()
    QCoreApplication.processEvents()

    server = SpixServer(view_or_engine, port=port)
    server.start()
    time.sleep(0.05)

    proxy = xmlrpc.client.ServerProxy(
        f"http://127.0.0.1:{port}",
        allow_none=True,
    )

    yield proxy, view_or_engine, run_on_bg_thread

    server.stop()
    if isinstance(view_or_engine, (QQuickView, QQuickWindow)):
        view_or_engine.close()
