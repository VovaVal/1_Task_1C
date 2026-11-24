from PyQt5.QtCore import pyqtSignal, QObject
from PyQt5.QtWidgets import QStackedWidget, QWidget, QLineEdit, QComboBox, QPushButton

class AimWindow(QObject):
    goals_changed = pyqtSignal()

    def __init__(self, parent_window, db, ui):
        super().__init__()

        self.window = parent_window
        self.db = db
        self.ui = ui

        self.setup_aim_tab()

    def setup_aim_tab(self):
        aim_tab = self.ui.aims_tab

        self.aim_stacked = aim_tab.findChild(QStackedWidget, 'stackedWidget_aims')
        self.aim_list_page = self.aim_stacked.findChild(QWidget, 'page_1')    # первая страница в табе со списком целей
        self.aim_info_page = self.aim_stacked.findChild(QWidget, 'page_2')    # вторая страница с инфо и задачами

        self.search_aim = aim_tab.findChild(QLineEdit, 'search_aim')

        self.comboBox_aim_status = aim_tab.findChild(QComboBox, 'comboBox_aim_status')
        self.comboBox_aim_sort = aim_tab.findChild(QComboBox, 'comboBox_aim_sort')

        self.btn_add_aim = aim_tab.findChild(QPushButton, 'btn_add_aim')
        self.btn_copy_aim = aim_tab.findChild(QPushButton, 'btn_copy_aim')
        self.btn_cancel_aim = aim_tab.findChild(QPushButton, 'btn_cancel_aim')
        self.btn_delete_aim = aim_tab.findChild(QPushButton, 'btn_delete_aim')

        self.btn_add_aim.clicked.connect(self.add_aim)
        self.btn_copy_aim.clicked.connect(self.copy_aim)
        self.btn_cancel_aim.clicked.connect(self.cancel_aim)
        self.btn_delete_aim.clicked.connect(self.delete_aim)

    def add_aim(self):
        ...

    def copy_aim(self):
        ...

    def cancel_aim(self):
        ...

    def delete_aim(self):
        ...