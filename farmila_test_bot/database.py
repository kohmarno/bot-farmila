import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "farmila.db"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with get_connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS groups (
            chat_id INTEGER PRIMARY KEY,
            welcome TEXT NOT NULL DEFAULT '',
            goodbye TEXT NOT NULL DEFAULT '',
            anti_spam INTEGER NOT NULL DEFAULT 1,
            anti_links INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            admin_id INTEGER NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS user_stats (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT NOT NULL DEFAULT '',
            full_name TEXT NOT NULL DEFAULT '',
            messages INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (chat_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS filters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            word TEXT NOT NULL,
            UNIQUE(chat_id, word)
        );
        """)

        # Upgrade an older test database safely.
        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(user_stats)").fetchall()
        }
        if "username" not in columns:
            db.execute("ALTER TABLE user_stats ADD COLUMN username TEXT NOT NULL DEFAULT ''")
        if "full_name" not in columns:
            db.execute("ALTER TABLE user_stats ADD COLUMN full_name TEXT NOT NULL DEFAULT ''")


def ensure_group(chat_id: int):
    with get_connection() as db:
        db.execute("INSERT OR IGNORE INTO groups (chat_id) VALUES (?)", (chat_id,))


def get_group(chat_id: int):
    ensure_group(chat_id)
    with get_connection() as db:
        return db.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)).fetchone()


def set_group_value(chat_id: int, column: str, value):
    allowed = {"welcome", "goodbye", "anti_spam", "anti_links"}
    if column not in allowed:
        raise ValueError("Unsupported setting")
    ensure_group(chat_id)
    with get_connection() as db:
        db.execute(f"UPDATE groups SET {column} = ? WHERE chat_id = ?", (value, chat_id))


def add_warning(chat_id: int, user_id: int, admin_id: int, reason: str):
    with get_connection() as db:
        db.execute(
            "INSERT INTO warnings (chat_id, user_id, admin_id, reason) VALUES (?, ?, ?, ?)",
            (chat_id, user_id, admin_id, reason)
        )
        return db.execute(
            "SELECT COUNT(*) AS total FROM warnings WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id)
        ).fetchone()["total"]


def get_warnings(chat_id: int, user_id: int):
    with get_connection() as db:
        return db.execute(
            "SELECT id, reason, created_at FROM warnings WHERE chat_id = ? AND user_id = ? ORDER BY id DESC",
            (chat_id, user_id)
        ).fetchall()


def clear_warnings(chat_id: int, user_id: int):
    with get_connection() as db:
        cur = db.execute(
            "DELETE FROM warnings WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id)
        )
        return cur.rowcount


def add_filter(chat_id: int, word: str):
    with get_connection() as db:
        db.execute(
            "INSERT OR IGNORE INTO filters (chat_id, word) VALUES (?, ?)",
            (chat_id, word.lower())
        )


def remove_filter(chat_id: int, word: str):
    with get_connection() as db:
        cur = db.execute(
            "DELETE FROM filters WHERE chat_id = ? AND word = ?",
            (chat_id, word.lower())
        )
        return cur.rowcount


def get_filters(chat_id: int):
    with get_connection() as db:
        return db.execute(
            "SELECT word FROM filters WHERE chat_id = ? ORDER BY word",
            (chat_id,)
        ).fetchall()


def count_message(chat_id: int, user_id: int, username: str, full_name: str):
    with get_connection() as db:
        db.execute("""
            INSERT INTO user_stats (chat_id, user_id, username, full_name, messages)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                messages = user_stats.messages + 1
        """, (chat_id, user_id, username or "", full_name or ""))


def get_stats(chat_id: int):
    with get_connection() as db:
        total = db.execute(
            "SELECT COALESCE(SUM(messages), 0) AS total FROM user_stats WHERE chat_id = ?",
            (chat_id,)
        ).fetchone()["total"]
        users = db.execute(
            "SELECT COUNT(*) AS total FROM user_stats WHERE chat_id = ?",
            (chat_id,)
        ).fetchone()["total"]
        top = db.execute("""
            SELECT full_name, username, messages
            FROM user_stats WHERE chat_id = ?
            ORDER BY messages DESC LIMIT 10
        """, (chat_id,)).fetchall()
        return total, users, top
