from PyQt5.QtCore import pyqtSignal

class AimWindow:
    goals_changed = pyqtSignal()

    def __init__(self, parent_window, db):
        self.window = parent_window
        self.db = db