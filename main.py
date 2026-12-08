"""Точка входа MVP автоматизированной сыроварни."""
import sys

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from cheesery.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Автоматизированная сыроварня")
    app.setFont(QFont("Segoe UI", 9))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
