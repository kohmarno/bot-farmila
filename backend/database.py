
import os
import sqlite3

import psycopg
from psycopg.rows import dict_row


class DatabaseConnection:
    def __init__(self, connection, is_postgres):
        self.connection = connection
        self.is_postgres = is_postgres

    def execute(self, query, params=()):
        if self.is_postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, params)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def get_connection():
    database_url = os.getenv("DATABASE_URL")

    if database_url:
        database_url = database_url.replace(
            "postgres://", "postgresql://", 1
        )
        connection = psycopg.connect(
            database_url,
            row_factory=dict_row
        )
        return DatabaseConnection(connection, True)

    connection = sqlite3.connect("game.db")
    connection.row_factory = sqlite3.Row
    return DatabaseConnection(connection, False)


def init_db():
    connection = get_connection()
    is_postgres = connection.is_postgres

    if is_postgres:
        id_column = "BIGSERIAL PRIMARY KEY"
    else:
        id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"

    connection.execute(f"""
        CREATE TABLE IF NOT EXISTS players (
            id {id_column},
            username TEXT UNIQUE NOT NULL,
            balance INTEGER DEFAULT 10000,
            health INTEGER DEFAULT 100,
            energy INTEGER DEFAULT 100,
            last_energy_update TEXT,
            level INTEGER DEFAULT 1,
            experience INTEGER DEFAULT 0,
            current_district TEXT DEFAULT 'Северный район',
            travel_destination TEXT,
            travel_arrives_at TEXT
        )
    """)

    if is_postgres:
        connection.execute(
            "ALTER TABLE players ADD COLUMN IF NOT EXISTS last_energy_update TEXT"
        )
        connection.execute("""
            ALTER TABLE players
            ADD COLUMN IF NOT EXISTS current_district TEXT DEFAULT 'Северный район'
        """)
        connection.execute("""
            ALTER TABLE players
            ADD COLUMN IF NOT EXISTS travel_destination TEXT
        """)
        connection.execute("""
            ALTER TABLE players
            ADD COLUMN IF NOT EXISTS travel_arrives_at TEXT
        """)
    else:
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(players)"
            ).fetchall()
        ]

        if "last_energy_update" not in columns:
            connection.execute(
                "ALTER TABLE players ADD COLUMN last_energy_update TEXT"
            )

        if "current_district" not in columns:
            connection.execute(
                "ALTER TABLE players ADD COLUMN current_district TEXT DEFAULT 'Северный район'"
            )

        if "travel_destination" not in columns:
            connection.execute(
                "ALTER TABLE players ADD COLUMN travel_destination TEXT"
            )

        if "travel_arrives_at" not in columns:
            connection.execute(
                "ALTER TABLE players ADD COLUMN travel_arrives_at TEXT"
            )

    connection.execute("""
        CREATE TABLE IF NOT EXISTS farm_completions (
            username TEXT PRIMARY KEY,
            completed_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS mine_progress (
            username TEXT PRIMARY KEY,
            mined_ore INTEGER DEFAULT 0
        )
    """)

    connection.commit()
    connection.close()
