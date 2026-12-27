from PyQt5.QtCore import QObject, Qt, pyqtSignal, QDate
from PyQt5.QtWidgets import QListWidget, QCalendarWidget, QStackedWidget, QMessageBox, QDialog, QVBoxLayout, \
    QListWidgetItem, QPushButton, QMenu, QAction
from PyQt5.QtGui import QTextCharFormat, QBrush, QColor

from datetime import datetime, timedelta

from src.tabs.aim_window import is_overdue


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
        self.listWidget_aims_deadline.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listWidget_aims_deadline.customContextMenuRequested.connect(self.show_aims_deadline_context_menu)  # при нажатии правой кнопкой мыши

        self.listWidget_tasks_deadline = main_tab.findChild(QListWidget, 'listWidget_deadline_tasks')
        self.listWidget_tasks_deadline.setSelectionMode(QListWidget.NoSelection)
        self.listWidget_tasks_deadline.setFocusPolicy(Qt.NoFocus)
        self.listWidget_tasks_deadline.itemDoubleClicked.connect(self.on_list_widget_clicked)
        self.listWidget_tasks_deadline.setStyleSheet("QListWidget::item { border: 1px solid #ccc; }")
        self.listWidget_tasks_deadline.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listWidget_tasks_deadline.customContextMenuRequested.connect(self.show_tasks_deadline_context_menu)  # при нажатии правой кнопкой мыши

        self.calendarWidget = main_tab.findChild(QCalendarWidget, 'calendarWidget')
        self.calendarWidget.clicked.connect(self.on_calendar_clicked)
        self.calendarWidget.setFocusPolicy(Qt.NoFocus)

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
        shown_year = self.calendarWidget.yearShown()
        shown_month = self.calendarWidget.monthShown()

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

        self.calendarWidget.setCurrentPage(shown_year, shown_month)

    def on_calendar_clicked(self, date):
        def double_clicked(item):
            dialog.accept()
            self.on_list_widget_clicked(item)


        date_str = date.toString("yyyy-MM-dd")

        tasks_today = []
        for task in self.db.get_all_tasks():
            try:
                dt = parse_datetime(task[4])
            except (ValueError, TypeError):
                continue
            if dt.strftime("%Y-%m-%d") == date_str:
                tasks_today.append(task)

        aims_today = []
        for aim in self.db.get_all_aim():
            try:
                dt = parse_datetime(aim[4])
            except (ValueError, TypeError):
                continue
            if dt.strftime("%Y-%m-%d") == date_str:
                aims_today.append(aim)

        if not tasks_today and not aims_today:
            QMessageBox.information(
                self.window, "Дедлайны",
                f"На {date.toString('dd.MM.yyyy')} нет дедлайнов."
            )
            return

        dialog = QDialog(self.window)
        dialog.setWindowTitle(f"Дедлайны на {date.toString('dd.MM.yyyy')}")
        dialog.setMinimumSize(400, 300)

        layout = QVBoxLayout()
        list_widget = QListWidget()
        list_widget.setSelectionMode(QListWidget.NoSelection)
        list_widget.setFocusPolicy(Qt.NoFocus)
        list_widget.itemDoubleClicked.connect(double_clicked)

        for task in tasks_today:
            (task_id, aim_id, task_name, task_description, task_date_to,
             task_is_done, created_at, updated_at) = task

            item = QListWidgetItem(f"Задача: {task_name}")
            if task_is_done:
                item.setBackground(QBrush(QColor("#C8E6C9")))
            elif is_overdue(task_date_to, task_is_done):
                item.setBackground(QBrush(QColor("#FFCDD2")))
            else:
                item.setBackground(QBrush(QColor("#BBDEFB")))

            item.setData(100, aim_id)
            list_widget.addItem(item)

        for aim in aims_today:
            (aim_id, aim_name, aim_description, aim_phrase, aim_date_to,
             aim_status, created_at, updated_at) = aim

            item = QListWidgetItem(f"Цель: {aim_name}")
            if aim_status == 'Завершена':
                item.setBackground(QBrush(QColor("#C8E6C9")))
            elif aim_status == 'Отменена':
                item.setBackground(QBrush(QColor("#E0E0E0")))
            elif is_overdue(aim_date_to, 0):
                item.setBackground(QBrush(QColor("#FFCDD2")))
            else:
                item.setBackground(QBrush(QColor("#BBDEFB")))

            item.setData(100, aim_id)
            list_widget.addItem(item)

        layout.addWidget(list_widget)

        btn_close = QPushButton("Закрыть")
        btn_close.clicked.connect(dialog.accept)
        layout.addWidget(btn_close)

        dialog.setLayout(layout)
        dialog.exec()

    def on_list_widget_clicked(self, item):
        aim_id = item.data(100)

        if aim_id is None:
            return

        self.open_aim_requested.emit(aim_id)

    def show_aims_deadline_context_menu(self, position):
        item = self.listWidget_aims_deadline.itemAt(position)

        if item is None:
            return

        context_menu = QMenu(self.window)

        action_open = QAction('Открыть цель', self.window)
        context_menu.addAction(action_open)

        selected = context_menu.exec(self.listWidget_aims_deadline.mapToGlobal(position))

        if selected == action_open:
            self.on_list_widget_clicked(item)

    def show_tasks_deadline_context_menu(self, position):
        item = self.listWidget_tasks_deadline.itemAt(position)

        if item is None:
            return

        context_menu = QMenu(self.window)

        action_open = QAction('Открыть задачу', self.window)
        context_menu.addAction(action_open)

        selected = context_menu.exec(self.listWidget_tasks_deadline.mapToGlobal(position))

        if selected == action_open:
            self.on_list_widget_clicked(item)