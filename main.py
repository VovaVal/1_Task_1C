from PyQt5.QtWidgets import QApplication
import sys

from src.initializer import Initializer

if __name__ == '__main__':
    app = QApplication(sys.argv)

    initializer = Initializer()
    initializer.window.show()

    sys.exit(app.exec())