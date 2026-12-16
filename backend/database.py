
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
        log_id_column = "BIGSERIAL PRIMARY KEY"
        ban_id_column = "BIGSERIAL PRIMARY KEY"
    else:
        id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"
        log_id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"
        ban_id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"

    connection.execute(f"""
        CREATE TABLE IF NOT EXISTS players (
            id {id_column},
            username TEXT UNIQUE NOT NULL,
            telegram_username TEXT,
            daily_last_claim TEXT,
            daily_streak INTEGER DEFAULT 0,
            balance INTEGER DEFAULT 10000,
            health INTEGER DEFAULT 100,
            energy INTEGER DEFAULT 100,
            max_health INTEGER DEFAULT 100,
            max_energy INTEGER DEFAULT 100,
            health_regen_level INTEGER DEFAULT 0,
            energy_regen_level INTEGER DEFAULT 0,
            experience_bonus_level INTEGER DEFAULT 0,
            last_energy_update TEXT,
            last_health_update TEXT,
            level INTEGER DEFAULT 1,
            experience INTEGER DEFAULT 0,
            current_district TEXT DEFAULT 'Северный район',
            travel_destination TEXT,
            travel_arrives_at TEXT
        )
    """)

    new_columns = {
        "last_energy_update": "TEXT",
        "last_health_update": "TEXT",
        "telegram_username": "TEXT",
        "daily_last_claim": "TEXT",
        "daily_streak": "INTEGER DEFAULT 0",
        "current_district": "TEXT DEFAULT 'Северный район'",
        "travel_destination": "TEXT",
        "travel_arrives_at": "TEXT",
        "max_health": "INTEGER DEFAULT 100",
        "max_energy": "INTEGER DEFAULT 100",
        "health_regen_level": "INTEGER DEFAULT 0",
        "energy_regen_level": "INTEGER DEFAULT 0",
        "experience_bonus_level": "INTEGER DEFAULT 0"
    }

    if is_postgres:
        for column, column_type in new_columns.items():
            connection.execute(
                f"ALTER TABLE players ADD COLUMN IF NOT EXISTS {column} {column_type}"
            )
    else:
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(players)"
            ).fetchall()
        ]

        for column, column_type in new_columns.items():
            if column not in columns:
                connection.execute(
                    f"ALTER TABLE players ADD COLUMN {column} {column_type}"
                )

    connection.execute("""
        CREATE TABLE IF NOT EXISTS farm_completions (
            username TEXT PRIMARY KEY,
            completed_at TEXT NOT NULL
        )
    """)
    connection.execute(f"""
        CREATE TABLE IF NOT EXISTS player_transfers (
            id {log_id_column},
            sender TEXT NOT NULL,
            recipient TEXT NOT NULL,
            amount BIGINT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS mine_progress (
            username TEXT PRIMARY KEY,
            mined_ore INTEGER DEFAULT 0
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            telegram_id TEXT PRIMARY KEY,
            role TEXT NOT NULL DEFAULT 'moderator',
            added_at TEXT NOT NULL
        )
    """)

    connection.execute(f"""
        CREATE TABLE IF NOT EXISTS admin_logs (
            id {log_id_column},
            admin_id TEXT NOT NULL,
            action TEXT NOT NULL,
            target_id TEXT NOT NULL,
            amount INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    connection.execute(f"""
        CREATE TABLE IF NOT EXISTS banned_players (
            id {ban_id_column},
            username TEXT NOT NULL,
            reason TEXT NOT NULL,
            banned_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT,
            unbanned_by TEXT,
            unbanned_at TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS taxi_jobs (
            username TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            reward INTEGER NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS player_vehicles (
            username TEXT NOT NULL,
            vehicle_id TEXT NOT NULL,
            purchased_at TEXT NOT NULL,
            selected INTEGER DEFAULT 0,
            PRIMARY KEY (username, vehicle_id)
        )
    """)

    if is_postgres:
        connection.execute("""
            ALTER TABLE player_vehicles
            ADD COLUMN IF NOT EXISTS selected INTEGER DEFAULT 0
        """)
    else:
        vehicle_columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(player_vehicles)"
            ).fetchall()
        ]

        if "selected" not in vehicle_columns:
            connection.execute("""
                ALTER TABLE player_vehicles
                ADD COLUMN selected INTEGER DEFAULT 0
            """)

    connection.commit()
    connection.close()
