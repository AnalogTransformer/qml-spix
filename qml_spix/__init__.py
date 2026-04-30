"""qml_spix - Pure-Python Spix-compatible XML-RPC server for PySide6 GUI automation."""

__version__ = "0.2.0"

from qml_spix.engine_resolver import resolve_window
from qml_spix.path_resolver import PathResolver, ItemNotFoundError
from qml_spix.server import SpixServer
from qml_spix.client import SpixClient
from qml_spix.testing import allocate_port, run_on_bg_thread

__all__ = [
    "SpixServer",
    "SpixClient",
    "PathResolver",
    "ItemNotFoundError",
    "resolve_window",
    "run_on_bg_thread",
    "allocate_port",
]
