from PyQt5.QtCore import Qt
from PyQt5.QtGui import QBrush, QColor, QFont
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from src.database import parse_datetime


class StatisticsWindow:
    def __init__(self, parent_window, db, ui):
        self.window = parent_window
        self.db = db
        self.ui = ui

        self._aim_id_by_combo_index = []
        self.build_ui()
        self.refresh()

    def build_ui(self):
        tab = self.ui.statistics_tab
        layout = tab.layout()
        if layout is None:
            layout = QVBoxLayout(tab)
            layout.setContentsMargins(12, 12, 12, 12)
            layout.setSpacing(10)

        title_label = QLabel('Отчёт «Динамика достижения целей»')
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)

        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Цель (только активные):"))

        self.combo_aim_filter = QComboBox()
        self.combo_aim_filter.setMinimumWidth(320)
        self.combo_aim_filter.currentIndexChanged.connect(self._render_report)
        filter_layout.addWidget(self.combo_aim_filter)

        self.btn_refresh_stats = QPushButton("Обновить")
        self.btn_refresh_stats.clicked.connect(self.refresh)
        filter_layout.addWidget(self.btn_refresh_stats)

        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # Дерево с группировкой по целям
        self.tree_report = QTreeWidget()
        self.tree_report.setColumnCount(3)
        self.tree_report.setHeaderLabels(["Цель / Этап (задача)", "Срок выполнения", "Прогресс / Статус"])
        self.tree_report.setAlternatingRowColors(True)
        self.tree_report.setRootIsDecorated(True)
        self.tree_report.setSelectionMode(QTreeWidget.SingleSelection)
        self.tree_report.setColumnWidth(0, 460)
        self.tree_report.setColumnWidth(1, 170)
        self.tree_report.setColumnWidth(2, 160)
        layout.addWidget(self.tree_report)

        legend_label = QLabel(
            "Индикация: серый зачёркнутый — выполнено | "
            "жирный — текущий этап | обычный — будущие этапы"
        )
        legend_label.setStyleSheet("color: #555555; font-size: 11pt;")
        layout.addWidget(legend_label)

        if hasattr(self.ui, "tabWidget"):
            self.ui.tabWidget.currentChanged.connect(self.on_tab_changed)

    def on_tab_changed(self, index):
        if hasattr(self.ui, "tabWidget") and self.ui.tabWidget.widget(index) is self.ui.statistics_tab:
            self.refresh()

    def _format_deadline(self, value):
        try:
            return parse_datetime(value).strftime("%d.%m.%Y %H:%M")

        except Exception:
            return str(value or "")

    def calc_progress(self, tasks):
        total = len(tasks)
        if total == 0:
            return 0, 0, 0

        done = sum(1 for t in tasks if int(t[5]) == 1)
        progress = round(done * 100 / total)
        return progress, done, total

    def refresh(self):
        current_selected_aim_id = self.get_selected_aim_id()

        all_aims = self.db.get_all_aim() or []
        active_aims = [aim for aim in all_aims if aim[5] == "Активна"]

        self.combo_aim_filter.blockSignals(True)

        try:
            self.combo_aim_filter.clear()
            self._aim_id_by_combo_index = [None]
            self.combo_aim_filter.addItem("Все активные цели")

            selected_index = 0
            for aim in active_aims:
                aim_id, name = aim[0], aim[1]
                self.combo_aim_filter.addItem(f"{name} (до {self._format_deadline(aim[4])})")
                self._aim_id_by_combo_index.append(aim_id)
                if aim_id == current_selected_aim_id:
                    selected_index = len(self._aim_id_by_combo_index) - 1

            self.combo_aim_filter.setCurrentIndex(selected_index)

        finally:
            self.combo_aim_filter.blockSignals(False)

        self._render_report()

    def get_selected_aim_id(self):
        idx = self.combo_aim_filter.currentIndex() if hasattr(self, "combo_aim_filter") else 0

        if 0 <= idx < len(self._aim_id_by_combo_index):
            return self._aim_id_by_combo_index[idx]
        return None

    def _render_report(self):
        self.tree_report.clear()

        all_aims = self.db.get_all_aim() or []
        active_aims = [aim for aim in all_aims if aim[5] == "Активна"]

        selected_aim_id = self.get_selected_aim_id()
        if selected_aim_id is not None:
            active_aims = [aim for aim in active_aims if aim[0] == selected_aim_id]

        if not active_aims:
            empty_item = QTreeWidgetItem(["Нет активных целей для отображения", "", ""])
            self.tree_report.addTopLevelItem(empty_item)
            return

        goal_font = QFont()
        goal_font.setBold(True)

        done_font = QFont()
        done_font.setStrikeOut(True)
        done_color = QBrush(QColor("#7A7A7A"))

        current_font = QFont()
        current_font.setBold(True)
        current_color = QBrush(QColor("#111111"))

        future_font = QFont()
        future_color = QBrush(QColor("#333333"))

        for aim in active_aims:
            aim_id, aim_name, _, _, aim_deadline, aim_status, _, _ = aim
            tasks = self.db.get_tasks(aim_id) or []
            tasks_sorted = sorted(tasks, key=lambda t: parse_datetime(t[4]))

            progress, done_count, total_count = self.calc_progress(tasks_sorted)

            aim_item = QTreeWidgetItem([
                aim_name,
                self._format_deadline(aim_deadline),
                f"{progress}% ({done_count}/{total_count})",
            ])

            for col in range(3):
                aim_item.setFont(col, goal_font)
                aim_item.setData(col, Qt.UserRole, aim_id)

            if not tasks_sorted:
                no_tasks_item = QTreeWidgetItem(["Этапы не добавлены", "—", "—"])
                no_tasks_item.setForeground(0, done_color)
                aim_item.addChild(no_tasks_item)

            else:
                current_task_assigned = False
                for task in tasks_sorted:
                    _, _, task_name, _, task_deadline, is_done, _, _ = task
                    is_done_int = int(is_done) == 1

                    if is_done_int:
                        status_text = "Выполнено"
                        font = done_font
                        color = done_color

                    elif not current_task_assigned:
                        status_text = "Текущий этап"
                        font = current_font
                        color = current_color
                        current_task_assigned = True

                    else:
                        status_text = "Запланировано"
                        font = future_font
                        color = future_color

                    task_item = QTreeWidgetItem([
                        task_name,
                        self._format_deadline(task_deadline),
                        status_text,
                    ])

                    for col in range(3):
                        task_item.setFont(col, font)
                        task_item.setForeground(col, color)

                    aim_item.addChild(task_item)

            self.tree_report.addTopLevelItem(aim_item)
            aim_item.setExpanded(True)