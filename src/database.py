import os
import sqlite3
import sys
from pathlib import Path
from datetime import datetime


class Database:
    def __init__(self, db_path=None):
        if db_path is None:
            app_data_dir = get_app_data_dir()
            app_data_dir.mkdir(parents=True, exist_ok=True)
            db_path = app_data_dir / 'data.db'

        self.db_path = db_path

        self.init_db()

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
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id   INTEGER NOT NULL,
    before_minutes INTEGER NOT NULL,
    FOREIGN KEY (task_id) REFERENCES task(id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);


INSERT OR IGNORE INTO settings (key, value) VALUES ('default_reminder_hours', '24');
INSERT OR IGNORE INTO settings (key, value) VALUES ('soon_days', '7');
INSERT OR IGNORE INTO settings (key, value) VALUES ('user_name', '');'''

            conn.executescript(SCHEMA)
            conn.commit()

    @staticmethod
    def sort_russian(text):
        return text.casefold()

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def aim_exists(self, name: str, exclude_id: int=None):
        '''проверка существует ли цель'''
        with self.connect() as conn:
            cur = conn.cursor()
            if exclude_id is None:
                row = cur.execute("SELECT id FROM aim WHERE LOWER(TRIM(name)) = ?", (name,)).fetchone()

            else:
                row = cur.execute("SELECT id FROM aim WHERE LOWER(TRIM(name)) = ? AND id != ?",
                                  (name, exclude_id,)).fetchone()

        return row is not None

    def add_aim(self, name: str, date_to, description='', phrase='', status='Активна'):
        '''добавление цели'''
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO aim (name, description, phrase, date_to, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, phrase, date_to, status)
            )
            conn.commit()
            return cur.lastrowid

    def edit_aim(self, aim_id: int, name: str, date_to, description: str='', phrase: str='', status: str='Активна'):
        '''редактирование цели'''
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('''UPDATE aim SET name = ?, description = ?, phrase = ?, date_to = ?, status = ?,
             updated_at = CURRENT_TIMESTAMP WHERE id = ?''',
                        (name, description, phrase, date_to, status, aim_id,))

            conn.commit()


    def get_aims_list(self, status='Активна', sort_by='алфавит', search_text=''):
        '''получить список целей; только id и название'''
        with self.connect() as conn:
            cur = conn.cursor()

            query = 'SELECT id, name, date_to FROM aim'
            params = []

            if status != 'Все':
                query += ' WHERE status = ?'
                params.append(status)

            cur.execute(query, params)

            aims = cur.fetchall()
            if sort_by == 'алфавит':
                return [(aim_id, aim_name) for aim_id, aim_name, date_to in sorted(
                    aims,
                    key=lambda aim: self.sort_russian(aim[1])
                ) if search_text.lower() in aim_name.lower()]

            return [(aim_id, aim_name) for aim_id, aim_name, date_to in sorted(aims,
                          key=lambda task: parse_datetime(task[-1]),
                          reverse=False if sort_by == 'дата_ближние' else True)
                    if search_text.lower() in aim_name.lower()]

    def get_aim_data(self, aim_id: int):
        '''получить все данные о конкретной цели по id'''
        with self.connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute('''SELECT * FROM aim WHERE id = ?''', (aim_id,))

                return cur.fetchone()

            except Exception as e:
                print(e)
                return None

    def get_all_aim(self):
        with self.connect() as conn:
            cur = conn.cursor()
            try:
                cur.execute('''SELECT * FROM aim''')

                return sorted(cur.fetchall(), key=lambda aim: parse_datetime(aim[4]))
                # return cur.fetchall()

            except Exception as e:
                print(e)
                return None

    def delete_aim(self, aim_id: int):
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('''DELETE FROM aim WHERE id = ?''', (aim_id,))

            conn.commit()

    def add_task(self, aim_id: int, name: str, description: str, date_to, is_done: bool):
        '''добавляет новое задание'''
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO task (aim_id, name, description, date_to, is_done)
                   VALUES (?, ?, ?, ?, ?)""",
                (aim_id, name, description, date_to, is_done)
            )
            conn.commit()
            return cur.lastrowid

    def get_tasks(self, aim_id: int, exclude_id: int=None):
        '''получить все задачи цели'''
        with self.connect() as conn:
            cur = conn.cursor()
            if exclude_id is None:
                cur.execute('''SELECT * FROM task WHERE aim_id = ?''', (aim_id,))
            else:
                cur.execute('''SELECT * FROM task WHERE aim_id = ? AND id != ?''', (aim_id, exclude_id,))

            return sorted(cur.fetchall(), key=lambda task: parse_datetime(task[4]))

    def get_all_tasks(self):
        with self.connect() as conn:
            cur = conn.cursor()

            cur.execute('''SELECT * FROM task''')

            return sorted(cur.fetchall(), key=lambda task: parse_datetime(task[4]))

    def get_task(self, task_id: int):
        '''получить задачу по id'''
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('''SELECT * FROM task WHERE id = ?''', (task_id,))

            return cur.fetchone()

    def edit_task(self, task_id: int, name: str, description: str, date_to, is_done: int):
        '''редактировать задачу по id, у задач есть 4 состояния: 0 - задача активна, 1 - задача выполнена'''

        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('''UPDATE task SET name = ?, description = ?, date_to = ?, is_done = ?,
             updated_at = CURRENT_TIMESTAMP WHERE id = ?''',
                        (name, description, date_to, is_done, task_id))

            conn.commit()

    def delete_task(self, task_id: int):
        '''удаляет таску по id'''
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute('''DELETE FROM task WHERE id = ?''', (task_id,))

            conn.commit()

    def get_settings_soon_days(self):
        with self.connect() as conn:
            cur = conn.cursor()

            cur.execute('''SELECT value FROM settings WHERE key=?''', ('soon_days',))

            return int(cur.fetchone()[0])

    def get_settings_reminder_hours(self):
        with self.connect() as conn:
            cur = conn.cursor()

            row = cur.execute(
                "SELECT value FROM settings WHERE key = ?",
                ("default_reminder_hours",),
            ).fetchone()
            return int(row[0]) if row else 24

    def get_sent_reminder_task_ids(self):
        with self.connect() as conn:
            cur = conn.cursor()

            rows = cur.execute("SELECT task_id FROM reminder").fetchall()
            return {row[0] for row in rows}

    def mark_reminder_sent(self, task_id: int):
        with self.connect() as conn:
            cur = conn.cursor()

            cur.execute("INSERT INTO reminder (task_id) VALUES (?)", (task_id,))
            conn.commit()

    def get_active_notifications(self, horizon_dt: datetime):
        """Возвращает невыполненные задачи с дедлайном <= horizon_dt и флагом, отправлялся ли уже алерт"""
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


def get_app_data_dir():
    '''возвращает путь к директории для хранения данных приложения'''
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA")) / "PlannerCodeOfFuture"
    elif sys.platform == "darwin":  # macOS
        return Path.home() / "Library" / "Application Support" / "PlannerCodeOfFuture"
    else:  # Linux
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