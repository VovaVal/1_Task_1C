from PyQt5.QtWidgets import QMainWindow

from src.ui.ui_main_window import Ui_MainWindow
from src.database import Database
from src.tabs.main_window import MainWindow
from src.tabs.aim_window import AimWindow
from src.tabs.statistics_window import StatisticsWindow


class Initializer:
    def __init__(self):
        self.db = Database()

        self.window = QMainWindow()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self.window)

        self.main_tab = MainWindow(self.window, self.db, self.ui)
        self.aims_tab = AimWindow(self.window, self.db, self.ui)
        self.statistics_tab = StatisticsWindow(self.window, self.db, self.ui)

        self.aims_tab.goals_changed.connect(self.main_tab.refresh)
        self.aims_tab.goals_changed.connect(self.statistics_tab.refresh)

        self.ui.tabWidget.setCurrentIndex(0)  # переключить на главную вкладку