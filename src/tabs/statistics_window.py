from PyQt5.QtCore import Qt, QRectF, QObject, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget, QAbstractItemView, QScrollArea, QSizePolicy)

from src.database import parse_datetime


class StatisticsWindow(QObject):
    open_aim_requested = pyqtSignal(int)

    def __init__(self, parent_window, db, ui):
        super().__init__(parent_window)

        self.window = parent_window
        self.db = db
        self.ui = ui

        self._aim_id_by_combo_index = []
        self.build_ui()
        self.refresh()

    def build_ui(self):
        tab = self.ui.statistics_tab
        outer_layout = tab.layout()
        if outer_layout is None:
            outer_layout = QVBoxLayout(tab)
            outer_layout.setContentsMargins(0, 0, 0, 0)
            outer_layout.setSpacing(0)

        scroll_area = QScrollArea(tab)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.NoFrame)

        content_widget = QWidget()
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        scroll_area.setWidget(content_widget)
        outer_layout.addWidget(scroll_area)

        title_label = QLabel('Отчёт «Динамика достижения целей»')
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)

        charts_layout = QHBoxLayout()
        donuts_layout = QHBoxLayout()
        self.bar_chart_aim = ProgressBarChartWidget()
        self.donut_chart_aim = StatusDonutChartWidget()
        self.donut_chart_tasks = StatusDonutChartWidget(show_cancel=False)

        charts_layout.addWidget(self.bar_chart_aim, stretch=2)
        donuts_layout.addWidget(self.donut_chart_aim, stretch=2)
        donuts_layout.addWidget(self.donut_chart_tasks, stretch=2)

        layout.addLayout(charts_layout)
        layout.addLayout(donuts_layout)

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

        self.tree_report = QTreeWidget()
        self.tree_report.itemDoubleClicked.connect(self._on_tree_item_activated)
        self.tree_report.setFocusPolicy(Qt.NoFocus)
        self.tree_report.setMinimumHeight(260)
        self.tree_report.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.tree_report.setSelectionMode(QAbstractItemView.NoSelection)
        self.tree_report.currentItemChanged.connect(
            lambda cur, prev: self.tree_report.setCurrentItem(None) if cur is not None else None
        )
        self.tree_report.setColumnCount(3)
        self.tree_report.setHeaderLabels(["Цель / Этап (задача)", "Срок выполнения", "Прогресс / Статус"])
        self.tree_report.setAlternatingRowColors(True)
        self.tree_report.setRootIsDecorated(True)
        self.tree_report.setColumnWidth(0, 460)
        self.tree_report.setColumnWidth(1, 170)
        self.tree_report.setColumnWidth(2, 160)
        layout.addWidget(self.tree_report, stretch=1)

        legend_label = QLabel(
            "Индикация: серый зачёркнутый - выполнено | "
            "жирный - текущий этап | обычный - будущие этапы"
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

    def _on_tree_item_activated(self, item, column):
        if item is None:
            return
        aim_id = item.data(0, Qt.UserRole)
        if aim_id is not None:
            self.open_aim_requested.emit(int(aim_id))

    def calc_progress(self, tasks):
        total = len(tasks)
        if total == 0:
            return 0, 0, 0

        done = sum(1 for t in tasks if int(t[5]) == 1)
        progress = round(done * 100 / total)
        return progress, done, total

    def _fetch_aims_and_tasks(self):
        all_aims = self.db.get_all_aim() or []
        aims_with_tasks = []
        status_counts = {"Создана": 0, "Активна": 0, "Завершена": 0, "Отменена": 0}

        for aim in all_aims:
            aim_id = aim[0]
            status = aim[5]

            if status in status_counts:
                status_counts[status] += 1

            tasks = self.db.get_tasks(aim_id) or []
            tasks_sorted = sorted(tasks, key=lambda t: parse_datetime(t[4]))
            aims_with_tasks.append((aim, tasks_sorted))

        return all_aims, aims_with_tasks, status_counts

    def _fetch_tasks(self):
        all_tasks = self.db.get_all_tasks() or []
        status_count = {'Активна': 0, 'Завершена': 0}

        for task in all_tasks:
            task_status = task[5]

            if task_status:
                status_count['Завершена'] += 1

            else:
                status_count['Активна'] += 1

        return status_count

    def refresh(self):
        current_selected_aim_id = self.get_selected_aim_id()

        _, aims_with_tasks, status_counts = self._fetch_aims_and_tasks()
        active_entries = [
            (aim, tasks) for aim, tasks in aims_with_tasks if aim[5] == "Активна"
        ]

        self.donut_chart_aim.set_counts(status_counts)
        self.donut_chart_tasks.set_counts(self._fetch_tasks())

        self.combo_aim_filter.blockSignals(True)
        try:
            self.combo_aim_filter.clear()
            self._aim_id_by_combo_index = [None]
            self.combo_aim_filter.addItem("Все активные цели")

            selected_index = 0
            for aim, _ in active_entries:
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

        _, aims_with_tasks, _ = self._fetch_aims_and_tasks()
        active_entries = [
            (aim, tasks) for aim, tasks in aims_with_tasks if aim[5] == "Активна"
        ]
        selected_aim_id = self.get_selected_aim_id()

        bar_items = []
        for aim, tasks in active_entries:
            progress, _, _ = self.calc_progress(tasks)
            bar_items.append((aim[1], progress, aim[0] == selected_aim_id))
        self.bar_chart_aim.set_data(bar_items)

        if selected_aim_id is not None:
            active_entries = [(aim, tasks) for aim, tasks in active_entries if aim[0] == selected_aim_id]

        if not active_entries:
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

        for aim, tasks_sorted in active_entries:
            aim_id, aim_name, _, _, aim_deadline, _, _, _ = aim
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
                        task_item.setData(col, Qt.UserRole, aim_id)
                        task_item.setData(col, Qt.UserRole + 1, task[0])

                    aim_item.addChild(task_item)

            self.tree_report.addTopLevelItem(aim_item)
            aim_item.setExpanded(True)


class ProgressBarChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.items = []
        self.setMinimumHeight(180)

    def set_data(self, items):
        self.items = items or []
        dynamic_h = max(180, 44 + len(self.items) * 34)

        self.setMinimumHeight(dynamic_h)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect().adjusted(12, 10, -12, -10)
        painter.setPen(QPen(QColor("#CED4DA"), 1))
        painter.setBrush(QBrush(QColor("#FAFAFA")))
        painter.drawRoundedRect(rect, 8, 8)

        title_font = QFont()
        title_font.setBold(True)
        title_font.setPointSize(10)
        painter.setFont(title_font)
        painter.setPen(QColor("#212529"))
        painter.drawText(rect.left() + 14, rect.top() + 22, "Прогресс активных целей (%)")

        if not self.items:
            painter.setPen(QColor("#6C757D"))
            painter.drawText(rect.adjusted(14, 36, -14, -14), Qt.AlignLeft | Qt.AlignTop, "Нет данных")
            return

        label_font = QFont()
        label_font.setPointSize(9)
        y = rect.top() + 38
        bar_area_left = rect.left() + 230
        bar_area_width = max(80, rect.width() - 300)

        for label, progress, is_selected in self.items:
            progress = max(0, min(100, int(progress)))
            short_label = label if len(label) <= 32 else label[:29] + "..."

            painter.setFont(label_font)
            painter.setPen(QColor("#111111") if is_selected else QColor("#333333"))
            painter.drawText(rect.left() + 14, y + 15, short_label)

            track_rect = QRectF(bar_area_left, y + 3, bar_area_width, 18)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor("#E9ECEF")))
            painter.drawRoundedRect(track_rect, 6, 6)

            fill_w = track_rect.width() * (progress / 100.0)
            fill_color = QColor("#2E7D32") if is_selected else QColor("#4CAF50")
            if progress < 30:
                fill_color = QColor("#FF9800") if not is_selected else QColor("#EF6C00")

            fill_rect = QRectF(track_rect.left(), track_rect.top(), fill_w, track_rect.height())
            painter.setBrush(QBrush(fill_color))
            painter.drawRoundedRect(fill_rect, 6, 6)

            painter.setPen(QColor("#212529"))
            painter.drawText(int(track_rect.right() + 10), y + 16, f"{progress}%")
            y += 34


class StatusDonutChartWidget(QWidget):
    def __init__(self, show_cancel=True, parent=None):
        super().__init__(parent)

        self.show_cancel = show_cancel
        if show_cancel:
            self.counts = {"Активна": 0, "Завершена": 0, "Отменена": 0, 'Создана': 0}
        else:
            self.counts = {"Активна": 0, "Завершена": 0}

        self.setMinimumSize(260, 210)

    def set_counts(self, counts: dict):
        if self.show_cancel:
            self.counts = {
                "Активна": int(counts.get("Активна", 0)),
                "Завершена": int(counts.get("Завершена", 0)),
                "Отменена": int(counts.get("Отменена", 0)),
                'Создана': int(counts.get('Создана', 0))
            }

        else:
            self.counts = {
                "Активна": int(counts.get("Активна", 0)),
                "Завершена": int(counts.get("Завершена", 0))
            }

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect().adjusted(10, 10, -10, -10)
        painter.setPen(QPen(QColor("#CED4DA"), 1))
        painter.setBrush(QBrush(QColor("#FAFAFA")))
        painter.drawRoundedRect(rect, 8, 8)

        title_font = QFont()
        title_font.setBold(True)
        title_font.setPointSize(10)
        painter.setFont(title_font)
        painter.setPen(QColor("#212529"))
        painter.drawText(rect.left() + 14, rect.top() + 22, "Статусы всех целей" if self.show_cancel else 'Статусы всех задач')

        total = sum(self.counts.values())
        donut_size = min(rect.height() - 56, 130)
        donut_rect = QRectF(rect.left() + 16, rect.top() + 38, donut_size, donut_size)

        painter.setPen(QPen(QColor("#E9ECEF"), 18))
        painter.drawEllipse(donut_rect)

        if self.show_cancel:
            palette = [
                ("Создана", QColor("#FFB300")),
                ("Активна", QColor("#4CAF50")),
                ("Завершена", QColor("#2196F3")),
                ("Отменена", QColor("#9E9E9E")),
            ]

        else:
            palette = [
                ("Активна", QColor("#4CAF50")),
                ("Завершена", QColor("#2196F3")),
            ]

        if total > 0:
            start_angle = 90 * 16
            for key, color in palette:
                val = self.counts[key]
                if val <= 0:
                    continue
                span = -int(round((val / total) * 360 * 16))
                painter.setPen(QPen(color, 18, Qt.SolidLine, Qt.FlatCap))
                painter.drawArc(donut_rect, start_angle, span)
                start_angle += span

        legend_x = int(donut_rect.right() + 22)
        legend_y = int(donut_rect.top() + 16)
        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)

        for key, color in palette:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawRoundedRect(legend_x, legend_y, 12, 12, 3, 3)

            painter.setPen(QColor("#212529"))
            painter.drawText(legend_x + 20, legend_y + 11, f"{key}: {self.counts[key]}")
            legend_y += 28