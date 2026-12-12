
import sqlite3 
from datetime import datetime

DB_NAME = "game.db"


def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            balance INTEGER DEFAULT 10000,
            health INTEGER DEFAULT 100,
            energy INTEGER DEFAULT 100,
            last_energy_update TEXT,
            level INTEGER DEFAULT 1,
            experience INTEGER DEFAULT 0
        )
    """)
    columns = [
        row["name"]
        for row in connection.execute("PRAGMA table_info(players)").fetchall()
    ]

    if "last_energy_update" not in columns:
        connection.execute(
            "ALTER TABLE players ADD COLUMN last_energy_update TEXT"
        )
    connection.commit()
    connection.close()
