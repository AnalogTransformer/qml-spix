"""Testing utilities that do not require pytest at import time."""

from __future__ import annotations

import socket
import threading
import time
from concurrent.futures import Future
from typing import Callable, TypeVar

T = TypeVar("T")


def run_on_bg_thread(func: Callable[[], T], timeout: float = 10.0) -> T:
    """Run func on a background thread while pumping Qt events on the main thread.

    This is the safe pattern for calling XML-RPC methods from in-process tests.
    The Qt event loop runs on the main thread. RPC calls dispatch work to the
    main thread via QueuedConnection. Calling RPC directly from the main thread
    deadlocks. This helper runs the RPC on a background thread and pumps events
    on the main thread while waiting.

    Args:
        func: Callable to run on the background thread.
        timeout: Maximum seconds to wait for the result.

    Returns:
        The return value of func.

    Raises:
        Any exception raised by func, or TimeoutError if timeout exceeded.
    """
    from PySide6.QtCore import QCoreApplication

    future: Future[T] = Future()

    def _run() -> None:
        try:
            future.set_result(func())
        except Exception as e:
            future.set_exception(e)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    deadline = time.monotonic() + timeout
    while not future.done() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)

    if not future.done():
        raise TimeoutError(f"run_on_bg_thread timed out after {timeout}s")

    return future.result(timeout=0.1)


def allocate_port() -> int:
    """Allocate an available localhost TCP port.

    The OS selects the port while the socket is bound, then the socket is
    released immediately. Another process could theoretically claim it before
    use, but this is suitable for short-lived test server setup.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]
