from PyQt5.QtCore import QObject, Qt, pyqtSignal, QDate
from PyQt5.QtWidgets import QListWidget, QCalendarWidget, QStackedWidget
from PyQt5.QtGui import QTextCharFormat, QBrush, QColor

from datetime import datetime, timedelta


def parse_datetime(date):
    if isinstance(date, datetime):
        return date

    formats = [
        "%d.%m.%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ]

    for date_format in formats:
        try:
            return datetime.strptime(date, date_format)
        except ValueError:
            continue

    raise ValueError(f"Неизвестный формат даты: {date}")


def check_date_listWidget(task_date_to, days=7):
    try:
        date_to = parse_datetime(task_date_to)

    except Exception:
        return False

    now = datetime.now()

    return now <= date_to <= now + timedelta(days=days) or now >= date_to


class MainWindow(QObject):
    open_aim_requested = pyqtSignal(int)

    def __init__(self, parent_window, db, ui):
        super().__init__()

        self.window = parent_window
        self.db = db
        self.ui = ui

        self.setup_main_window()

        self.refresh()

    def setup_main_window(self):
        main_tab = self.ui.main_tab
        aim_tab = self.ui.aims_tab

        self.aim_stacked_aim_window = aim_tab.findChild(QStackedWidget, 'stackedWidget_aims')

        self.listWidget_aims_deadline = main_tab.findChild(QListWidget, 'listWidget_deadline_aims')
        self.listWidget_aims_deadline.setSelectionMode(QListWidget.NoSelection)
        self.listWidget_aims_deadline.setFocusPolicy(Qt.NoFocus)
        self.listWidget_aims_deadline.itemDoubleClicked.connect(self.on_list_widget_clicked)

        self.listWidget_tasks_deadline = main_tab.findChild(QListWidget, 'listWidget_deadline_tasks')
        self.listWidget_tasks_deadline.setSelectionMode(QListWidget.NoSelection)
        self.listWidget_tasks_deadline.setFocusPolicy(Qt.NoFocus)
        self.listWidget_tasks_deadline.itemDoubleClicked.connect(self.on_list_widget_clicked)

        self.calendarWidget = main_tab.findChild(QCalendarWidget, 'calendarWidget')
        self.calendarWidget.clicked.connect(self.on_calendar_clicked)

    def refresh(self):
        aims_data = self.db.get_all_aim()
        tasks_data = self.db.get_all_tasks()
        soon_days = self.db.get_settings_soon_days()

        self.listWidget_aims_deadline.clear()
        self.listWidget_tasks_deadline.clear()

        for aim in aims_data:
            (aim_id, aim_name, aim_description, aim_phrase, aim_date_to,
             aim_status, aim_created_at, aim_updated_at) = aim

            if  aim_status not in ['Отменена', 'Завершена'] and check_date_listWidget(aim_date_to, days=soon_days):
                self.listWidget_aims_deadline.addItem(aim_name)
                item = self.listWidget_aims_deadline.item(self.listWidget_aims_deadline.count() - 1)
                item.setData(100, aim_id)

        for task in tasks_data:
            (task_id, task_aim_id, task_name, task_description, task_date_to,
             task_is_done, task_created_at, task_updated_at) = task

            if not task_is_done and check_date_listWidget(task_date_to, days=soon_days):
                self.listWidget_tasks_deadline.addItem(task_name)
                item = self.listWidget_tasks_deadline.item(self.listWidget_tasks_deadline.count() - 1)
                item.setData(100, task_aim_id)

        self.refresh_calendar()

    def refresh_calendar(self):
        self.calendarWidget.setDateTextFormat(QDate(), QTextCharFormat())

        dates_with_deadlines = set()

        for task in self.db.get_all_tasks():
            try:
                dt = parse_datetime(task[4])
                dates_with_deadlines.add(QDate(dt.year, dt.month, dt.day))
            except (ValueError, TypeError):
                continue

        for aim in self.db.get_all_aim():
            try:
                dt = parse_datetime(aim[4])
                dates_with_deadlines.add(QDate(dt.year, dt.month, dt.day))
            except (ValueError, TypeError):
                continue

        fmt = QTextCharFormat()
        fmt.setBackground(QBrush(QColor("#E3F2FD")))
        fmt.setFontWeight(80)

        for date in dates_with_deadlines:
            self.calendarWidget.setDateTextFormat(date, fmt)

    def on_calendar_clicked(self, date):
        ...

    def on_list_widget_clicked(self, item):
        aim_id = item.data(100)

        if aim_id is None:
            return

        self.open_aim_requested.emit(aim_id)