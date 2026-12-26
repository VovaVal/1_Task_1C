from PyQt5.QtCore import pyqtSignal, QObject, QDateTime, Qt
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import QStackedWidget, QWidget, QLineEdit, QComboBox, QPushButton, QDialog, QVBoxLayout, QLabel, \
    QDateTimeEdit, QDialogButtonBox, QMessageBox, QListWidget, QProgressBar, QMenu, QAction, QInputDialog, QTextEdit

from datetime import datetime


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
    sorted_tasks = sorted(
        tasks,
        key=lambda task: parse_datetime(task[4])
    )

    found_current_task = False

    for task in sorted_tasks:
        (task_id, aim_id, task_name, task_description,
         task_date_to, task_is_done, created_at, updated_at) = task

        if current_task_id == task_id:
            found_current_task = True
            break

        if not task_is_done:
            return False

    return found_current_task


def check_after_tasks_not_done(tasks, current_task_id: int):
    '''проверяет не выполнены ли последующие задачи'''
    sorted_tasks = sorted(
        tasks,
        key=lambda task: parse_datetime(task[4])
    )

    found_current_task = False
    for task in sorted_tasks:
        (task_id, aim_id, task_name, task_description,
         task_date_to, task_is_done, created_at, updated_at) = task

        if found_current_task and task_is_done:
            return False

        if current_task_id == task_id:
            found_current_task = True

    return found_current_task


def add_task_checks(tasks, current_task_date_to):
    '''проверяет нет ли у нового задания совпадения по времени с уже существующими задачами,
     а также не добавляет ли пользователь задачу в промежуток, где все задачи уже выполнены'''
    current_task_date_to = parse_datetime(current_task_date_to)

    sorted_tasks = sorted(
        tasks,
        key=lambda task: parse_datetime(task[4])
    )

    for task in sorted_tasks:
        (task_id, aim_id, task_name, task_description,
         task_date_to, task_is_done, created_at, updated_at) = task

        date_to = parse_datetime(task_date_to)

        if current_task_date_to == date_to:
            return False

        elif current_task_date_to < date_to and task_is_done:
            return False

    return True


def edit_task_check(tasks, current_task_id: int, new_date_to):
    current_task_date_to = parse_datetime(new_date_to)

    sorted_tasks = sorted(
        tasks,
        key=lambda task: parse_datetime(task[4])
    )

    found_current_task_id = False
    prev_date_to = next_date_to = None

    for task in sorted_tasks:
        (task_id, aim_id, task_name, task_description,
         task_date_to, task_is_done, created_at, updated_at) = task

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

    if prev_date_to is None:    # если вообще нет задач ещё
        return True

    elif next_date_to is None:   # если есть первая задача, но нет следующей после редактируемой задачи(она последняя)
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
        self.aim_list_page = self.aim_stacked.findChild(QWidget, 'page_1')    # первая страница в табе со списком целей
        self.aim_info_page = self.aim_stacked.findChild(QWidget, 'page_2')    # вторая страница с инфо и задачами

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
        self.listWidget_aims.itemClicked.connect(self.on_aim_clicked)  # при нажатии левой кнопкой мыши
        self.listWidget_aims.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.listWidget_aims.customContextMenuRequested.connect(self.show_aims_context_menu)  # при нажатии правой кнопкой мыши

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
        self.listWidget_tasks_aims.customContextMenuRequested.connect(self.show_tasks_context_menu)  # при нажатии правой кнопкой мыши

        self.comboBox_tasks_filter = aim_tab.findChild(QComboBox, 'comboBox_tasks_filter')
        self.comboBox_tasks_filter.currentTextChanged.connect(self.on_combobox_tasks_filter_changed)

        self.progressBar_aim = aim_tab.findChild(QProgressBar, 'progressBar_aim')

        self.load_aims()    # загружаем список целей на страницу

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
                    f"Цель с названием <{name}> уже существует.\n Всё равно создать?",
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

        aim_data = self.db.get_aim_data(aim_id)
        if aim_data is None:
            QMessageBox.warning(
                self.window, 'Ошибка при копированиии цели',
                'Произошла ошибка при копировании цели.\nДанной цели в базе данных нет!',
                QMessageBox.Ok, QMessageBox.Ok
            )
            return

        aim_id, name, description, phrase, date_to, status, created_at, updated_at = aim_data
        new_aim_id = self.db.add_aim(name + ' - копия', date_to, description, phrase)

        tasks_list = self.db.get_tasks(aim_id)
        for task in tasks_list:
            task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = task
            self.db.add_task(new_aim_id, name, description, date_to, False)

        self.load_aims()

        QMessageBox.information(
            self.window, 'Копия создана',
            'Копия цели была удачна создана!',
            QMessageBox.Ok, QMessageBox.Ok
        )

    def copy_aim_aim(self):
        aim_id = self.current_aim_id

        aim_data = self.db.get_aim_data(aim_id)
        if aim_data is None:
            QMessageBox.warning(
                self.window, 'Ошибка при копированиии цели',
                'Произошла ошибка при копировании цели.\nДанной цели в базе данных нет!',
                QMessageBox.Ok, QMessageBox.Ok
            )
            return

        aim_id, name, description, phrase, date_to, status, created_at, updated_at = aim_data
        new_aim_id = self.db.add_aim(name + ' - копия', date_to, description, phrase)

        tasks_list = self.db.get_tasks(aim_id)
        for task in tasks_list:
            task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = task
            self.db.add_task(new_aim_id, name, description, date_to, False)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

        QMessageBox.information(
            self.window, 'Копия создана',
            'Копия цели была удачна создана!',
            QMessageBox.Ok, QMessageBox.Ok
        )

    def copy_aim_dialog(self):
        aim_data = self.db.get_all_aim()

        if aim_data is None:
            QMessageBox.information(
                self.window, 'Нет целей', 'Произошла ошибка при получении цели'
            )
            return

        dialog = AimsDialog(aim_data, 'Копирование цели', 'Выберите цель для копирования(одну):',
                            self.window, True)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_aim_ids()

            if not selected_ids:
                return

            for aim_id in selected_ids:
                aim_id, name, description, phrase, date_to, status, created_at, updated_at = self.db.get_aim_data(
                    aim_id)

                new_aim_id = self.db.add_aim(name + ' - копия', date_to, description, phrase)

                tasks_list = self.db.get_tasks(aim_id)
                for task in tasks_list:
                    task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = task
                    self.db.add_task(new_aim_id, name, description, date_to, False)

        else:
            return

        self.load_aims()

        QMessageBox.information(
            self.window, 'Копия создана',
            'Копия цели была удачна создана!',
            QMessageBox.Ok, QMessageBox.Ok
        )

    def cancel_aim(self, items_list):
        '''функция отменяет цели'''
        reply = QMessageBox.question(
            self.window, "Отменить цель/цели",
            f"Вы уверены, что хотите отменить выполнение цель/цели?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        for item in items_list:
            aim_id = item.data(100)
            aim_id, name, description, phrase, date_to, status, created_at, updated_at = self.db.get_aim_data(aim_id)
            status = 'Отменена'

            self.db.edit_aim(aim_id, name, date_to, description, phrase, status)

        self.load_aims()

    def cancel_aim_dialog(self):
        aim_data = self.db.get_all_aim()

        if aim_data is None:
            QMessageBox.information(
                self.window, 'Нет целей', 'Нет целей для отмены'
            )
            return

        dialog = AimsDialog(aim_data, 'Отмена целей', 'Выберите цель/цели для отмены:', self.window)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_aim_ids()

            for aim_id in selected_ids:
                aim_id, name, description, phrase, date_to, status, created_at, updated_at = self.db.get_aim_data(aim_id)
                status = 'Отменена'

                self.db.edit_aim(aim_id, name, date_to, description, phrase, status)

        self.load_aims()

    def delete_aim(self, items_list):
        '''функция удаляет цели'''
        reply = QMessageBox.question(
            self.window, "Удалить цель/цели",
            f"Вы уверены, что хотите удалить цель/цели?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        for item in items_list:
            aim_id = item.data(100)
            self.db.delete_aim(aim_id)

        self.load_aims()

    def delete_aim_dialog(self):
        aim_data = self.db.get_all_aim()

        if aim_data is None:
            QMessageBox.information(
                self.window, 'Нет целей', 'Нет целей для удаления'
            )
            return

        dialog = AimsDialog(aim_data, 'Удаление целей', 'Выберите цель/цели для удаления:', self.window)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_aim_ids()

            for aim_id in selected_ids:
                self.db.delete_aim(aim_id)

        self.load_aims()

    def rename_aim(self, item):
        '''переименовывает название цели'''
        aim_id = item.data(100)

        aim_data = self.db.get_aim_data(aim_id)
        if aim_data is None:
            QMessageBox.warning(self.window, "Ошибка", "Цель не найдена.")
            return

        old_name = aim_data[1]

        new_name, ok = QInputDialog.getText(
            self.window, 'Переименовать цель',
            'Новое название: ', text=old_name
        )

        if not ok:
            return

        new_name = new_name.strip()

        if not new_name:
            QMessageBox.warning(self.window, "Ошибка", "Название не может быть пустым.")
            return

        elif new_name != old_name:
            if self.db.aim_exists(new_name, exclude_id=aim_id):
                reply = QMessageBox.question(
                    self.window, "Похожая цель",
                    f"Цель с названием <{new_name}> уже существует.\n Всё равно переименовать?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                )

                if reply != QMessageBox.Yes:
                    return

            aim_id_db, name, description, phrase, date_to, status, created_at, updated_at = aim_data
            self.db.edit_aim(aim_id, new_name, date_to,
                             description=description, phrase=phrase, status=status)

        self.load_aims()

    def load_aims(self):
        self.listWidget_aims.clear()

        status = self.comboBox_aim_status.currentText()
        match status:
            case 'Активные':
                status = 'Активна'
            case 'Завершенные':
                status = 'Завершена'
            case 'Просроченные':
                status = 'Просрочена'
            case 'Отмененные':
                status = 'Отменена'
            case 'Созданные':
                status = 'Создана'
            case _:
                status = 'Все'

        sort = self.comboBox_aim_sort.currentText()

        match sort:
            case 'По названию (А–Я)':
                sort = 'алфавит'
            case 'По сроку: ближние сначала':
                sort = 'дата_ближние'
            case 'По сроку: дальние сначала':
                sort = 'дата_дальние'

        search_line_text = self.search_aim.text().strip('\n').strip().lower()

        data = self.db.get_aims_list(status, sort, search_line_text)
        # if sort == 'дата_ближние':
        #     data = sorted(
        #         data,
        #         key=lambda task: parse_datetime(task[4])
        #     )
        # elif sort == 'дата_дальние':
        #     data = sorted(
        #         data,
        #         key=lambda task: parse_datetime(task[4]),
        #         reverse=True
        #     )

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

        context_menu.addAction(action_add)
        context_menu.addAction(action_copy)
        context_menu.addAction(action_cancel)
        context_menu.addAction(action_delete)
        context_menu.addAction(action_rename)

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
        action_copy = QAction('Копировать задачу', self.window)
        action_edit = QAction('Редактировать задачу', self.window)
        action_delete = QAction('Удалить задачу', self.window)

        context_menu.addAction(action_look_info)
        context_menu.addAction(action_add)
        context_menu.addAction(action_copy)
        context_menu.addAction(action_delete)
        context_menu.addAction(action_edit)

        selected = context_menu.exec(self.listWidget_tasks_aims.mapToGlobal(position))

        if selected == action_look_info:
            self.on_aim_tasks_clicked(item)
        elif selected == action_add:
            self.btn_add_task_clicked()
        elif selected == action_copy:
            self.copy_task(item.data(100))
        elif selected == action_delete:
            self.delete_task([item.data(100)])
        elif selected == action_edit:
            self.edit_task_dialog(item.data(100))

    def on_aim_clicked(self, item):
        aim_id = item.data(100)

        data = self.db.get_aim_data(aim_id)

        if data is None:
            QMessageBox.warning(self.window, 'Ошибка при открытии цели', '''Произошла ошибка при открытии цели.\n
             Такой цели не существует!''', QMessageBox.Ok)
        else:
            self.current_aim_id = aim_id
            self.update_aim_window_task(data)
            # aim_id, aim_name, aim_description, aim_phrase, date_to, status, created_at, updated_at = data
            #
            # self.label_aim.setText(aim_name)
            # self.label_description.setText(aim_description)
            # self.label_phrase.setText(aim_phrase)
            #
            # self.aim_stacked.setCurrentIndex(1)

    def btn_back_aim_clicked(self):
        self.load_aims()

    def delete_task(self, task_id_list: list):
        # task_data = self.db.get_task(task_id)

        # if task_data is None:
        #     return

        reply = QMessageBox.question(
            self.window, 'Удаление задач',
            'Удалить данную задачу?' if len(task_id_list) == 1 else 'Удалить данные задачи?', QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        for task_id in task_id_list:
            self.db.delete_task(task_id)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

    def copy_task(self, task_id: int):
        data = self.db.get_task(task_id)
        aim_data = self.db.get_aim_data(self.current_aim_id)

        if data is None or aim_data is None:
            QMessageBox.information(
                self.window, 'Ошибка при копировании задачи',
                'К сожалению, произошла ошибка при копировании задачи.\nЗадачи нет в базе данных.',
                QMessageBox.Ok, QMessageBox.Ok
            )

            return

        task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = data
        aim_id_, aim_name, aim_description, aim_phrase, deadline, aim_status, aim_created_at, aim_updated_at = aim_data
        dialog = AddTaskAimDialog(name, description, date_to, deadline,
                                  parent_window=self.window, date_to_not_the_same=True)
        dialog.name_edit.setText(f"{name} (копия)")

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name, new_description, new_date_to = dialog.get_data()

            if not add_task_checks(self.db.get_tasks(self.current_aim_id), new_date_to):
                QMessageBox.warning(
                    self.window, "Ошибка при копировании задачи",
                    f"Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    f"Также нельзя добавлять задачу между уже выполненными!",
                    QMessageBox.Ok
                )

                return

            self.db.add_task(self.current_aim_id, new_name.strip(), new_description.strip(), new_date_to, False)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

    def copy_task_dialog(self):
        task_data = self.db.get_tasks(self.current_aim_id)

        if task_data is None:
            QMessageBox.information(
                self.window, 'Нет задач', 'Нет задач для копирования'
            )
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для копирования',
                             'Выберите задачу для копирования:', parent=self.window, is_only_one=True)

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
            (task_id, aim_id2, task_name, task_description,
             task_date_to, task_is_done, created_at_task, updated_at_task) = el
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
                dialog = QMessageBox.information(
                    self.window, 'Цель выполнена', 'Цель достигнута. Отличная работа!'
                )

            status = 'Завершена'
        else:
            self.ui.aim_completed_label.setHidden(True)

            if status != 'Завершена':
                status = status
            else:
                status = 'Активна'

        self.db.edit_aim(aim_id, aim_name, date_to, description=aim_description, phrase=aim_phrase, status=status)

        self.aim_stacked.setCurrentIndex(1)

        self.goals_changed.emit()

    def btn_edit_aim_aim_clicked(self):
        data = self.db.get_aim_data(self.current_aim_id)

        if data is None:
            QMessageBox.warning(self.window, 'Ошибка при открытии редактирования',
                                '''Произошла ошибка при открытии редактирования цели.''',
                                QMessageBox.Ok)
            return

        else:
            aim_id, aim_name, aim_description, aim_phrase, date_to, status, created_at, updated_at = data

        dialog = EditAimDialog(aim_name, aim_description, aim_phrase, date_to, self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, description, phrase, deadline = dialog.get_data()

            if self.db.aim_exists(name, exclude_id=aim_id):
                reply = QMessageBox.question(
                    self.window, "Похожая цель",
                    f"Цель с названием <{name}> уже существует.\n Всё равно редактировать?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )
                if reply != QMessageBox.Yes:
                    return

            # проверяем нету ли задач, которые заканчиваются позже дедлайна цели
            aim_deadline = parse_datetime(deadline)
            flag_is_error = False

            for task in self.db.get_tasks(self.current_aim_id):
                (task_id, aim_id, task_name, task_description,
                 task_date_to, task_is_done, created_at, updated_at) = task

                task_deadline = parse_datetime(task_date_to)

                if aim_deadline < task_deadline:
                    flag_is_error = True

            if flag_is_error:
                QMessageBox.warning(
                    self.window,
                    "Ошибка",
                    "Дедлайн цели не может быть позже дедлайна задач!"
                )
                return

            self.db.edit_aim(aim_id, name, deadline, description=description, phrase=phrase, status=status)

            data = self.db.get_aim_data(aim_id)
            self.update_aim_window_task(data)

            self.goals_changed.emit()

    def btn_cancel_aim_aim_clicked(self):
        aim_id, name, description, phrase, date_to, status, created_at, updated_at =\
            self.db.get_aim_data(self.current_aim_id)

        reply = QMessageBox.question(
            self.window, 'Отменить цель',
            f'Вы уверены, что хотите отменить выполнение цели: {name}?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        self.db.edit_aim(self.current_aim_id, name, date_to, description=description, phrase=phrase, status='Отменена')

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

        self.goals_changed.emit()

    def btn_delete_aim_aim_clicked(self):
        aim_id, name, description, phrase, date_to, status, created_at, updated_at = \
            self.db.get_aim_data(self.current_aim_id)

        reply = QMessageBox.question(
            self.window, 'Удалить цель',
            f'Вы уверены, что хотите удалить цель: {name}?',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply != QMessageBox.Yes:
            return

        self.db.delete_aim(self.current_aim_id)

        self.load_aims()
        self.goals_changed.emit()

    def btn_add_task_clicked(self):
        aim_data = self.db.get_aim_data(self.current_aim_id)

        if aim_data is None:
            QMessageBox.information(
                self.window, 'Ошибка при добавлении задачи',
                'К сожалению, произошла ошибка при добавлении задачи.\nЦели нет в базе данных.',
                QMessageBox.Ok, QMessageBox.Ok
            )
            return

        aim_id, aim_name, aim_description, aim_phrase, deadline, aim_status, aim_created_at, aim_updated_at = aim_data
        dialog = AddTaskDialog(deadline=deadline, parent=self.window)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, description, deadline = dialog.get_data()

            if not add_task_checks(self.db.get_tasks(self.current_aim_id), deadline):
                QMessageBox.warning(
                    self.window, "Ошибка при добавлении задачи",
                    f"Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    f"Также нельзя добавлять задачу между уже выполненными!",
                    QMessageBox.Ok
                )

                return

            self.db.add_task(self.current_aim_id, name, description, deadline, False)

            if aim_status == 'Создана':
                self.db.edit_aim(aim_id, aim_name, deadline, status='Активна')

            data = self.db.get_aim_data(self.current_aim_id)
            self.update_aim_window_task(data)

            self.goals_changed.emit()

    def edit_task_dialog(self, task_id: int):
        data = self.db.get_task(task_id)
        aim_data = self.db.get_aim_data(self.current_aim_id)

        if data is None or aim_data is None:
            QMessageBox.information(
                self.window, 'Ошибка при редактировании задачи',
                'К сожалению, произошла ошибка при редактировании задачи.\nЗадачи нет в базе данных.',
                QMessageBox.Ok, QMessageBox.Ok
            )

            return

        task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = data
        aim_id_, aim_name, aim_description, aim_phrase, deadline, aim_status, aim_created_at, aim_updated_at = aim_data
        dialog = AddTaskAimDialog(name, description, date_to, deadline, parent_window=self.window)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name, new_description, new_date_to = dialog.get_data()

            if not edit_task_check(self.db.get_tasks(self.current_aim_id), task_id, new_date_to):
                QMessageBox.warning(
                    self.window, "Ошибка при редактировании задачи",
                    f"Нельзя добавлять задачу с тем же временем, как и у существующей.\n"
                    f"Также нельзя добавлять задачу между уже выполненными!",
                    QMessageBox.Ok
                )

                return

            self.db.edit_task(task_id, new_name.strip(), new_description.strip(), new_date_to, is_done)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))

    def edit_task_dialog_window(self):
        task_data = self.db.get_tasks(self.current_aim_id)

        if task_data is None:
            QMessageBox.information(
                self.window, 'Нет задач', 'Нет задач для редактирования'
            )
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для редактирования',
                             'Выберите задачу для редактирования:', parent=self.window, is_only_one=True)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_id = dialog.get_selected_task_ids()

            if selected_id:
                self.edit_task_dialog(selected_id[0])

    def delete_task_dialog(self):
        task_data = self.db.get_tasks(self.current_aim_id)

        if task_data is None:
            QMessageBox.information(
                self.window, 'Нет задач', 'Нет задач для удаления'
            )
            return

        dialog = TasksDialog(task_data, 'Выбор задачи для удаления',
                             'Выберите задачу/задачи для удаления:', parent=self.window)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected_ids = dialog.get_selected_task_ids()

            if selected_ids:
                self.delete_task(selected_ids)

    def on_aim_tasks_clicked(self, item):
        task_id = item.data(100)
        task_data = self.db.get_task(task_id)

        if task_data is None:
            QMessageBox.information(
                self.window, 'Ошибка',
                'Произошла ошибка при получении данных о задаче.',
                QMessageBox.Ok, QMessageBox.Ok
            )

            return

        (task_id, aim_id, task_name, task_description, task_date_to, task_is_done,
         task_created_at, task_updated_at) = task_data

        task_window = TaskInfo(task_name, task_description, task_date_to, task_is_done,
                               task_created_at, task_updated_at, parent=self.window)

        if task_window.exec() == QDialog.DialogCode.Accepted:
            ...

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

        (task_id, aim_id, task_name, task_description,
         task_date_to, task_is_done, created_at, updated_at) = task

        new_state = 1 if item.checkState() == Qt.Checked else 0

        if new_state == task_is_done:
            return

        if not check_before_tasks_is_done(tasks_data, task_id) and new_state == 1:
            # если пользователь хочет поставить сделано в чек бокс
            self.listWidget_tasks_aims.blockSignals(True)
            try:
                item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
            finally:
                self.listWidget_tasks_aims.blockSignals(False)

            QMessageBox.warning(
                        self.window, "Ошибка",
                        "Нельзя отметить задачу выполненной, пока не выполнены предыдущие.",
                        QMessageBox.Ok
                    )

            return

        elif new_state == 0:    # если пользователь хочет поставить отмену в чек бокс
            if not check_after_tasks_not_done(tasks_data, task_id):
                self.listWidget_tasks_aims.blockSignals(True)
                try:
                    item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
                finally:
                    self.listWidget_tasks_aims.blockSignals(False)

                QMessageBox.warning(
                    self.window,
                    "Нельзя отменить выполнение",
                    "Сначала отмените выполнение всех последующих задач."
                )

                return

            reply = QMessageBox.question(
                self.window, 'Отмена выполнения задачи',
                'Вы уверены, что хотите отменить выполнение этой задачи?',
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if reply != QMessageBox.Yes:
                self.listWidget_tasks_aims.blockSignals(True)
                try:
                    item.setCheckState(Qt.Checked if task_is_done == 1 else Qt.Unchecked)
                finally:
                    self.listWidget_tasks_aims.blockSignals(False)

                return

        self.db.edit_task(
            task_id,
            task_name,
            task_description,
            task_date_to,
            new_state
        )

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
        completed_tasks = sum(1 for task in tasks if task[5] == 1)

        progress = 0 if all_tasks == 0 else round(completed_tasks * 100 / all_tasks)

        self.progressBar_aim.setValue(progress)

        self.update_aim_window_task(self.db.get_aim_data(self.current_aim_id))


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

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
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

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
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
        return (self.name_edit.text().strip(), self.description_edit.toPlainText().strip(),
                self.phrase_edit.text().strip(), self.date_time_edit.text().strip())


class AddTaskDialog(QDialog):
    def __init__(self, deadline=None, parent=None):
        super().__init__(parent)

        self.deadline = deadline
        self.window_parent = parent

        self.setWindowTitle('Добавить задачу')
        self.setMinimumSize(450, 450)

        layout = QVBoxLayout()

        layout.addWidget(QLabel('Название: '))
        self.name_edit = QLineEdit()
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel('Описание задачи: '))
        self.description_edit = QTextEdit()
        self.description_edit.setPlaceholderText("Необязательно - можно заполнить позже при редактировании")
        self.description_edit.setMinimumHeight(90)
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
            deadline_label.setStyleSheet("color: red; font-size: 32px;")
            layout.addWidget(deadline_label)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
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
                QMessageBox.warning(
                    self.window_parent, 'Ошибка',
                    'Дедлайн задачи не может быть позже дедлайна цели.',
                    QMessageBox.Ok, QMessageBox.Ok
                )

                return

        super().accept()

    def get_data(self):
        return (self.name_edit.text().strip(), self.description_edit.toPlainText().strip(),
                self.date_time_edit.text().strip())


class AddTaskAimDialog(AddTaskDialog):
    def __init__(self, task_name: str, task_description: str, date_to,
                 deadline, parent_window=None, date_to_not_the_same=False):
        super().__init__(deadline=deadline, parent=parent_window)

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
                    'При копировании задачи, у новой задачи не может быть то же время, как и у копируемой задачи!',
                    QMessageBox.Ok, QMessageBox.Ok
                )

                return

        super().accept()


class AimsDialog(QDialog):
    def __init__(self, aims_data, window_title: str, label_text: str, parent=None, is_only_one=False):
        super().__init__(parent)

        self.setWindowTitle(window_title)
        self.resize(400, 300)
        self.setMinimumWidth(400)
        self.setMinimumHeight(300)

        layout = QVBoxLayout()
        layout.addWidget(QLabel(label_text))

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if is_only_one:
            self.list_widget.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        else:
            self.list_widget.setSelectionMode(QListWidget.SelectionMode.MultiSelection)

        for aim_data in aims_data:
            aim_id, name, description, phrase, date_to, status, created_at, updated_at = aim_data
            item = self.list_widget.addItem(name)
            self.list_widget.item(self.list_widget.count() - 1).setData(100, aim_id)

        layout.addWidget(self.list_widget)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setLayout(layout)

    def get_selected_aim_ids(self):
        """Возвращает список ID выбранных модулей"""
        selected_items = self.list_widget.selectedItems()
        return [item.data(100) for item in selected_items]


class TasksDialog(QDialog):
    def __init__(self, tasks_data, window_title: str, label_text: str, parent=None, is_only_one=False):
        super().__init__(parent)

        self.setWindowTitle(window_title)
        self.resize(400, 300)
        self.setMinimumWidth(400)
        self.setMinimumHeight(300)

        layout = QVBoxLayout()
        layout.addWidget(QLabel(label_text))

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if is_only_one:
            self.list_widget.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        else:
            self.list_widget.setSelectionMode(QListWidget.SelectionMode.MultiSelection)

        for task_data in tasks_data:
            task_id, aim_id, name, description, date_to, is_done, created_at, updated_at = task_data
            item = self.list_widget.addItem(name)
            self.list_widget.item(self.list_widget.count() - 1).setData(100, task_id)

        layout.addWidget(self.list_widget)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setLayout(layout)

    def get_selected_task_ids(self):
        """Возвращает список ID выбранных модулей"""
        selected_items = self.list_widget.selectedItems()
        return [item.data(100) for item in selected_items]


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

        if is_done:
            color = 'green'
        else:
            color = 'red'

        label_is_done = QLabel(f'Статус задачи: {'Выполнена' if is_done else 'Не выполнена'}')
        label_is_done.setStyleSheet(f"color: {color};")
        layout.addWidget(label_is_done)

        layout.addWidget(QLabel(f'Задача была создана: {created_at}'))
        layout.addWidget(QLabel(f'Задача была обновлена: {updated_at}'))

        btn_close = QPushButton('Закрыть')
        layout.addWidget(btn_close)
        btn_close.clicked.connect(self.close_window)

        self.setLayout(layout)

    def close_window(self):
        self.close()