from datetime import datetime
from PyQt5.QtCore import pyqtSignal, QObject, QDateTime, Qt
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (
    QStackedWidget, QWidget, QLineEdit, QComboBox, QPushButton, QDialog, QVBoxLayout, QLabel,
    QDateTimeEdit, QDialogButtonBox, QMessageBox, QListWidget, QProgressBar, QMenu, QAction,
    QInputDialog, QTextEdit, QHBoxLayout, QSpinBox, QButtonGroup, QRadioButton, QGroupBox
)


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


def is_overdue(date_to, is_done):
    if is_done:
        return False

    try:
        date_to = parse_datetime(date_to)
    except (ValueError, TypeError):
        return False

    return date_to < datetime.now()


def task_matches_filter(task, filter_text):
    task_id, aim_id, name, desc, date_to, is_done, created, updated = task
    if filter_text == 'Все':
        return True
    if filter_text == 'Активные':
        return is_done == 0 and not is_overdue(date_to, is_done)
    if filter_text == 'Выполненные':
        return is_done == 1
    if filter_text == 'Просроченные':
        return is_done == 0 and is_overdue(date_to, is_done)
    return True


def check_before_tasks_is_done(tasks, current_task_id: int):
    '''проверяет выполнены ли прошлые задачи'''
    sorted_tasks = sorted(tasks, key=lambda task: parse_datetime(task[4]))
    found_current_task = False

    for task in sorted_tasks:
        task_id, aim_id, task_name, task_description, task_date_to, task_is_done, created_at, updated_at = task
        if current_task_id == task_id:
            found_current_task = True
            break
        if not task_is_done:
            return False

    return found_current_task


def check_after_tasks_not_done(tasks, current_task_id: int):
    '''проверяет не выполнены ли последующие задачи'''
    sorted_tasks = sorted(tasks, key=lambda task: parse_datetime(task[4]))
    found_current_task = False

    for task in sorted_tasks:
        task_id, aim_id, task_name, task_description, task_date_to, task_is_done, created_at, updated_at = task
        if found_current_task and task_is_done:
            return False
        if current_task_id == task_id:
            found_current_task = True

    return found_current_task


def add_task_checks(tasks, current_task_date_to):
    '''проверяет нет ли у нового задания совпадения по времени с уже существующими задачами,
     а также не добавляет ли пользователь задачу в промежуток, где все задачи уже выполнены'''
    current_task_date_to = parse_datetime(current_task_date_to)
    sorted_tasks = sorted(tasks, key=lambda task: parse_datetime(task[4]))

    for task in sorted_tasks:
        task_id, aim_id, task_name, task_description, task_date_to, task_is_done, created_at, updated_at = task
        date_to = parse_datetime(task_date_to)

        if current_task_date_to == date_to:
            return False
        elif current_task_date_to < date_to and task_is_done:
            return False

    return True


def edit_task_check(tasks, current_task_id: int, new_date_to):
    current_task_date_to = parse_datetime(new_date_to)
    sorted_tasks = sorted(tasks, key=lambda task: parse_datetime(task[4]))

    found_current_task_id = False
    prev_date_to = next_date_to = None

    for task in sorted_tasks:
        task_id, aim_id, task_name, task_description, task_date_to, task_is_done, created_at, updated_at = task
        date_to = parse_datetime(task_date_to)

        if task_id == current_task_id:
            found_current_task_id = True
            continue
        elif not found_current_task_id:
            prev_date_to = date_to
        elif next_date_to is None:
            next_date_to = date_to

    if not found_current_task_id:
        return False
    if prev_date_to is None:
        return True
    elif next_date_to is None:
        return prev_date_to < current_task_date_to

    return (current_task_date_to > prev_date_to) and (current_task_date_to < next_date_to)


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
        self.current_aim_id = None

        self.aim_stacked = aim_tab.findChild(QStackedWidget, 'stackedWidget_aims')
        self.aim_list_page = self.aim_stacked.findChild(QWidget, 'page_1')
        self.aim_info_page = self.aim_stacked.findChild(QWidget, 'page_2')

        self.search_aim = aim_tab.findChild(QLineEdit, 'search_aim')
        self.search_aim.textChanged.connect(self.search_aim_func)

        self.comboBox_aim_status = aim_tab.findChild(QComboBox, 'comboBox_aim_status')
        self.comboBox_aim_status.currentTextChanged.connect(self.on_combobox_aim_status_changed)
        self.comboBox_aim_sort = aim_tab.findChild(QComboBox, 'comboBox_aim_sort')
        self.comboBox_aim_sort.currentTextChanged.connect(self.on_combobox_aim_sort_changed)

        self.btn_add_aim = aim_tab.findChild(QPushButton, 'btn_add_aim')
        self.btn_copy_aim = aim_tab.findChild(QPushButton, 'btn_copy_aim')
        self.btn_cancel_aim = aim_tab.findChild(QPushButton, 'btn_cancel_aim')
        self.btn_delete_aim = aim_tab.findChild(QPushButton, 'btn_delete_aim')

        self.btn_add_aim.clicked.connect(self.add_aim)
        self.btn_copy_aim.clicked.connect(self.copy_aim_dialog)
        self.btn_cancel_aim.clicked.connect(self.cancel_aim_dialog)
        self.btn_delete_aim.clicked.connect(self.delete_aim_dialog)

        self.listWidget_aims = aim_tab.findChild(QListWidget, 'listWidget_aims')
        self.listWidget_aims.setSelectionMode(QListWidget.NoSelection)
        self.listWidget_aims.setFocusPolicy(Qt.NoFocus)
        self.listWidget_aims.itemClicked.connect(self.on_aim_clicked)
        self.listWidget_aims.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listWidget_aims.customContextMenuRequested.connect(self.show_aims_context_menu)

        self.label_aim = aim_tab.findChild(QLabel, 'label_aim')
        self.label_description = aim_tab.findChild(QLabel, 'label_description')
        self.label_phrase = aim_tab.findChild(QLabel, 'label_phrase')
        self.label_date_to = aim_tab.findChild(QLabel, 'label_date_to')

        self.btn_back_aim = aim_tab.findChild(QPushButton, 'btn_back_aim')
        self.btn_back_aim.clicked.connect(self.btn_back_aim_clicked)

        self.btn_copy_aim_aim = aim_tab.findChild(QPushButton, 'btn_copy_aim_aim')
        self.btn_copy_aim_aim.clicked.connect(self.copy_aim_aim)
        self.btn_edit_aim_aim = aim_tab.findChild(QPushButton, 'btn_edit_aim_aim')
        self.btn_edit_aim_aim.clicked.connect(self.btn_edit_aim_aim_clicked)
        self.btn_cancel_aim_aim = aim_tab.findChild(QPushButton, 'btn_cancel_aim_aim')
        self.btn_cancel_aim_aim.clicked.connect(self.btn_cancel_aim_aim_clicked)
        self.btn_delete_aim_aim = aim_tab.findChild(QPushButton, 'btn_delete_aim_aim')
        self.btn_delete_aim_aim.clicked.connect(self.btn_delete_aim_aim_clicked)

        self.btn_add_task = aim_tab.findChild(QPushButton, 'btn_add_task')
        self.btn_add_task.clicked.connect(self.btn_add_task_clicked)
        self.btn_copy_task = aim_tab.findChild(QPushButton, 'btn_copy_task')
        self.btn_copy_task.clicked.connect(self.copy_task_dialog)
        self.btn_edit_task = aim_tab.findChild(QPushButton, 'btn_edit_task')
        self.btn_edit_task.clicked.connect(self.edit_task_dialog_window)
        self.btn_delete_task = aim_tab.findChild(QPushButton, 'btn_delete_task')
        self.btn_delete_task.clicked.connect(self.delete_task_dialog)

        self.listWidget_tasks_aims = aim_tab.findChild(QListWidget, 'listWidget_tasks_aims')
        self.listWidget_tasks_aims.setSelectionMode(QListWidget.NoSelection)
        self.listWidget_tasks_aims.setFocusPolicy(Qt.NoFocus)
        self.listWidget_tasks_aims.itemDoubleClicked.connect(self.on_aim_tasks_clicked)
        self.listWidget_tasks_aims.itemChanged.connect(self.on_task_checked)
        self.listWidget_tasks_aims.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listWidget_tasks_aims.customContextMenuRequested.connect(self.show_tasks_context_menu)

        self.comboBox_tasks_filter = aim_tab.findChild(QComboBox, 'comboBox_tasks_filter')
        self.comboBox_tasks_filter.currentTextChanged.connect(self.on_combobox_tasks_filter_changed)

        self.progressBar_aim = aim_tab.findChild(QProgressBar, 'progressBar_aim')

        self.load_aims()

    def _clone_aim_with_tasks(self, aim_id: int):
        aim_data = self.db.get_aim_data(aim_id)
        if aim_data is None:
            return None

        _, name, description, phrase, date_to, status, created_at, updated_at = aim_data
        new_aim_id = self.db.add_aim(name + ' - копия', date_to, description, phrase)

        tasks_list = self.db.get_tasks(aim_id)
        for task in tasks_list:
            task_id, _, t_name, t_description, t_date_to, _, _, _ = task
            new_task_id = self.db.add_task(new_aim_id, t_name, t_description, t_date_to, False)
            if hasattr(self.db, "get_task_reminders") and hasattr(self.db, "replace_task_reminders"):
                rules = [
                    {"mode": mode, "before_minutes": before_minutes, "trigger_at": trigger_at}
                    for _, mode, before_minutes, trigger_at, _ in self.db.get_task_reminders(task_id)
                ]
                if rules:
                    self.db.replace_task_reminders(new_task_id, rules, parse_datetime(t_date_to))

        return new_aim_id

    def open_aim_by_id(self, aim_id: int):
        data = self.db.get_aim_data(aim_id)
        if data is None:
            QMessageBox.warning(self.window, 'Ошибка', 'Цель не найдена.')
            return

        self.current_aim_id = aim_id
        self.update_aim_window_task(data)

    def add_aim(self):
        dialog = AddAimDialog(self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, deadline, description = dialog.get_data()

            if self.db.aim_exists(name):
                reply = QMessageBox.question(
                    self.window, "Похожая цель",
                    f"Цель с названием <{name}> уже существует.\nВсё равно создать?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                if reply != QMessageBox.Yes:
                    return

            self.db.add_aim(name, deadline, description=description, status='Создана')
            self.load_aims()
            self.goals_changed.emit()

    def copy_aim(self, item):
        aim_id = item.data(100)
        if self._clone_aim_with_tasks(aim_id) is None:
            QMessageBox.warning(
                self.window, 'Ошибка при копировании цели',
                'Произошла ошибка при копировании цели.\nДанной цели в базе данных нет!',
                QMessageBox.Ok, QMessageBox.Ok
            )
            return

        self.load_aims()
        self.goals_changed.emit()
        QMessageBox.information(self.window, 'Копия создана', 'Копия цели была удачно создана!')

    def copy_aim_aim(self):
        if self._clone_aim_with_tasks(self.current_aim_id) is None:
            QMessageBox.warning(
                self.window, 'Ошибка при копировании цели',
                'Произошла ошибка при копировании цели.\nДанной цели в базе данных нет!',
                QMessageBox.Ok, QMessageBox.Ok
            )
            return

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        QMessageBox.information(self.window, 'Копия создана', 'Копия цели была удачно создана!')

    def copy_aim_dialog(self):
        aim_data = self.db.get_all_aim()
        if aim_data is None:
            QMessageBox.information(self.window, 'Нет целей', 'Произошла ошибка при получении цели')
            return

        dialog = AimsDialog(aim_data, 'Копирование цели', 'Выберите цель для копирования (одну):', self.window, True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_aim_ids()
            if not selected_ids:
                return
            for aim_id in selected_ids:
                self._clone_aim_with_tasks(aim_id)
        else:
            return

        self.load_aims()
        self.goals_changed.emit()
        QMessageBox.information(self.window, 'Копия создана', 'Копия цели была удачно создана!')

    def cancel_aim(self, items_list):
        reply = QMessageBox.question(
            self.window, "Отменить цель/цели",
            "Вы уверены, что хотите отменить выполнение цели/целей?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        for item in items_list:
            aim_id = item.data(100)
            aim_data = self.db.get_aim_data(aim_id)
            if aim_data is None:
                continue
            _, name, description, phrase, date_to, _, _, _ = aim_data
            self.db.edit_aim(aim_id, name, date_to, description, phrase, 'Отменена')

        self.load_aims()
        self.goals_changed.emit()

    def cancel_aim_dialog(self):
        aim_data = self.db.get_all_aim()
        if aim_data is None:
            QMessageBox.information(self.window, 'Нет целей', 'Нет целей для отмены')
            return

        dialog = AimsDialog(aim_data, 'Отмена целей', 'Выберите цель/цели для отмены:', self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for aim_id in dialog.get_selected_aim_ids():
                row = self.db.get_aim_data(aim_id)
                if row is None:
                    continue
                _, name, description, phrase, date_to, _, _, _ = row
                self.db.edit_aim(aim_id, name, date_to, description, phrase, 'Отменена')

        self.load_aims()
        self.goals_changed.emit()

    def delete_aim(self, items_list):
        reply = QMessageBox.question(
            self.window, "Удалить цель/цели",
            "Вы уверены, что хотите удалить цель/цели?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        for item in items_list:
            self.db.delete_aim(item.data(100))

        self.load_aims()
        self.goals_changed.emit()

    def delete_aim_dialog(self):
        aim_data = self.db.get_all_aim()
        if aim_data is None:
            QMessageBox.information(self.window, 'Нет целей', 'Нет целей для удаления')
            return

        dialog = AimsDialog(aim_data, 'Удаление целей', 'Выберите цель/цели для удаления:', self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for aim_id in dialog.get_selected_aim_ids():
                self.db.delete_aim(aim_id)

        self.load_aims()
        self.goals_changed.emit()

    def rename_aim(self, item):
        aim_id = item.data(100)
        aim_data = self.db.get_aim_data(aim_id)
        if aim_data is None:
            QMessageBox.warning(self.window, "Ошибка", "Цель не найдена.")
            return

        old_name = aim_data[1]
        new_name, ok = QInputDialog.getText(self.window, 'Переименовать цель', 'Новое название: ', text=old_name)
        if not ok:
            return

        new_name = new_name.strip()
        if not new_name:
            QMessageBox.warning(self.window, "Ошибка", "Название не может быть пустым.")
            return

        if new_name != old_name:
            if self.db.aim_exists(new_name, exclude_id=aim_id):
                reply = QMessageBox.question(
                    self.window, "Похожая цель",
                    f"Цель с названием <{new_name}> уже существует.\nВсё равно переименовать?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                )
                if reply != QMessageBox.Yes:
                    return

            _, _, description, phrase, date_to, status, _, _ = aim_data
            self.db.edit_aim(aim_id, new_name, date_to, description=description, phrase=phrase, status=status)

        self.load_aims()
        self.goals_changed.emit()

    def load_aims(self):
        self.listWidget_aims.clear()

        status_map = {
            'Активные': 'Активна',
            'Завершенные': 'Завершена',
            'Отмененные': 'Отменена',
            'Созданные': 'Создана',
        }
        status = status_map.get(self.comboBox_aim_status.currentText(), 'Все')

        sort_map = {
            'По названию (А–Я)': 'алфавит',
            'По сроку: ближние сначала': 'дата_ближние',
            'По сроку: дальние сначала': 'дата_дальние',
        }
        sort = sort_map.get(self.comboBox_aim_sort.currentText(), 'алфавит')
        search_line_text = self.search_aim.text().strip('\n').strip().lower()

        data = self.db.get_aims_list(status, sort, search_line_text)
        for aim_id, name in data:
            self.listWidget_aims.addItem(name)
            item = self.listWidget_aims.item(self.listWidget_aims.count() - 1)
            item.setData(100, aim_id)

        self.aim_stacked.setCurrentIndex(0)
        self.goals_changed.emit()

    def on_combobox_aim_status_changed(self, text):
        self.load_aims()

    def on_combobox_aim_sort_changed(self, text):
        self.load_aims()

    def search_aim_func(self, text):
        self.load_aims()

    def show_aims_context_menu(self, position):
        item = self.listWidget_aims.itemAt(position)
        if item is None:
            return

        context_menu = QMenu(self.window)
        action_add = QAction('Добавить цель', self.window)
        action_copy = QAction('Копировать цель', self.window)
        action_cancel = QAction('Отменить цель', self.window)
        action_delete = QAction('Удалить цель', self.window)
        action_rename = QAction('Переименовать цель', self.window)

        for act in (action_add, action_copy, action_cancel, action_delete, action_rename):
            context_menu.addAction(act)

        selected = context_menu.exec(self.listWidget_aims.mapToGlobal(position))
        if selected == action_add:
            self.add_aim()
        elif selected == action_copy:
            self.copy_aim(item)
        elif selected == action_cancel:
            self.cancel_aim([item])
        elif selected == action_delete:
            self.delete_aim([item])
        elif selected == action_rename:
            self.rename_aim(item)

    def show_tasks_context_menu(self, position):
        item = self.listWidget_tasks_aims.itemAt(position)
        if item is None:
            return

        context_menu = QMenu(self.window)
        action_look_info = QAction('Просмотреть информацию', self.window)
        action_add = QAction('Добавить задачу', self.window)
        action_reminder = QAction('Добавить напоминание', self.window)
        action_copy = QAction('Копировать задачу', self.window)
        action_edit = QAction('Редактировать задачу', self.window)
        action_delete = QAction('Удалить задачу', self.window)

        for act in (action_look_info, action_add, action_reminder, action_copy, action_delete, action_edit):
            context_menu.addAction(act)

        selected = context_menu.exec(self.listWidget_tasks_aims.mapToGlobal(position))
        task_id = item.data(100)

        if selected == action_look_info:
            self.on_aim_tasks_clicked(item)
        elif selected == action_add:
            self.btn_add_task_clicked()
        elif selected == action_reminder:
            self.manage_task_reminders(task_id)
        elif selected == action_copy:
            self.copy_task(task_id)
        elif selected == action_delete:
            self.delete_task([task_id])
        elif selected == action_edit:
            self.edit_task_dialog(task_id)

    def manage_task_reminders(self, task_id: int):
        task = self.db.get_task(task_id)
        if task is None:
            QMessageBox.warning(self.window, "Ошибка", "Задача не найдена.")
            return

        _, _, task_name, _, task_date_to, _, _, _ = task
        existing = self.db.get_task_reminders(task_id) if hasattr(self.db, "get_task_reminders") else []

        dlg = ManageTaskRemindersDialog(task_name, task_date_to, existing, parent=self.window)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            rules = dlg.get_rules()
            deadline_dt = parse_datetime(task_date_to)
            if hasattr(self.db, "replace_task_reminders"):
                self.db.replace_task_reminders(task_id, rules or [], deadline_dt)
            self.goals_changed.emit()

    def on_aim_clicked(self, item):
        aim_id = item.data(100)
        data = self.db.get_aim_data(aim_id)
        if data is None:
            QMessageBox.warning(self.window, 'Ошибка при открытии цели', 'Такой цели не существует!', QMessageBox.Ok)
            return

        self.current_aim_id = aim_id
        self.update_aim_window_task(data)

    def btn_back_aim_clicked(self):
        self.load_aims()

    def delete_task(self, task_id_list: list):
        reply = QMessageBox.question(
            self.window, 'Удаление задач',
            'Удалить данную задачу?' if len(task_id_list) == 1 else 'Удалить данные задачи?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        for task_id in task_id_list:
            self.db.delete_task(task_id)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        self.goals_changed.emit()

    def copy_task(self, task_id: int):
        data = self.db.get_task(task_id)
        aim_data = self.db.get_aim_data(self.current_aim_id)
        if data is None or aim_data is None:
            QMessageBox.information(self.window, 'Ошибка при копировании задачи', 'Задачи нет в базе данных.')
            return

        _, _, name, description, date_to, _, _, _ = data
        _, _, _, _, deadline, _, _, _ = aim_data
        existing_reminders = self.db.get_task_reminders(task_id) if hasattr(self.db, "get_task_reminders") else []

        dialog = AddTaskAimDialog(
            name, description, date_to, deadline,
            parent_window=self.window, date_to_not_the_same=True,
            existing_reminders=existing_reminders,
        )
        dialog.name_edit.setText(f"{name} (копия)")

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name, new_description, new_date_to = dialog.get_data()
            if not add_task_checks(self.db.get_tasks(self.current_aim_id), new_date_to):
                QMessageBox.warning(
                    self.window, "Ошибка при копировании задачи",
                    "Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    "Также нельзя добавлять задачу между уже выполненными!"
                )
                return

            new_task_id = self.db.add_task(self.current_aim_id, new_name.strip(), new_description.strip(), new_date_to, False)
            rules = dialog.get_reminders_rules()
            if rules is not None and hasattr(self.db, "replace_task_reminders"):
                self.db.replace_task_reminders(new_task_id, rules, parse_datetime(new_date_to))

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        self.goals_changed.emit()

    def copy_task_dialog(self):
        task_data = self.db.get_tasks(self.current_aim_id)
        if not task_data:
            QMessageBox.information(self.window, 'Нет задач', 'Нет задач для копирования')
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для копирования', 'Выберите задачу для копирования:', self.window, True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_id = dialog.get_selected_task_ids()
            if selected_id:
                self.copy_task(selected_id[0])

    def update_aim_window_task(self, data):
        self.listWidget_tasks_aims.clear()
        aim_id, aim_name, aim_description, aim_phrase, date_to, status, created_at, updated_at = data

        self.label_aim.setText(aim_name)
        self.label_description.setText(aim_description)
        self.label_phrase.setText(aim_phrase)
        self.label_date_to.setText(date_to)

        text_tasks_filter = self.comboBox_tasks_filter.currentText()
        all_tasks_num = 0
        completed_tasks_num = 0

        tasks = self.db.get_tasks(aim_id)
        for el in sorted(tasks, key=lambda task: parse_datetime(task[4])):
            task_id, _, task_name, _, task_date_to, task_is_done, _, _ = el
            all_tasks_num += 1
            if task_is_done:
                completed_tasks_num += 1

            if task_matches_filter(el, text_tasks_filter):
                self.listWidget_tasks_aims.addItem(task_name)
                item = self.listWidget_tasks_aims.item(self.listWidget_tasks_aims.count() - 1)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)

                font = item.font()
                if task_is_done == 1:
                    item.setBackground(QBrush(QColor("#C8E6C9")))
                    font.setStrikeOut(True)
                elif is_overdue(task_date_to, task_is_done):
                    font.setStrikeOut(False)
                    item.setBackground(QBrush(QColor("#FFCDD2")))
                else:
                    item.setBackground(QBrush(QColor("#BBDEFB")))

                item.setFont(font)
                item.setData(100, task_id)

        value = 0 if all_tasks_num == 0 else round(completed_tasks_num * 100 / all_tasks_num)
        self.progressBar_aim.setValue(value)

        if value == 100:
            self.ui.aim_completed_label.setText('Задача выполнена!!!')
            self.ui.aim_completed_label.setStyleSheet("color: green; font-size: 32px;")
            self.ui.aim_completed_label.setHidden(False)

            if status != 'Завершена':
                QMessageBox.information(self.window, 'Цель выполнена', 'Цель достигнута. Отличная работа!')
            status = 'Завершена'
        else:
            self.ui.aim_completed_label.setHidden(True)
            if status == 'Завершена':
                status = 'Активна'

        self.db.edit_aim(aim_id, aim_name, date_to, description=aim_description, phrase=aim_phrase, status=status)
        self.aim_stacked.setCurrentIndex(1)
        self.goals_changed.emit()

    def btn_edit_aim_aim_clicked(self):
        data = self.db.get_aim_data(self.current_aim_id)
        if data is None:
            QMessageBox.warning(self.window, 'Ошибка при открытии редактирования', 'Ошибка при открытии редактирования цели.')
            return

        aim_id, aim_name, aim_description, aim_phrase, date_to, status, _, _ = data
        dialog = EditAimDialog(aim_name, aim_description, aim_phrase, date_to, self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, description, phrase, deadline = dialog.get_data()

            if self.db.aim_exists(name, exclude_id=aim_id):
                reply = QMessageBox.question(
                    self.window, "Похожая цель",
                    f"Цель с названием <{name}> уже существует.\nВсё равно редактировать?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                )
                if reply != QMessageBox.Yes:
                    return

            aim_deadline = parse_datetime(deadline)
            if any(aim_deadline < parse_datetime(t[4]) for t in self.db.get_tasks(self.current_aim_id)):
                QMessageBox.warning(self.window, "Ошибка", "Дедлайн цели не может быть позже дедлайна задач!")
                return

            self.db.edit_aim(aim_id, name, deadline, description=description, phrase=phrase, status=status)
            self.update_aim_window_task(self.db.get_aim_data(aim_id))
            self.goals_changed.emit()

    def btn_cancel_aim_aim_clicked(self):
        aim_id, name, description, phrase, date_to, _, _, _ = self.db.get_aim_data(self.current_aim_id)
        reply = QMessageBox.question(
            self.window, 'Отменить цель',
            f'Вы уверены, что хотите отменить выполнение цели: {name}?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        self.db.edit_aim(self.current_aim_id, name, date_to, description=description, phrase=phrase, status='Отменена')
        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        self.goals_changed.emit()

    def btn_delete_aim_aim_clicked(self):
        aim_id, name, *_ = self.db.get_aim_data(self.current_aim_id)
        reply = QMessageBox.question(
            self.window, 'Удалить цель',
            f'Вы уверены, что хотите удалить цель: {name}?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        self.db.delete_aim(self.current_aim_id)
        self.load_aims()
        self.goals_changed.emit()

    def btn_add_task_clicked(self):
        aim_data = self.db.get_aim_data(self.current_aim_id)
        if aim_data is None:
            QMessageBox.information(self.window, 'Ошибка при добавлении задачи', 'Цели нет в базе данных.')
            return

        aim_id, aim_name, _, _, deadline, aim_status, _, _ = aim_data
        dialog = AddTaskDialog(deadline=deadline, parent=self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, description, task_deadline = dialog.get_data()

            if not add_task_checks(self.db.get_tasks(self.current_aim_id), task_deadline):
                QMessageBox.warning(
                    self.window, "Ошибка при добавлении задачи",
                    "Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    "Также нельзя добавлять задачу между уже выполненными!"
                )
                return

            new_task_id = self.db.add_task(self.current_aim_id, name, description, task_deadline, False)
            rules = dialog.get_reminders_rules()
            if rules is not None and hasattr(self.db, "replace_task_reminders"):
                self.db.replace_task_reminders(new_task_id, rules, parse_datetime(task_deadline))

            if aim_status == 'Создана':
                self.db.edit_aim(aim_id, aim_name, deadline, status='Активна')

            self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
            self.goals_changed.emit()

    def edit_task_dialog(self, task_id: int):
        data = self.db.get_task(task_id)
        aim_data = self.db.get_aim_data(self.current_aim_id)
        if data is None or aim_data is None:
            QMessageBox.information(self.window, 'Ошибка при редактировании задачи', 'Задачи нет в базе данных.')
            return

        _, _, name, description, date_to, is_done, _, _ = data
        _, _, _, _, deadline, _, _, _ = aim_data
        existing_reminders = self.db.get_task_reminders(task_id) if hasattr(self.db, "get_task_reminders") else []

        dialog = AddTaskAimDialog(
            name, description, date_to, deadline,
            parent_window=self.window, existing_reminders=existing_reminders
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name, new_description, new_date_to = dialog.get_data()
            if not edit_task_check(self.db.get_tasks(self.current_aim_id), task_id, new_date_to):
                QMessageBox.warning(
                    self.window, "Ошибка при редактировании задачи",
                    "Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    "Также нельзя добавлять задачу между уже выполненными!"
                )
                return

            self.db.edit_task(task_id, new_name.strip(), new_description.strip(), new_date_to, is_done)
            new_deadline_dt = parse_datetime(new_date_to)
            rules = dialog.get_reminders_rules()
            if rules is not None and hasattr(self.db, "replace_task_reminders"):
                self.db.replace_task_reminders(task_id, rules, new_deadline_dt)
            elif hasattr(self.db, "recalculate_task_reminders"):
                self.db.recalculate_task_reminders(task_id, new_deadline_dt)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        self.goals_changed.emit()

    def edit_task_dialog_window(self):
        task_data = self.db.get_tasks(self.current_aim_id)
        if not task_data:
            QMessageBox.information(self.window, 'Нет задач', 'Нет задач для редактирования')
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для редактирования', 'Выберите задачу для редактирования:', self.window, True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_id = dialog.get_selected_task_ids()
            if selected_id:
                self.edit_task_dialog(selected_id[0])

    def delete_task_dialog(self):
        task_data = self.db.get_tasks(self.current_aim_id)
        if not task_data:
            QMessageBox.information(self.window, 'Нет задач', 'Нет задач для удаления')
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для удаления', 'Выберите задачу/задачи для удаления:', self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_task_ids()
            if selected_ids:
                self.delete_task(selected_ids)

    def on_aim_tasks_clicked(self, item):
        task_id = item.data(100)
        task_data = self.db.get_task(task_id)
        if task_data is None:
            QMessageBox.information(self.window, 'Ошибка', 'Произошла ошибка при получении данных о задаче.')
            return

        task_id, _, task_name, task_description, task_date_to, task_is_done, task_created_at, task_updated_at = task_data
        task_window = TaskInfo(task_name, task_description, task_date_to, task_is_done, task_created_at, task_updated_at, self.window)
        task_window.exec()
        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

    def on_combobox_tasks_filter_changed(self, text):
        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

    def on_task_checked(self, item):
        task_id = item.data(100)
        if task_id is None:
            return

        task = self.db.get_task(task_id)
        tasks_data = self.db.get_tasks(self.current_aim_id)
        if task is None:
            return

        task_id, _, task_name, task_description, task_date_to, task_is_done, _, _ = task
        new_state = 1 if item.checkState() == Qt.Checked else 0
        if new_state == task_is_done:
            return

        if not check_before_tasks_is_done(tasks_data, task_id) and new_state == 1:
            self.listWidget_tasks_aims.blockSignals(True)
            try:
                item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
            finally:
                self.listWidget_tasks_aims.blockSignals(False)
            QMessageBox.warning(self.window, "Ошибка", "Нельзя отметить задачу выполненной, пока не выполнены предыдущие.")
            return

        elif new_state == 0:
            if not check_after_tasks_not_done(tasks_data, task_id):
                self.listWidget_tasks_aims.blockSignals(True)
                try:
                    item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
                finally:
                    self.listWidget_tasks_aims.blockSignals(False)
                QMessageBox.warning(self.window, "Нельзя отменить выполнение", "Сначала отмените выполнение всех последующих задач.")
                return

            reply = QMessageBox.question(
                self.window, 'Отмена выполнения задачи',
                'Вы уверены, что хотите отменить выполнение этой задачи?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply != QMessageBox.Yes:
                self.listWidget_tasks_aims.blockSignals(True)
                try:
                    item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
                finally:
                    self.listWidget_tasks_aims.blockSignals(False)
                return

        self.db.edit_task(task_id, task_name, task_description, task_date_to, new_state)

        was_blocked = self.listWidget_tasks_aims.signalsBlocked()
        self.listWidget_tasks_aims.blockSignals(True)
        try:
            if new_state == 1:
                item.setBackground(QColor("#C8E6C9"))
            elif is_overdue(task_date_to, new_state):
                item.setBackground(QColor("#FFCDD2"))
            else:
                item.setBackground(QColor("#BBDEFB"))
        finally:
            self.listWidget_tasks_aims.blockSignals(was_blocked)

        tasks = self.db.get_tasks(self.current_aim_id)
        all_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t[5] == 1)
        progress = 0 if all_tasks == 0 else round(completed_tasks * 100 / all_tasks)
        self.progressBar_aim.setValue(progress)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))
        self.goals_changed.emit()


class AddAimDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Добавить цель')
        self.setMinimumSize(350, 350)

        layout = QVBoxLayout()
        layout.addWidget(QLabel('Название: '))
        self.name_edit = QLineEdit()
        layout.addWidget(self.name_edit)

        self.label = QLabel('До какого числа и времени цель должна быть выполнена: ')
        self.label.setWordWrap(True)
        layout.addWidget(self.label)

        self.date_time_edit = QDateTimeEdit()
        self.date_time_edit.setCalendarPopup(True)
        self.date_time_edit.setDateTime(QDateTime.currentDateTime())
        self.date_time_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        layout.addWidget(self.date_time_edit)

        self.description_edit = QTextEdit()
        self.description_edit.setPlaceholderText("Необязательно - можно заполнить позже при редактировании")
        self.description_edit.setMinimumHeight(90)
        layout.addWidget(self.description_edit)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
        self.setLayout(layout)

    def accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Ошибка", "Введите название цели.")
            return
        super().accept()

    def get_data(self):
        description = self.description_edit.toPlainText().strip() or ''
        return self.name_edit.text().strip(), self.date_time_edit.text().strip(), description


class EditAimDialog(QDialog):
    def __init__(self, name: str, description: str, phrase: str, date_to, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Редактировать цель')
        self.setMinimumSize(400, 400)

        layout = QVBoxLayout()
        layout.addWidget(QLabel('Название: '))
        self.name_edit = QLineEdit(name)
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel('Описание цели: '))
        self.description_edit = QTextEdit()
        self.description_edit.setText(description)
        self.description_edit.setPlaceholderText("Необязательно - можно заполнить позже при редактировании")
        self.description_edit.setMinimumHeight(90)
        layout.addWidget(self.description_edit)

        layout.addWidget(QLabel('Мотивирующая фраза: '))
        self.phrase_edit = QLineEdit(phrase)
        layout.addWidget(self.phrase_edit)

        self.label = QLabel('До какого числа и времени цель должна быть выполнена: ')
        self.label.setWordWrap(True)
        layout.addWidget(self.label)

        self.date_time_edit = QDateTimeEdit()
        self.date_time_edit.setCalendarPopup(True)
        self.date_time_edit.setDisplayFormat("dd.MM.yyyy HH:mm")

        date = QDateTime.fromString(date_to, "yyyy-MM-dd HH:mm:ss")
        if not date.isValid():
            date = QDateTime.fromString(date_to, "dd.MM.yyyy HH:mm")
        self.date_time_edit.setDateTime(date)
        layout.addWidget(self.date_time_edit)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
        self.setLayout(layout)

    def accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Ошибка", "Введите название цели.")
            return
        super().accept()

    def get_data(self):
        return (
            self.name_edit.text().strip(),
            self.description_edit.toPlainText().strip(),
            self.phrase_edit.text().strip(),
            self.date_time_edit.text().strip(),
        )


class AddTaskDialog(QDialog):
    def __init__(self, deadline=None, parent=None, existing_reminders=None):
        super().__init__(parent)
        self.deadline = deadline
        self.window_parent = parent

        self.setWindowTitle('Добавить задачу')
        self.setMinimumSize(460, 560)

        layout = QVBoxLayout()
        layout.addWidget(QLabel('Название: '))
        self.name_edit = QLineEdit()
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel('Описание задачи: '))
        self.description_edit = QTextEdit()
        self.description_edit.setPlaceholderText("Необязательно - можно заполнить позже при редактировании")
        self.description_edit.setMinimumHeight(80)
        layout.addWidget(self.description_edit)

        self.label = QLabel('До какого числа и времени задача должна быть выполнена: ')
        self.label.setWordWrap(True)
        layout.addWidget(self.label)

        self.date_time_edit = QDateTimeEdit()
        self.date_time_edit.setCalendarPopup(True)
        self.date_time_edit.setDateTime(QDateTime.currentDateTime())
        self.date_time_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        layout.addWidget(self.date_time_edit)

        if deadline is not None:
            deadline_label = QLabel(f'Дедлайн цели: {deadline}')
            deadline_label.setStyleSheet("color: red; font-size: 13px; font-weight: bold;")
            layout.addWidget(deadline_label)

        self.reminders_editor = ReminderRulesEditor(self.date_time_edit, self)
        if existing_reminders:
            self.reminders_editor.set_rules(existing_reminders)
        layout.addWidget(self.reminders_editor)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
        self.setLayout(layout)

    def accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Ошибка", "Введите название задачи.")
            return

        if self.deadline is not None:
            deadline = QDateTime.fromString(self.deadline, "yyyy-MM-dd HH:mm:ss")
            if not deadline.isValid():
                deadline = QDateTime.fromString(self.deadline, "dd.MM.yyyy HH:mm")

            date = QDateTime.fromString(self.date_time_edit.text().strip(), "yyyy-MM-dd HH:mm:ss")
            if not date.isValid():
                date = QDateTime.fromString(self.date_time_edit.text().strip(), "dd.MM.yyyy HH:mm")

            if date > deadline:
                QMessageBox.warning(self.window_parent, 'Ошибка', 'Дедлайн задачи не может быть позже дедлайна цели.')
                return

        super().accept()

    def get_data(self):
        return (
            self.name_edit.text().strip(),
            self.description_edit.toPlainText().strip(),
            self.date_time_edit.text().strip(),
        )

    def get_reminders_rules(self):
        return self.reminders_editor.get_rules()


class AddTaskAimDialog(AddTaskDialog):
    def __init__(self, task_name: str, task_description: str, date_to,
                 deadline, parent_window=None, date_to_not_the_same=False, existing_reminders=None):
        super().__init__(deadline=deadline, parent=parent_window, existing_reminders=existing_reminders)

        self.date_to = date_to
        self.check_date = date_to_not_the_same
        self.setWindowTitle('Редактирование задачи')

        self.name_edit.setText(task_name)
        self.description_edit.setText(task_description)

        date = QDateTime.fromString(date_to, "yyyy-MM-dd HH:mm:ss")
        if not date.isValid():
            date = QDateTime.fromString(date_to, "dd.MM.yyyy HH:mm")
        self.date_time_edit.setDateTime(date)

    def accept(self):
        if self.check_date:
            date_prev = QDateTime.fromString(self.date_to, "yyyy-MM-dd HH:mm:ss")
            if not date_prev.isValid():
                date_prev = QDateTime.fromString(self.date_to, "dd.MM.yyyy HH:mm")

            new_date_to = QDateTime.fromString(self.date_time_edit.text().strip(), "yyyy-MM-dd HH:mm:ss")
            if not new_date_to.isValid():
                new_date_to = QDateTime.fromString(self.date_time_edit.text().strip(), "dd.MM.yyyy HH:mm")

            if date_prev == new_date_to:
                QMessageBox.warning(
                    self.window_parent, 'Ошибка',
                    'При копировании задачи у новой задачи не может быть то же время, как и у копируемой задачи!'
                )
                return

        super().accept()


class AimsDialog(QDialog):
    def __init__(self, aims_data, window_title: str, label_text: str, parent=None, is_only_one=False):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.resize(400, 300)

        layout = QVBoxLayout()
        layout.addWidget(QLabel(label_text))

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_widget.setSelectionMode(
            QListWidget.SelectionMode.SingleSelection if is_only_one else QListWidget.SelectionMode.MultiSelection
        )

        for aim_data in aims_data:
            aim_id, name, *_ = aim_data
            self.list_widget.addItem(name)
            self.list_widget.item(self.list_widget.count() - 1).setData(100, aim_id)

        layout.addWidget(self.list_widget)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        self.setLayout(layout)

    def get_selected_aim_ids(self):
        return [item.data(100) for item in self.list_widget.selectedItems()]


class TasksDialog(QDialog):
    def __init__(self, tasks_data, window_title: str, label_text: str, parent=None, is_only_one=False):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.resize(400, 300)

        layout = QVBoxLayout()
        layout.addWidget(QLabel(label_text))

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_widget.setSelectionMode(
            QListWidget.SelectionMode.SingleSelection if is_only_one else QListWidget.SelectionMode.MultiSelection
        )

        for task_data in tasks_data:
            task_id, _, name, *_ = task_data
            self.list_widget.addItem(name)
            self.list_widget.item(self.list_widget.count() - 1).setData(100, task_id)

        layout.addWidget(self.list_widget)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        self.setLayout(layout)

    def get_selected_task_ids(self):
        return [item.data(100) for item in self.list_widget.selectedItems()]


class TaskInfo(QDialog):
    def __init__(self, task_name: str, task_description: str, task_date_to, is_done: bool, created_at, updated_at, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Информация о задаче')
        self.setMinimumSize(470, 470)

        layout = QVBoxLayout()
        layout.addWidget(QLabel(f'Название задачи: {task_name}'))

        label_description = QLabel(f'Описание задачи: {task_description}')
        label_description.setWordWrap(True)
        layout.addWidget(label_description)

        layout.addWidget(QLabel(f'Дедлайн выполнения задачи: {task_date_to}'))

        color = 'green' if is_done else 'red'
        status_text = 'Выполнена' if is_done else 'Не выполнена'
        label_is_done = QLabel(f'Статус задачи: {status_text}')
        label_is_done.setStyleSheet(f"color: {color};")
        layout.addWidget(label_is_done)

        layout.addWidget(QLabel(f'Задача была создана: {created_at}'))
        layout.addWidget(QLabel(f'Задача была обновлена: {updated_at}'))

        btn_close = QPushButton('Закрыть')
        btn_close.clicked.connect(self.close)
        layout.addWidget(btn_close)
        self.setLayout(layout)


class ReminderRulesEditor(QGroupBox):
    def __init__(self, deadline_edit: QDateTimeEdit, parent=None):
        super().__init__("Напоминания", parent)
        self.deadline_edit = deadline_edit
        self._rules = []

        layout = QVBoxLayout(self)

        mode_row = QHBoxLayout()
        self.radio_default = QRadioButton("По умолчанию")
        self.radio_custom = QRadioButton("Свои напоминания")
        self.radio_default.setChecked(True)

        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.radio_default)
        self.mode_group.addButton(self.radio_custom)

        mode_row.addWidget(self.radio_default)
        mode_row.addWidget(self.radio_custom)
        layout.addLayout(mode_row)

        self.rules_list = QListWidget()
        self.rules_list.setMaximumHeight(120)
        layout.addWidget(self.rules_list)

        offset_row = QHBoxLayout()
        offset_row.addWidget(QLabel("За:"))
        self.spin_offset = QSpinBox()
        self.spin_offset.setRange(1, 365 * 24 * 60)
        self.spin_offset.setValue(24)
        offset_row.addWidget(self.spin_offset)

        self.combo_unit = QComboBox()
        self.combo_unit.addItems(["минут", "часов", "дней"])
        self.combo_unit.setCurrentText("часов")
        offset_row.addWidget(self.combo_unit)

        self.btn_add_offset = QPushButton("+ За срок")
        self.btn_add_offset.clicked.connect(self._add_offset_rule)
        offset_row.addWidget(self.btn_add_offset)
        layout.addLayout(offset_row)

        exact_row = QHBoxLayout()
        exact_row.addWidget(QLabel("В время:"))
        self.exact_dt_edit = QDateTimeEdit()
        self.exact_dt_edit.setCalendarPopup(True)
        self.exact_dt_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.exact_dt_edit.setDateTime(QDateTime.currentDateTime())
        exact_row.addWidget(self.exact_dt_edit)

        self.btn_add_exact = QPushButton("+ В время")
        self.btn_add_exact.clicked.connect(self._add_exact_rule)
        exact_row.addWidget(self.btn_add_exact)
        layout.addLayout(exact_row)

        remove_row = QHBoxLayout()
        self.btn_remove = QPushButton("Удалить выбранное")
        self.btn_remove.clicked.connect(self._remove_selected_rule)
        remove_row.addWidget(self.btn_remove)
        remove_row.addStretch()
        layout.addLayout(remove_row)

        self.radio_default.toggled.connect(self._sync_enabled_state)
        self._sync_enabled_state()

    def _sync_enabled_state(self):
        is_custom = self.radio_custom.isChecked()
        for w in (
            self.rules_list, self.spin_offset, self.combo_unit,
            self.btn_add_offset, self.exact_dt_edit, self.btn_add_exact, self.btn_remove
        ):
            w.setEnabled(is_custom)

    def _format_rule(self, rule: dict) -> str:
        if rule["mode"] == "offset":
            mins = int(rule["before_minutes"])
            if mins % 1440 == 0:
                return f"За {mins // 1440} дн. до дедлайна"
            if mins % 60 == 0:
                return f"За {mins // 60} ч. до дедлайна"
            return f"За {mins} мин. до дедлайна"
        return f"В {rule['trigger_at']}"

    def _rebuild_list(self):
        self.rules_list.clear()
        for rule in self._rules:
            self.rules_list.addItem(self._format_rule(rule))

    def set_rules(self, db_rows):
        self._rules = []
        for row in db_rows or []:
            _, mode, before_minutes, trigger_at, _ = row
            if mode == "offset" and before_minutes is not None:
                rule = {"mode": "offset", "before_minutes": int(before_minutes), "trigger_at": None}
                if rule not in self._rules:
                    self._rules.append(rule)
            elif mode == "exact" and trigger_at:
                rule = {"mode": "exact", "before_minutes": None, "trigger_at": trigger_at}
                if rule not in self._rules:
                    self._rules.append(rule)

        if self._rules:
            self.radio_custom.setChecked(True)
        else:
            self.radio_default.setChecked(True)
        self._rebuild_list()
        self._sync_enabled_state()

    def _add_offset_rule(self):
        val = self.spin_offset.value()
        unit = self.combo_unit.currentText()
        mult = {"минут": 1, "часов": 60, "дней": 1440}[unit]
        rule = {"mode": "offset", "before_minutes": val * mult, "trigger_at": None}
        if rule in self._rules:
            QMessageBox.information(self, "Дубликат", "Такое напоминание уже добавлено.")
            return
        self._rules.append(rule)
        self._rebuild_list()

    def _add_exact_rule(self):
        trig_str = self.exact_dt_edit.text().strip()
        try:
            trig_dt = parse_datetime(trig_str)
            deadline_dt = parse_datetime(self.deadline_edit.text().strip())
        except Exception:
            QMessageBox.warning(self, "Ошибка", "Некорректный формат даты или времени.")
            return

        if trig_dt > deadline_dt:
            QMessageBox.warning(self, "Ошибка", "Напоминание не может быть позже дедлайна задачи.")
            return

        rule = {"mode": "exact", "before_minutes": None, "trigger_at": trig_str}
        if rule in self._rules:
            QMessageBox.information(self, "Дубликат", "Такое напоминание уже добавлено.")
            return
        self._rules.append(rule)
        self._rebuild_list()

    def _remove_selected_rule(self):
        row = self.rules_list.currentRow()
        if row >= 0:
            self._rules.pop(row)
            self._rebuild_list()

    def get_rules(self):
        if self.radio_default.isChecked():
            return None
        return list(self._rules)


class ManageTaskRemindersDialog(QDialog):
    def __init__(self, task_name: str, deadline_str: str, existing_rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Напоминания: {task_name}")
        self.setMinimumWidth(430)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Дедлайн задачи: {deadline_str}"))

        self._dummy_deadline_edit = QDateTimeEdit()
        self._dummy_deadline_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        dt = parse_datetime(deadline_str)
        self._dummy_deadline_edit.setDateTime(QDateTime(dt.year, dt.month, dt.day, dt.hour, dt.minute))

        self.editor = ReminderRulesEditor(self._dummy_deadline_edit, self)
        self.editor.set_rules(existing_rows)
        layout.addWidget(self.editor)

        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def get_rules(self):
        return self.editor.get_rules()