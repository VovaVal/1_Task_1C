import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path


class Database:
    DATETIME_FMT = "%d.%m.%Y %H:%M"

    def __init__(self, db_path=None):
        if db_path is None:
            app_data_dir = get_app_data_dir()
            app_data_dir.mkdir(parents=True, exist_ok=True)
            db_path = app_data_dir / 'data.db'

        self.db_path = Path(db_path)
        db_existed = self.db_path.exists()

        self.init_db()

        if not db_existed:
            self.seed_test_data()

    def init_db(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")

            SCHEMA = '''PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS aim (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    description   TEXT,
    phrase        TEXT,
    date_to       TIMESTAMP    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'Активна',
    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS task (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    aim_id                INTEGER NOT NULL,
    name                  TEXT    NOT NULL,
    description           TEXT,
    date_to               TIMESTAMP    NOT NULL,
    is_done               INTEGER NOT NULL DEFAULT 0,
    created_at            TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at            TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (aim_id) REFERENCES aim(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reminder (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id   INTEGER NOT NULL,
    sent_at   TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES task(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS task_reminders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NOT NULL,
    mode            TEXT    NOT NULL DEFAULT 'offset',
    before_minutes  INTEGER,
    trigger_at      TEXT,
    sent_at         TEXT,
    FOREIGN KEY (task_id) REFERENCES task(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS dismissed_reminders (
    task_id       INTEGER NOT NULL,
    trigger_key   TEXT    NOT NULL,
    dismissed_at  TEXT,
    PRIMARY KEY (task_id, trigger_key)
    FOREIGN KEY (task_id) REFERENCES task(id) ON DELETE CASCADE
);

INSERT OR IGNORE INTO settings (key, value) VALUES ('default_reminder_hours', '24');
INSERT OR IGNORE INTO settings (key, value) VALUES ('soon_days', '7');
INSERT OR IGNORE INTO settings (key, value) VALUES ('user_name', '');'''

            conn.executescript(SCHEMA)
            self._migrate_task_reminders(conn)
            conn.commit()

    @staticmethod
    def sort_russian(text):
        return (text or "").casefold()

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _migrate_task_reminders(conn):
        cols = {row[1] for row in conn.execute("PRAGMA table_info(task_reminders)").fetchall()}

        if "mode" not in cols:
            conn.execute("ALTER TABLE task_reminders ADD COLUMN mode TEXT NOT NULL DEFAULT 'offset'")
        if "trigger_at" not in cols:
            conn.execute("ALTER TABLE task_reminders ADD COLUMN trigger_at TEXT")
        if "sent_at" not in cols:
            conn.execute("ALTER TABLE task_reminders ADD COLUMN sent_at TEXT")

    @staticmethod
    def _safe_parse_dt(value):
        try:
            return parse_datetime(value)
        except Exception:
            return None

    def get_task_reminders(self, task_id: int):
        with self.connect() as conn:
            cur = conn.cursor()
            return cur.execute(
                """SELECT id, mode, before_minutes, trigger_at, sent_at
                   FROM task_reminders
                   WHERE task_id = ?
                   ORDER BY id ASC""",
                (task_id,),
            ).fetchall()

    def replace_task_reminders(self, task_id: int, rules, deadline_dt: datetime):
        with self.connect() as conn:
            cur = conn.cursor()

            existing_rows = cur.execute(
                """SELECT mode, before_minutes, trigger_at, sent_at
                   FROM task_reminders
                   WHERE task_id = ? AND sent_at IS NOT NULL""",
                (task_id,),
            ).fetchall()

            preserved_sent = {}
            for e_mode, e_before, e_trig, e_sent in existing_rows:
                norm_trig = None
                if e_trig:
                    dt = self._safe_parse_dt(e_trig)
                    norm_trig = dt.strftime(self.DATETIME_FMT) if dt else str(e_trig)
                key = (e_mode, int(e_before) if e_before is not None else None, norm_trig)
                preserved_sent.setdefault(key, e_sent)

            cur.execute("DELETE FROM task_reminders WHERE task_id = ?", (task_id,))

            for rule in rules or []:
                if isinstance(rule, dict):
                    mode = rule.get("mode", "offset")
                    raw_val = rule.get("before_minutes") if mode == "offset" else rule.get("trigger_at")
                else:
                    mode, raw_val = rule

                if mode == "offset":
                    before_minutes = int(raw_val)
                    trigger_dt = deadline_dt - timedelta(minutes=before_minutes)
                    trig_str = trigger_dt.strftime(self.DATETIME_FMT)
                    sent_val = preserved_sent.get(("offset", before_minutes, trig_str))
                    cur.execute(
                        """INSERT INTO task_reminders (task_id, mode, before_minutes, trigger_at, sent_at)
                           VALUES (?, 'offset', ?, ?, ?)""",
                        (task_id, before_minutes, trig_str, sent_val),
                    )
                elif mode == "exact":
                    trigger_dt = raw_val if isinstance(raw_val, datetime) else parse_datetime(raw_val)
                    trig_str = trigger_dt.strftime(self.DATETIME_FMT)
                    sent_val = preserved_sent.get(("exact", None, trig_str))
                    cur.execute(
                        """INSERT INTO task_reminders (task_id, mode, before_minutes, trigger_at, sent_at)
                           VALUES (?, 'exact', NULL, ?, ?)""",
                        (task_id, trig_str, sent_val),
                    )
                else:
                    raise ValueError(f"Неизвестный режим напоминания: {mode}")

            conn.commit()

    def recalculate_task_reminders(self, task_id: int, new_deadline_dt: datetime, reset_future_sent: bool = True):
        now_dt = datetime.now()
        with self.connect() as conn:
            cur = conn.cursor()
            rows = cur.execute(
                "SELECT id, mode, before_minutes, trigger_at, sent_at FROM task_reminders WHERE task_id = ?",
                (task_id,),
            ).fetchall()

            for rem_id, mode, before_minutes, trigger_at, sent_at in rows:
                if mode == "offset" and before_minutes is not None:
                    new_trigger = new_deadline_dt - timedelta(minutes=int(before_minutes))
                    new_trigger_str = new_trigger.strftime(self.DATETIME_FMT)
                    new_sent = None if (reset_future_sent and new_trigger > now_dt) else sent_at
                    cur.execute(
                        "UPDATE task_reminders SET trigger_at = ?, sent_at = ? WHERE id = ?",
                        (new_trigger_str, new_sent, rem_id),
                    )
                elif reset_future_sent and trigger_at:
                    trig_dt = self._safe_parse_dt(trigger_at)
                    if trig_dt and trig_dt > now_dt:
                        cur.execute(
                            "UPDATE task_reminders SET sent_at = NULL WHERE id = ?",
                            (rem_id,),
                        )

            conn.commit()

    def mark_task_reminder_sent(self, reminder_id: int, sent_dt: datetime = None):
        sent_str = (sent_dt or datetime.now()).strftime(self.DATETIME_FMT)
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE task_reminders SET sent_at = ? WHERE id = ?",
                (sent_str, reminder_id),
            )
            conn.commit()

    def postpone_task_reminder(self, reminder_id: int, new_trigger_dt: datetime):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE task_reminders SET trigger_at = ?, sent_at = NULL WHERE id = ?",
                (new_trigger_dt.strftime(self.DATETIME_FMT), reminder_id),
            )
            conn.commit()

    def reset_default_reminder_sent(self, task_id: int):
        with self.connect() as conn:
            conn.execute("DELETE FROM reminder WHERE task_id = ?", (task_id,))
            conn.commit()

    def get_due_reminders(self, now_dt: datetime = None):
        now_dt = (now_dt or datetime.now()).replace(second=0, microsecond=0)
        default_horizon = now_dt + timedelta(hours=self.get_settings_reminder_hours())
        sent_default_task_ids = self.get_sent_reminder_task_ids()

        with self.connect() as conn:
            cur = conn.cursor()
            tasks = cur.execute(
                """SELECT t.id, t.aim_id, t.name, t.date_to, t.is_done, a.status
                   FROM task t
                   JOIN aim a ON a.id = t.aim_id
                   WHERE t.is_done = 0 AND a.status != 'Отменена'"""
            ).fetchall()

            custom_rows = cur.execute(
                """SELECT id, task_id, mode, before_minutes, trigger_at, sent_at
                   FROM task_reminders"""
            ).fetchall()

        tasks_with_custom_rules = {row[1] for row in custom_rows}
        custom_by_task = {}
        for rem_id, task_id, mode, before_minutes, trigger_at, sent_at in custom_rows:
            trig_dt = self._safe_parse_dt(trigger_at)
            if trig_dt and trig_dt <= now_dt:
                custom_by_task.setdefault(task_id, []).append(
                    (rem_id, mode, before_minutes, trig_dt, sent_at is not None)
                )

        result = []
        for task_id, aim_id, name, date_to, _, _ in tasks:
            deadline = self._safe_parse_dt(date_to)
            if deadline is None:
                continue

            if task_id in tasks_with_custom_rules:
                for rem_id, mode, before_minutes, trig_dt, already_sent in custom_by_task.get(task_id, []):
                    label = (
                        f"за {before_minutes} мин"
                        if mode == "offset" and before_minutes is not None
                        else f"в {trig_dt.strftime(self.DATETIME_FMT)}"
                    )
                    result.append({
                        "reminder_id": rem_id,
                        "task_id": task_id,
                        "aim_id": aim_id,
                        "name": name,
                        "deadline": deadline,
                        "trigger_at": trig_dt,
                        "rule_label": label,
                        "is_custom": True,
                        "already_sent": already_sent,
                    })
            else:
                if deadline <= default_horizon:
                    result.append({
                        "reminder_id": None,
                        "task_id": task_id,
                        "aim_id": aim_id,
                        "name": name,
                        "deadline": deadline,
                        "trigger_at": deadline,
                        "rule_label": "по умолчанию",
                        "is_custom": False,
                        "already_sent": task_id in sent_default_task_ids,
                    })

        result.sort(key=lambda r: (r["trigger_at"], r["deadline"]))
        return result

    def get_recent_triggered_reminders(self, now_dt: datetime = None, hours: int = 24):
        now_dt = now_dt or datetime.now()
        cutoff = now_dt - timedelta(hours=hours)

        with self.connect() as conn:
            cur = conn.cursor()
            rows = cur.execute(
                """SELECT tr.id, tr.task_id, tr.mode, tr.before_minutes, tr.trigger_at, tr.sent_at,
                          t.aim_id, t.name, t.date_to
                   FROM task_reminders tr
                   JOIN task t ON t.id = tr.task_id
                   JOIN aim a ON a.id = t.aim_id
                   WHERE tr.sent_at IS NOT NULL AND t.is_done = 0 AND a.status != 'Отменена'"""
            ).fetchall()

        result = []
        for rem_id, task_id, mode, before_minutes, trigger_at, sent_at, aim_id, name, date_to in rows:
            sent_dt = self._safe_parse_dt(sent_at)
            deadline = self._safe_parse_dt(date_to)
            if not deadline or (sent_dt and sent_dt < cutoff):
                continue
            trig_dt = self._safe_parse_dt(trigger_at) or deadline
            label = (
                f"за {before_minutes} мин"
                if mode == "offset" and before_minutes is not None
                else f"в {trig_dt.strftime(self.DATETIME_FMT)}"
            )
            result.append({
                "reminder_id": rem_id,
                "task_id": task_id,
                "aim_id": aim_id,
                "name": name,
                "deadline": deadline,
                "trigger_at": trig_dt,
                "rule_label": label,
                "is_custom": True,
                "already_sent": True,
            })
        return result

    def aim_exists(self, name: str, exclude_id: int = None):
        '''проверка существует ли цель'''
        normalized = (name or "").strip().lower()
        with self.connect() as conn:
            cur = conn.cursor()
            if exclude_id is None:
                row = cur.execute("SELECT id FROM aim WHERE LOWER(TRIM(name)) = ?", (normalized,)).fetchone()
            else:
                row = cur.execute(
                    "SELECT id FROM aim WHERE LOWER(TRIM(name)) = ? AND id != ?",
                    (normalized, exclude_id),
                ).fetchone()
        return row is not None

    def add_aim(self, name: str, date_to, description='', phrase='', status='Активна'):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO aim (name, description, phrase, date_to, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, phrase, date_to, status),
            )
            conn.commit()
            return cur.lastrowid

    def edit_aim(self, aim_id: int, name: str, date_to, description: str = '', phrase: str = '', status: str = 'Активна'):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                '''UPDATE aim SET name = ?, description = ?, phrase = ?, date_to = ?, status = ?,
                   updated_at = CURRENT_TIMESTAMP WHERE id = ?''',
                (name, description, phrase, date_to, status, aim_id),
            )
            conn.commit()

    def get_aims_list(self, status='Активна', sort_by='алфавит', search_text=''):
        with self.connect() as conn:
            cur = conn.cursor()
            query = 'SELECT id, name, date_to FROM aim'
            params = []
            if status != 'Все':
                query += ' WHERE status = ?'
                params.append(status)
            cur.execute(query, params)
            aims = cur.fetchall()

            needle = (search_text or "").lower()
            if sort_by == 'алфавит':
                return [
                    (aim_id, aim_name)
                    for aim_id, aim_name, _ in sorted(aims, key=lambda aim: self.sort_russian(aim[1]))
                    if needle in aim_name.lower()
                ]

            return [
                (aim_id, aim_name)
                for aim_id, aim_name, _ in sorted(
                    aims,
                    key=lambda task: parse_datetime(task[-1]),
                    reverse=(sort_by != 'дата_ближние'),
                )
                if needle in aim_name.lower()
            ]

    def get_aim_data(self, aim_id: int):
        with self.connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute('SELECT * FROM aim WHERE id = ?', (aim_id,))
                return cur.fetchone()
            except Exception as e:
                print(e)
                return None

    def get_all_aim(self):
        with self.connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute('SELECT * FROM aim')
                return sorted(cur.fetchall(), key=lambda aim: parse_datetime(aim[4]))
            except Exception as e:
                print(e)
                return None

    def delete_aim(self, aim_id: int):
        with self.connect() as conn:
            conn.execute('DELETE FROM aim WHERE id = ?', (aim_id,))
            conn.commit()

    def add_task(self, aim_id: int, name: str, description: str, date_to, is_done: bool):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO task (aim_id, name, description, date_to, is_done)
                   VALUES (?, ?, ?, ?, ?)""",
                (aim_id, name, description, date_to, int(bool(is_done))),
            )
            conn.commit()
            return cur.lastrowid

    def get_tasks(self, aim_id: int, exclude_id: int = None):
        with self.connect() as conn:
            cur = conn.cursor()
            if exclude_id is None:
                cur.execute('SELECT * FROM task WHERE aim_id = ?', (aim_id,))
            else:
                cur.execute('SELECT * FROM task WHERE aim_id = ? AND id != ?', (aim_id, exclude_id))
            return sorted(cur.fetchall(), key=lambda task: parse_datetime(task[4]))

    def get_all_tasks(self):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('SELECT * FROM task')
            return sorted(cur.fetchall(), key=lambda task: parse_datetime(task[4]))

    def get_task(self, task_id: int):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('SELECT * FROM task WHERE id = ?', (task_id,))
            return cur.fetchone()

    def edit_task(self, task_id: int, name: str, description: str, date_to, is_done: int):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                '''UPDATE task SET name = ?, description = ?, date_to = ?, is_done = ?,
                   updated_at = CURRENT_TIMESTAMP WHERE id = ?''',
                (name, description, date_to, int(is_done), task_id),
            )
            conn.commit()

    def delete_task(self, task_id: int):
        with self.connect() as conn:
            conn.execute('DELETE FROM task WHERE id = ?', (task_id,))
            conn.commit()

    def get_settings_soon_days(self):
        with self.connect() as conn:
            row = conn.execute('SELECT value FROM settings WHERE key=?', ('soon_days',)).fetchone()
            return int(row[0]) if row else 7

    def get_settings_reminder_hours(self):
        with self.connect() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                ("default_reminder_hours",),
            ).fetchone()
            return int(row[0]) if row else 24

    def get_sent_reminder_task_ids(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT task_id FROM reminder").fetchall()
            return {row[0] for row in rows}

    def mark_reminder_sent(self, task_id: int):
        with self.connect() as conn:
            conn.execute("INSERT INTO reminder (task_id) VALUES (?)", (task_id,))
            conn.commit()

    def get_active_notifications(self, horizon_dt: datetime):
        sent_ids = self.get_sent_reminder_task_ids()
        result = []
        for task in self.get_all_tasks() or []:
            task_id, aim_id, name, _, date_to, is_done, *_ = task
            if int(is_done) == 1:
                continue
            try:
                deadline = parse_datetime(date_to)
            except Exception:
                continue
            if deadline <= horizon_dt:
                result.append({
                    "task_id": task_id,
                    "aim_id": aim_id,
                    "name": name,
                    "deadline": deadline,
                    "already_sent": task_id in sent_ids,
                })
        return result

    def seed_test_data(self):
        with self.connect() as conn:
            cur = conn.cursor()

            if cur.execute("SELECT COUNT(*) FROM aim").fetchone()[0] > 0:
                return

            now = datetime.now().replace(second=0, microsecond=0)
            fmt = "%d.%m.%Y %H:%M"
            fmt = self.DATETIME_FMT

            def add_aim_with_tasks(name, description, phrase, aim_deadline, status, tasks):
                cur.execute(
                    """INSERT INTO aim (name, description, phrase, date_to, status)
                       VALUES (?, ?, ?, ?, ?)""",
                    (name, description, phrase, aim_deadline.strftime(fmt), status),
                )
                aim_id = cur.lastrowid

                for t_name, t_desc, t_deadline, is_done in tasks:
                    cur.execute(
                        """INSERT INTO task (aim_id, name, description, date_to, is_done)
                           VALUES (?, ?, ?, ?, ?)""",
                        (aim_id, t_name, t_desc, t_deadline.strftime(fmt), int(is_done)),
                    )

            add_aim_with_tasks(
                name="Подготовиться к экзамену по информатике за 30 дней",
                description="Системная подготовка к экзамену с разбором теории и практики.",
                phrase="Шаг за шагом к уверенному результату.",
                aim_deadline=now + timedelta(days=30),
                status="Завершена",
                tasks=[
                    ("Повторить теорию", "Конспекты и базовые определения.", now + timedelta(days=5), 1),
                    ("Изучить основные алгоритмы", "Сортировки, графы, динамика.", now + timedelta(days=12), 1),
                    ("Решить 20 практических заданий", "Закрепление типовых задач.", now + timedelta(days=20), 1),
                    ("Пройти пробный тест", "Проверка времени и темпа.", now + timedelta(days=25), 1),
                    ("Исправить ошибки", "Разбор слабых тем.", now + timedelta(days=29), 1),
                ],
            )

            add_aim_with_tasks(
                name="Прочитать шесть книг за 6 месяцев",
                description="Регулярное чтение художественной и научно-популярной литературы.",
                phrase="Каждая книга — новый взгляд.",
                aim_deadline=now + timedelta(days=180),
                status="Активна",
                tasks=[
                    ("Составить список из шести книг", "Отобрать книги на полгода.", now + timedelta(days=10), 1),
                    ("Прочитать первую книгу из списка", "Вести краткие заметки.", now + timedelta(days=35), 0),
                    ("Прочитать вторую книгу из списка", "Обсудить ключевые идеи.", now + timedelta(days=65), 0),
                    ("Прочитать третью книгу из списка", "Сделать конспект.", now + timedelta(days=95), 0),
                    (
                    "Прочитать четвёртую книгу из списка", "Продолжить чтение по плану.", now + timedelta(days=125), 0),
                    ("Прочитать пятую книгу из списка", "Завершить предпоследнюю книгу.", now + timedelta(days=155), 0),
                ],
            )

            add_aim_with_tasks(
                name="Подготовиться к забегу на 10 километров",
                description="Постепенная подготовка выносливости без перегрузок.",
                phrase="Дисциплина сильнее усталости.",
                aim_deadline=now + timedelta(days=90),
                status="Активна",
                tasks=[
                    ("Пройти медицинский осмотр", "Убедиться в отсутствии противопоказаний.", now + timedelta(days=5),
                     1),
                    ("Подобрать удобную спортивную обувь", "Беговые кроссовки под стопу.", now + timedelta(days=10), 1),
                    ("Составить тренировочный план", "График на 12 недель.", now + timedelta(days=15), 1),
                    ("Пробежать 2 километра без остановки", "Базовый темп.", now + timedelta(days=25), 1),
                    ("Увеличить дистанцию до 5 километров", "Контроль пульса.", now + timedelta(days=40), 0),
                    ("Добавить силовые тренировки два раза в неделю", "Укрепление корпуса и ног.",
                     now + timedelta(days=55), 0),
                    ("Провести пробный забег на 8 километров", "Проверка экипировки и питания.",
                     now + timedelta(days=72), 0),
                    ("Пробежать дистанцию 10 километров", "Целевой забег.", now + timedelta(days=88), 0),
                ],
            )

            add_aim_with_tasks(
                name="Создать мобильное приложение",
                description="Разработка и запуск MVP мобильного приложения.",
                phrase="От идеи до готового релиза.",
                aim_deadline=now + timedelta(days=75),
                status="Активна",
                tasks=[
                    ("Определить идею и целевую аудиторию приложения", "Сформировать ценностное предложение.",
                     now + timedelta(days=7), 1),
                    ("Составить список основных функций", "Приоритизация MVP.", now + timedelta(days=14), 1),
                    ("Создать прототип экранов", "Навигация и пользовательские сценарии.", now + timedelta(days=24), 1),
                    ("Изучить основы разработки мобильных приложений", "Выбранный стек и инструменты.",
                     now + timedelta(days=35), 1),
                    ("Реализовать экран авторизации", "Вход и валидация данных.", now + timedelta(days=46), 1),
                    ("Добавить главный экран и навигацию", "Связь основных разделов.", now + timedelta(days=58), 1),
                    ("Провести тестирование приложения", "Исправление найденных багов.", now + timedelta(days=68), 1),
                    (
                    "Подготовить финальную презентацию проекта", "Демонстрация и выводы.", now + timedelta(days=74), 0),
                ],
            )

            add_aim_with_tasks(
                name="Выучить английский язык до уровня B1",
                description="Цель временно отложена в пользу других приоритетов.",
                phrase="Вернусь к этому плану позже.",
                aim_deadline=now + timedelta(days=150),
                status="Отменена",
                tasks=[
                    ("Пройти входной тест и определить текущий уровень", "Фиксация стартовой точки.",
                     now + timedelta(days=7), 1),
                    ("Составить план обучения", "Расписание занятий.", now + timedelta(days=14), 0),
                ],
            )

            conn.commit()

    def add_dismissed_reminders(self, keys):
        if not keys:
            return
        now_str = datetime.now().strftime(self.DATETIME_FMT)
        with self.connect() as conn:
            conn.executemany(
                """INSERT OR IGNORE INTO dismissed_reminders (task_id, trigger_key, dismissed_at)
                   VALUES (?, ?, ?)""",
                [(int(task_id), str(trig_key), now_str) for task_id, trig_key in keys],
            )
            conn.commit()

    def get_dismissed_reminder_keys(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT task_id, trigger_key FROM dismissed_reminders").fetchall()
        return {(int(task_id), str(trig_key)) for task_id, trig_key in rows}

    def remove_dismissed_reminder(self, task_id: int, trigger_key: str):
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM dismissed_reminders WHERE task_id = ? AND trigger_key = ?",
                (int(task_id), str(trigger_key)),
            )
            conn.commit()


def get_app_data_dir():
    '''возвращает путь к директории для хранения данных приложения'''
    if sys.platform == "win32":
        base = os.getenv("APPDATA") or (Path.home() / "AppData" / "Roaming")
        return Path(base) / "PlannerCodeOfFuture"

    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "PlannerCodeOfFuture"

    else:
        return Path.home() / ".local" / "share" / "PlannerCodeOfFuture"


def get_resource_path(relative_path):
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path

    return Path(__file__).parent / relative_path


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