class StatisticsWindow:
    def __init__(self, parent_window, db, ui):
        self.window = parent_window
        self.db = db
        self.ui = ui

    def refresh(self):
        ...