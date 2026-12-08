from PyQt5.QtWidgets import QMainWindow
from pathlib import Path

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

        self.main_tab.open_aim_requested.connect(self.aims_tab.open_aim_by_id)
        self.main_tab.open_aim_requested.connect(self._switch_to_aims_tab)

        theme_path = Path(__file__).parent.parent / 'assets' / 'themes' / 'light.qss'

        with open(theme_path, encoding='utf-8') as f:
            style = f.read()
            self.window.setStyleSheet(style)

        self.ui.tabWidget.setCurrentIndex(0)  # переключить на главную вкладку

    def _switch_to_aims_tab(self, aim_id):
        self.ui.tabWidget.setCurrentWidget(self.ui.aims_tab)