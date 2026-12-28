from pathlib import Path

from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QIcon
import sys

from src.initializer import Initializer


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    icon_path = Path(__file__).parent / 'assets' / 'icon.ico'
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    initializer = Initializer()
    initializer.window.show()

    sys.exit(app.exec())