import sys
from datetime import datetime, timedelta

from PyQt5.QtCore import QObject, QTimer, pyqtSignal, Qt
from PyQt5.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QSystemTrayIcon, QVBoxLayout
)


try:
    import winsound

except ImportError:
    winsound = None


def play_notification_sound():
    if sys.platform == "win32" and winsound is not None:
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return

        except Exception:
            pass

    QApplication.beep()


class NotificationsDialog(QDialog):
    def __init__(self, notifications, on_open_aim, parent=None):
        super().__init__(parent)

        self.on_open_aim = on_open_aim
        self.setWindowTitle("Уведомления о задачах")
        self.setMinimumSize(480, 320)

        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_widget.itemDoubleClicked.connect(self._open_double_clicked)

        for item in notifications:
            deadline = item["deadline"].strftime("%d.%m.%Y %H:%M")
            tag = "ПРОСРОЧЕНА" if item["overdue"] else "Скоро дедлайн"
            row = QListWidgetItem(f"[{tag}] {item['name']} - до {deadline}")
            row.setData(100, item["aim_id"])
            self.list_widget.addItem(row)
        layout.addWidget(self.list_widget)

        if notifications:
            self.list_widget.setCurrentRow(0)
            layout.addWidget(self.list_widget)

        else:
            layout.addWidget(QLabel("Сообщений пока нет."))

        btns = QHBoxLayout()
        btn_open = QPushButton("Открыть цель")
        btn_open.setEnabled(bool(notifications))
        btn_open.clicked.connect(self._open_selected)

        btn_close = QPushButton("Закрыть")
        btn_close.clicked.connect(self.accept)

        btns.addWidget(btn_open)
        btns.addStretch()
        btns.addWidget(btn_close)
        layout.addLayout(btns)

    def _open_selected(self):
        current = self.list_widget.currentItem()
        if current is None:
            return

        aim_id = current.data(100)
        if aim_id is not None:
            self.on_open_aim(aim_id)
            self.accept()

    def _open_double_clicked(self, item):
        if item is None:
            return

        aim_id = item.data(100)
        if aim_id is not None:
            self.on_open_aim(aim_id)
            self.accept()


class ReminderManager(QObject):
    unread_changed = pyqtSignal(int)

    def __init__(self, parent_window, db, ui, aims_tab, interval_ms=30_000):
        super().__init__(parent_window)

        self.window = parent_window
        self.db = db
        self.ui = ui
        self.aims_tab = aims_tab

        self.notifications = []
        self.unread_count = 0

        icon = self.window.windowIcon()
        if icon.isNull():
            icon = self.window.style().standardIcon(self.window.style().SP_MessageBoxInformation)
        self.tray = QSystemTrayIcon(icon, self.window)
        self.tray.setToolTip("PlannerCodeOfFuture")
        self.tray.show()
        self.tray.messageClicked.connect(self.open_notifications_dialog)

        self.timer = QTimer(self)
        self.timer.setInterval(interval_ms)
        self.timer.timeout.connect(self.check_reminders)
        self.timer.start()

        QTimer.singleShot(1500, self.check_reminders)

    def check_reminders(self):
        now = datetime.now()
        hours = self.db.get_settings_reminder_hours()
        horizon = now + timedelta(hours=hours)

        active = self.db.get_active_notifications(horizon)
        self.notifications = []
        new_items = []

        for item in active:
            item["overdue"] = item["deadline"] < now
            self.notifications.append(item)

            if not item["already_sent"]:
                new_items.append(item)
                self.db.mark_reminder_sent(item["task_id"])

        self.notifications.sort(key=lambda x: x["deadline"])

        if not new_items:
            return

        self.unread_count += len(new_items)
        self.unread_changed.emit(self.unread_count)

        play_notification_sound()

        if self.tray.isSystemTrayAvailable():
            if len(new_items) == 1:
                t = new_items[0]
                body = f"{t['name']} — до {t['deadline'].strftime('%d.%m.%Y %H:%M')}"
            else:
                body = f"Новых задач с дедлайном: {len(new_items)}"
            self.tray.showMessage("Напоминание о задаче", body, QSystemTrayIcon.Information, 6000)

    def _open_aim(self, aim_id):
        if hasattr(self.ui, "tabWidget") and hasattr(self.ui, "aims_tab"):
            self.ui.tabWidget.setCurrentWidget(self.ui.aims_tab)
        self.aims_tab.open_aim_by_id(aim_id)

    def open_notifications_dialog(self):
        self.unread_count = 0
        self.unread_changed.emit(0)

        dlg = NotificationsDialog(self.notifications, self._open_aim, self.window)
        dlg.exec()