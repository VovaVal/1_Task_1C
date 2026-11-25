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
    reminder_before_hours INTEGER,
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


CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);


INSERT OR IGNORE INTO settings (key, value) VALUES ('default_reminder_hours', '24');
INSERT OR IGNORE INTO settings (key, value) VALUES ('soon_days', '7');
INSERT OR IGNORE INTO settings (key, value) VALUES ('user_name', '');'''

            conn.executescript(SCHEMA)
            conn.commit()

    def aim_exists(self, name: str):
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.cursor()
            row = cur.execute("SELECT id FROM aim WHERE LOWER(TRIM(name)) = ?", (name,)).fetchone()

        return row is not None

    def add_aim(self, name: str, date_to, description='', phrase='', status='Активна'):
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO aim (name, description, phrase, date_to, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (name, description, phrase, date_to, status)
            )
            conn.commit()
            return cur.lastrowid

    def get_aims_list(self, status='Активна', sort_by='алфавит'):
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.cursor()

            if status != 'Все':
                match sort_by:
                    case 'алфавит':
                        cur.execute('''SELECT id, name FROM aim WHERE status = ? ORDER BY name''', (status,))
                    case 'дата_ближние':
                        cur.execute('''SELECT id, name FROM aim WHERE status = ? ORDER BY date_to ASC''', (status,))
                    case _:
                        cur.execute('''SELECT id, name FROM aim WHERE status = ? ORDER BY date_to DESC''', (status,))
            else:
                match sort_by:
                    case 'алфавит':
                        cur.execute('''SELECT id, name FROM aim ORDER BY name''')
                    case 'дата_ближние':
                        cur.execute('''SELECT id, name FROM aim ORDER BY date_to ASC''')
                    case _:
                        cur.execute('''SELECT id, name FROM aim ORDER BY date_to DESC''')

            return cur.fetchall()


def get_app_data_dir():
    """Возвращает путь к директории для хранения данных приложения."""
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