import sys
from datetime import datetime, timedelta

from PyQt5.QtCore import QObject, QTimer, pyqtSignal, Qt, QDateTime
from PyQt5.QtWidgets import (
    QApplication, QDateTimeEdit, QDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QSystemTrayIcon, QVBoxLayout, QMenu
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


class PostponeDialog(QDialog):
    def __init__(self, current_dt: datetime, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Перенести напоминание")
        layout = QVBoxLayout(self)

        self.dt_edit = QDateTimeEdit(self)
        self.dt_edit.setCalendarPopup(True)
        self.dt_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.dt_edit.setDateTime(QDateTime(
            current_dt.year, current_dt.month, current_dt.day,
            current_dt.hour, current_dt.minute
        ))
        layout.addWidget(QLabel("Новое время напоминания:"))
        layout.addWidget(self.dt_edit)

        btns = QHBoxLayout()
        btn_ok = QPushButton("Сохранить")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Отмена")
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        layout.addLayout(btns)

    def selected_datetime(self) -> datetime:
        qdt = self.dt_edit.dateTime()
        return datetime(
            qdt.date().year(), qdt.date().month(), qdt.date().day(),
            qdt.time().hour(), qdt.time().minute()
        )


class NotificationsDialog(QDialog):
    def __init__(
        self, notifications, on_open_aim, on_postpone=None,
        on_mark_done=None, on_clear_history=None, parent=None
    ):
        super().__init__(parent)

        self.notifications = list(notifications)
        self.on_open_aim = on_open_aim
        self.on_postpone = on_postpone
        self.on_mark_done = on_mark_done
        self.on_clear_history = on_clear_history

        self.setWindowTitle("Уведомления о задачах")
        self.setMinimumSize(560, 360)

        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_widget.itemDoubleClicked.connect(self._open_double_clicked)

        for idx, item in enumerate(self.notifications):
            deadline = item["deadline"].strftime("%d.%m.%Y %H:%M")
            trig = item.get("trigger_at")
            trig_str = f" | сигнал {trig.strftime('%d.%m.%Y %H:%M')}" if trig else ""
            tag = "ПРОСРОЧЕНА" if item.get("overdue") else "Напоминание"
            rule = item.get("rule_label")
            rule_part = f" ({rule})" if rule else ""
            row = QListWidgetItem(f"[{tag}] {item['name']}{rule_part} — до {deadline}{trig_str}")
            row.setData(100, item.get("aim_id"))
            row.setData(101, idx)
            self.list_widget.addItem(row)

        if self.notifications:
            self.list_widget.setCurrentRow(0)
            layout.addWidget(self.list_widget)
        else:
            layout.addWidget(QLabel("Сообщений пока нет."))

        btns = QHBoxLayout()
        btn_open = QPushButton("Открыть цель")
        btn_open.setEnabled(bool(self.notifications))
        btn_open.clicked.connect(self._open_selected)

        btn_postpone = QPushButton("Перенести")
        btn_postpone.setEnabled(bool(self.notifications) and self.on_postpone is not None)
        btn_postpone.clicked.connect(self._postpone_selected)

        btn_clear = QPushButton("Очистить")
        btn_clear.setEnabled(bool(self.notifications) and self.on_clear_history is not None)
        btn_clear.clicked.connect(self._clear_selected)

        btn_close = QPushButton("Закрыть")
        btn_close.clicked.connect(self.accept)

        btns.addWidget(btn_open)
        btns.addWidget(btn_postpone)
        btns.addWidget(btn_clear)
        btns.addStretch()
        btns.addWidget(btn_close)
        layout.addLayout(btns)

    def _current_item(self):
        current = self.list_widget.currentItem()
        if current is None:
            return None
        idx = current.data(101)
        if idx is None or not (0 <= idx < len(self.notifications)):
            return None
        return self.notifications[idx]

    def _open_item(self, item):
        if not item or self.on_open_aim is None:
            return
        aim_id = item.get("aim_id")
        if aim_id is not None:
            self.on_open_aim(aim_id)
            self.accept()

    def _open_selected(self):
        self._open_item(self._current_item())

    def _open_double_clicked(self, row):
        if row is None:
            return
        idx = row.data(101)
        if idx is not None and 0 <= idx < len(self.notifications):
            self._open_item(self.notifications[idx])

    def _postpone_selected(self):
        item = self._current_item()
        if item is None or self.on_postpone is None:
            return
        dlg = PostponeDialog(item.get("trigger_at") or datetime.now(), self)
        if dlg.exec() == QDialog.Accepted:
            self.on_postpone(item, dlg.selected_datetime())
            self.accept()

    def _clear_selected(self):
        if self.on_clear_history is not None:
            self.on_clear_history()
        self.accept()


class ReminderManager(QObject):
    unread_changed = pyqtSignal(int)

    def __init__(self, parent_window, db, ui, aims_tab, interval_ms=10_000):
        super().__init__(parent_window)

        self.window = parent_window
        self.db = db
        self.ui = ui
        self.aims_tab = aims_tab

        self.history = {}
        self.dismissed_keys = set()
        if hasattr(self.db, "get_dismissed_reminder_keys"):
            self.dismissed_keys = set(self.db.get_dismissed_reminder_keys())

        self.unread_count = 0
        self._last_wall_clock = datetime.now()
        self._time_override = None

        icon = self.window.windowIcon()
        if icon.isNull():
            icon = self.window.style().standardIcon(self.window.style().SP_MessageBoxInformation)
        self.tray = QSystemTrayIcon(icon, self.window)
        self.tray.setContextMenu(QMenu(self.window))
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.setToolTip("PlannerCodeOfFuture")
        self.tray.show()
        self.tray.messageClicked.connect(self.open_notifications_dialog)

        self.timer = QTimer(self)
        self.timer.setInterval(interval_ms)
        self.timer.timeout.connect(self.check_reminders)
        self.timer.start()

        QTimer.singleShot(1500, self.check_reminders)

    def set_time_override(self, dt):
        self._time_override = dt
        self.check_reminders(dt, notify=True)

    def clear_time_override(self):
        self._time_override = None
        self.check_reminders(notify=False)

    def check_at(self, dt: datetime):
        self.check_reminders(now=dt, notify=True)

    def sync_and_refresh(self):
        self._sync_history_with_db_tasks()
        self.check_reminders(notify=False)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            if self.window.isVisible():
                self.window.hide()
            else:
                self.window.showNormal()
                self.window.activateWindow()
                self.window.raise_()

    @staticmethod
    def _entry_key(item):
        trig = item.get("trigger_at")
        trig_key = trig.strftime("%Y-%m-%d %H:%M") if isinstance(trig, datetime) else str(trig)
        return (item.get("task_id"), trig_key)

    def _sync_history_with_db_tasks(self):
        if not hasattr(self.db, "get_task"):
            return

        from src.database import parse_datetime

        valid_triggers_by_task = {}
        alive_history = {}

        def _get_task_triggers(task_id):
            if task_id not in valid_triggers_by_task:
                rows = (
                    self.db.get_task_reminders(task_id) or []
                    if hasattr(self.db, "get_task_reminders")
                    else []
                )
                trig_set = set()
                for _, _, _, r_trig, _ in rows:
                    if not r_trig:
                        continue
                    dt = parse_datetime(r_trig)
                    trig_set.add(dt.strftime("%Y-%m-%d %H:%M") if dt else str(r_trig))
                valid_triggers_by_task[task_id] = trig_set
            return valid_triggers_by_task[task_id]

        for _, entry in self.history.items():
            task_id = entry.get("task_id")
            task = self.db.get_task(task_id)
            if task is None:
                continue

            is_done = int(task[5]) if len(task) > 5 else 0
            if is_done == 1:
                continue

            aim_id = entry.get("aim_id", task[1])
            if hasattr(self.db, "get_aim_data"):
                aim = self.db.get_aim_data(aim_id)
                if aim is None or aim[5] == "Отменена":
                    continue

            entry_trig = entry.get("trigger_at")
            entry_trig_key = (
                entry_trig.strftime("%Y-%m-%d %H:%M")
                if isinstance(entry_trig, datetime)
                else str(entry_trig)
            )

            if entry.get("is_custom") and hasattr(self.db, "get_task_reminders"):
                if entry_trig_key not in _get_task_triggers(task_id):
                    continue

            dedup_key = self._entry_key(entry)
            existing = alive_history.get(dedup_key)
            if existing is None:
                alive_history[dedup_key] = entry
            else:
                merged = dict(existing)
                merged["already_sent"] = bool(existing.get("already_sent") or entry.get("already_sent"))
                merged["overdue"] = bool(existing.get("overdue") or entry.get("overdue"))
                alive_history[dedup_key] = merged

        alive_dismissed = set()
        for key in self.dismissed_keys:
            if not isinstance(key, tuple) or len(key) != 2:
                continue
            task_id, trig_key = key
            task = self.db.get_task(task_id)
            if task is None or (len(task) > 5 and int(task[5]) == 1):
                continue
            if hasattr(self.db, "get_task_reminders") and _get_task_triggers(task_id):
                if trig_key in _get_task_triggers(task_id):
                    alive_dismissed.add((task_id, trig_key))
            else:
                alive_dismissed.add((task_id, trig_key))

        self.dismissed_keys = alive_dismissed
        self.history = alive_history

    def check_reminders(self, now=None, notify: bool = True):
        real_now = datetime.now()
        self._last_wall_clock = real_now

        check_now = (
            now
            if now is not None
            else (self._time_override if self._time_override is not None else real_now)
        )

        self._sync_history_with_db_tasks()

        if hasattr(self.db, "get_due_reminders"):
            due = self.db.get_due_reminders(check_now)
        else:
            horizon = check_now + timedelta(hours=self.db.get_settings_reminder_hours())
            due = self.db.get_active_notifications(horizon)

        new_items = []

        for item in due:
            entry = dict(item)
            entry["overdue"] = entry["deadline"] < check_now
            key = self._entry_key(entry)

            if key in self.dismissed_keys:
                continue

            prev = self.history.get(key)
            if prev is None:
                self.history[key] = entry
            else:
                prev["already_sent"] = bool(prev.get("already_sent") or entry.get("already_sent"))
                prev["overdue"] = bool(prev.get("overdue") or entry.get("overdue"))

            if not entry.get("already_sent"):
                new_items.append(entry)
                if entry.get("reminder_id") is not None and hasattr(self.db, "mark_task_reminder_sent"):
                    self.db.mark_task_reminder_sent(entry["reminder_id"], check_now)
                elif hasattr(self.db, "mark_reminder_sent"):
                    self.db.mark_reminder_sent(entry["task_id"])

        if not new_items or not notify:
            return

        self.unread_count += len(new_items)
        self.unread_changed.emit(self.unread_count)

        play_notification_sound()

        if self.tray.isSystemTrayAvailable():
            if len(new_items) == 1:
                t = new_items[0]
                body = (
                    f"{t['name']} ({t.get('rule_label', 'по умолчанию')}) — "
                    f"до {t['deadline'].strftime('%d.%m.%Y %H:%M')}"
                )
            else:
                body = f"Новых напоминаний: {len(new_items)}"
            self.tray.showMessage(
                "Напоминание о задаче", body, QSystemTrayIcon.Information, 6000
            )

    def _postpone_reminder(self, item, new_dt: datetime):
        key = self._entry_key(item)
        self.history.pop(key, None)
        self.dismissed_keys.discard(key)
        if hasattr(self.db, "remove_dismissed_reminder"):
            self.db.remove_dismissed_reminder(key[0], key[1])

        if item.get("reminder_id") is not None and hasattr(self.db, "postpone_task_reminder"):
            self.db.postpone_task_reminder(item["reminder_id"], new_dt)
        elif hasattr(self.db, "reset_default_reminder_sent"):
            self.db.reset_default_reminder_sent(item["task_id"])

        self.check_reminders(notify=False)

    def _mark_task_done(self, item):
        task = self.db.get_task(item["task_id"])
        if task is None:
            return
        task_id, aim_id, name, description, date_to, _, *_ = task
        self.db.edit_task(task_id, name, description or "", date_to, 1)
        self.history = {k: v for k, v in self.history.items() if v["task_id"] != task_id}
        if hasattr(self.aims_tab, "goals_changed"):
            self.aims_tab.goals_changed.emit()
        self.check_reminders(notify=False)

    def _clear_history(self):
        keys = set(self.history.keys())
        self.dismissed_keys.update(keys)
        if hasattr(self.db, "add_dismissed_reminders"):
            self.db.add_dismissed_reminders(keys)

        self.history.clear()
        self.unread_count = 0
        self.unread_changed.emit(0)

    def _open_aim(self, aim_id):
        if hasattr(self.ui, "tabWidget") and hasattr(self.ui, "aims_tab"):
            self.ui.tabWidget.setCurrentWidget(self.ui.aims_tab)

        if self.window is not None:
            self.window.showNormal()
            self.window.activateWindow()
            self.window.raise_()

        self.aims_tab.open_aim_by_id(aim_id)

    def open_notifications_dialog(self):
        self._sync_history_with_db_tasks()
        self.unread_count = 0
        self.unread_changed.emit(0)

        items = sorted(
            self.history.values(),
            key=lambda x: (x.get("trigger_at") or x["deadline"], x["deadline"])
        )

        dlg = NotificationsDialog(
            items,
            self._open_aim,
            on_postpone=self._postpone_reminder,
            on_mark_done=self._mark_task_done,
            on_clear_history=self._clear_history,
            parent=self.window if self.window.isVisible() else None,
        )
        dlg.exec()