from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QMainWindow, QPushButton, QAction
from PyQt5.QtCore import Qt
from pathlib import Path

from src.ui.ui_main_window import Ui_MainWindow
from src.database import Database
from src.reminders import ReminderManager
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

        self.reminders = ReminderManager(self.window, self.db, self.ui, self.aims_tab)

        self.btn_notifications = QPushButton("🔔 Уведомления")
        self.btn_notifications.setCursor(Qt.PointingHandCursor)
        self.btn_notifications.clicked.connect(self.reminders.open_notifications_dialog)
        self.ui.tabWidget.setCornerWidget(self.btn_notifications, Qt.TopRightCorner)

        self.statistics_tab.open_aim_requested.connect(self.aims_tab.open_aim_by_id)
        self.statistics_tab.open_aim_requested.connect(self._switch_to_aims_tab)

        self.reminders.unread_changed.connect(self._update_notifications_btn)
        self.aims_tab.goals_changed.connect(self.reminders.check_reminders)

        theme_path = Path(__file__).parent.parent / 'assets' / 'themes' / 'light.qss'

        with open(theme_path, encoding='utf-8') as f:
            style = f.read()
            self.window.setStyleSheet(style)

        self.ui.tabWidget.setCurrentIndex(0)  # переключить на главную вкладку

        icon_path = Path(__file__).parent.parent / 'assets' / 'icon.ico'
        if icon_path.exists():
            self.window.setWindowIcon(QIcon(str(icon_path)))

        self._allow_quit = False
        self.window.closeEvent = self._on_window_close

        tray_menu = self.reminders.tray.contextMenu()
        if tray_menu is not None:
            act_show = QAction("Открыть", self.window)
            act_show.triggered.connect(self._show_window)
            act_notif = QAction("Уведомления", self.window)
            act_notif.triggered.connect(self.reminders.open_notifications_dialog)
            act_quit = QAction("Выход", self.window)
            act_quit.triggered.connect(self._quit_app)

            tray_menu.insertSeparator(tray_menu.actions()[0]) if tray_menu.actions() else None
            tray_menu.addAction(act_show)
            tray_menu.addAction(act_notif)
            tray_menu.addSeparator()
            tray_menu.addAction(act_quit)

    def _switch_to_aims_tab(self, aim_id):
        self.ui.tabWidget.setCurrentWidget(self.ui.aims_tab)

    def _update_notifications_btn(self, count: int):
        self.btn_notifications.setText(f"🔔 Уведомления ({count})" if count > 0 else "🔔 Уведомления")

    def _show_window(self):
        self.window.showNormal()
        self.window.activateWindow()
        self.window.raise_()

    def _on_window_close(self, event):
        if self._allow_quit:
            event.accept()
            return
        event.ignore()
        self.window.hide()
        if self.reminders.tray.isSystemTrayAvailable():
            self.reminders.tray.showMessage(
                "PlannerCodeOfFuture",
                "Приложение свёрнуто в трей и продолжает проверять напоминания.",
                self.reminders.tray.Information,
                3000,
            )

    def _quit_app(self):
        self._allow_quit = True
        self.reminders.tray.hide()
        self.window.close()
        from PyQt5.QtWidgets import QApplication
        QApplication.quit()