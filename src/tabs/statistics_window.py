class StatisticsWindow:
    def __init__(self, parent_window, db):
        self.window = parent_window
        self.db = db

    def refresh(self):
        ...