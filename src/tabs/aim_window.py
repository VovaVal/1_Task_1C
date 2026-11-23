from PyQt5.QtCore import pyqtSignal, QObject

class AimWindow(QObject):
    goals_changed = pyqtSignal()

    def __init__(self, parent_window, db):
        super().__init__()

        self.window = parent_window
        self.db = db