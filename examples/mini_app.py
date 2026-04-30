"""Minimal PySide6 app for testing qml_spix.

Usage:
    python examples/mini_app.py           # Normal mode
    python examples/mini_app.py --spix    # With Spix server on port 9000
"""

import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView

from qml_spix.server import SpixServer, is_spix_enabled


def main():
    app = QGuiApplication(sys.argv)

    view = QQuickView()
    qml_path = Path(__file__).parent / "mini_app.qml"
    view.setSource(QUrl.fromLocalFile(str(qml_path)))

    if view.status() != QQuickView.Status.Ready:
        for error in view.errors():
            print(f"QML Error: {error.toString()}", file=sys.stderr)
        return 1

    view.setTitle("qml_spix Mini App")
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(400, 300)
    view.show()

    server = None
    if is_spix_enabled():
        server = SpixServer(view)
        server.start()
        print(f"Spix server started on 127.0.0.1:{server._port}")

    ret = app.exec()

    if server:
        server.stop()

    return ret


if __name__ == "__main__":
    sys.exit(main())
