from __future__ import annotations

import sys

from . import APP_NAME, AUTHOR, __version__


def main() -> int:
    if "--version" in sys.argv:
        print(f"{APP_NAME} {__version__}")
        return 0

    from PyQt6.QtGui import QGuiApplication, QIcon
    from PyQt6.QtWidgets import QApplication

    from . import i18n, paths
    from .core import options
    from .ui.main_window import MainWindow

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("dev.ronova.tessera")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(AUTHOR)
    QGuiApplication.setDesktopFileName("tessera")
    app.setStyle("Fusion")
    icon = paths.resource("assets/icon.png")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    opts, prefs = options.load()
    i18n.set_language(prefs.language)
    win = MainWindow(opts, prefs)
    win.show()
    return app.exec()
