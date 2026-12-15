
from fastapi import FastAPI, HTTPException, Header
from datetime import datetime, timezone, timedelta
from database import init_db, get_connection
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

import os
import hmac
import hashlib
import json
import time
from urllib.parse import parse_qsl


app = FastAPI(title="Бот Фармилка")

DISTRICTS = [
    "Северный район",
    "Западный район",
    "Восточный район",
    "Южный район"
]

TRAVEL_SECONDS = 40


def verify_telegram_init_data(init_data: str) -> str:
    bot_token = os.getenv("BOT_TOKEN")

    if not bot_token:
        raise HTTPException(
            status_code=500,
            detail="BOT_TOKEN не настроен на сервере"
        )

    data = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = data.pop("hash", None)

    if not received_hash:
        raise HTTPException(status_code=403, detail="Нет подписи Telegram")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(data.items())
    )

    secret_key = hmac.new(
        key=b"WebAppData",
        msg=bot_token.encode(),
        digestmod=hashlib.sha256
    ).digest()

    calculated_hash = hmac.new(
        key=secret_key,
        msg=data_check_string.encode(),
        digestmod=hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(status_code=403, detail="Неверная подпись Telegram")

    auth_date = data.get("auth_date")

    if not auth_date:
        raise HTTPException(status_code=403, detail="Нет даты авторизации")

    if time.time() - int(auth_date) > 86400:
        raise HTTPException(status_code=403, detail="Данные Telegram устарели")

    user_data = data.get("user")

    if not user_data:
        raise HTTPException(status_code=403, detail="Нет данных пользователя")

    user = json.loads(user_data)
    return str(user["id"])


def restore_energy(player, connection):
    now = datetime.now(timezone.utc)
    last_update = player["last_energy_update"]

    if last_update is None:
        connection.execute(
            """
            UPDATE players
            SET last_energy_update = ?
            WHERE username = ?
            """,
            (now.isoformat(), player["username"])
        )
        return

    last_time = datetime.fromisoformat(last_update)
    seconds_passed = (now - last_time).total_seconds()
    energy_to_add = int(seconds_passed // 60)

    if energy_to_add > 0:
        new_energy = min(player["energy"] + energy_to_add, 100)

        connection.execute(
            """
            UPDATE players
            SET energy = ?,
                last_energy_update = ?
            WHERE username = ?
            """,
            (new_energy, now.isoformat(), player["username"])
        )


def update_travel_status(player, connection):
    """Завершает поездку, если время прибытия уже наступило."""
    destination = player["travel_destination"]
    arrival_text = player["travel_arrives_at"]

    if not destination or not arrival_text:
        return player

    arrival_time = datetime.fromisoformat(arrival_text)
    now = datetime.now(timezone.utc)

    if arrival_time <= now:
        connection.execute(
            """
            UPDATE players
            SET current_district = ?,
                travel_destination = NULL,
                travel_arrives_at = NULL
            WHERE username = ?
            """,
            (destination, player["username"])
        )
        connection.commit()

        return connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (player["username"],)
        ).fetchone()

    return player


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/")
async def home():
    frontend_file = Path(__file__).resolve().parents[2] / "frontend" / "index.html"
    return FileResponse(frontend_file)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/player/{username}")
async def create_player(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(
            status_code=403,
            detail="Нельзя создавать аккаунт от имени другого игрока"
        )

    connection = get_connection()

    try:
        connection.execute(
            "INSERT INTO players (username) VALUES (?)",
            (username,)
        )
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return dict(player)

    except Exception:
        raise HTTPException(
            status_code=409,
            detail="Игрок с таким именем уже существует"
        )

    finally:
        connection.close()


@app.get("/player/{username}")
async def get_player(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя открыть чужой аккаунт")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            connection.execute(
                "INSERT INTO players (username) VALUES (?)",
                (username,)
            )
            connection.commit()

            player = connection.execute(
                "SELECT * FROM players WHERE username = ?",
                (username,)
            ).fetchone()

        restore_energy(player, connection)
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        player = update_travel_status(player, connection)

        return dict(player)

    finally:
        connection.close()


@app.post("/player/{username}/travel")
async def start_travel(
    username: str,
    destination: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя управлять чужим игроком")

    if destination not in DISTRICTS:
        raise HTTPException(status_code=400, detail="Такого района нет")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        player = update_travel_status(player, connection)

        if player["travel_destination"]:
            arrival_time = datetime.fromisoformat(player["travel_arrives_at"])
            remaining = max(
                0,
                int((arrival_time - datetime.now(timezone.utc)).total_seconds())
            )
            raise HTTPException(
                status_code=400,
                detail=f"Такси уже едет! Осталось секунд: {remaining}"
            )

        if destination == player["current_district"]:
            raise HTTPException(
                status_code=400,
                detail="Ты уже находишься в этом районе"
            )

        arrival_time = datetime.now(timezone.utc) + timedelta(
            seconds=TRAVEL_SECONDS
        )

        connection.execute(
            """
            UPDATE players
            SET travel_destination = ?,
                travel_arrives_at = ?
            WHERE username = ?
            """,
            (destination, arrival_time.isoformat(), username)
        )
        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return dict(updated_player)

    finally:
        connection.close()


@app.post("/player/{username}/work")
async def work(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя выполнять действия от имени другого игрока")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        restore_energy(player, connection)
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player["energy"] < 10:
            raise HTTPException(status_code=400, detail="Недостаточно энергии")

        new_experience = player["experience"] + 10
        new_level = player["level"]

        if new_experience >= 100:
            new_experience -= 100
            new_level += 1

        connection.execute(
            """
            UPDATE players
            SET balance = balance + 100,
                energy = energy - 10,
                experience = ?,
                level = ?
            WHERE username = ?
            """,
            (new_experience, new_level, username)
        )
        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return dict(updated_player)

    finally:
        connection.close()


@app.post("/player/{username}/farm")
async def finish_farm(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя выполнять действия от имени другого игрока")

    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS farm_completions (
                username TEXT PRIMARY KEY,
                completed_at TEXT NOT NULL
            )
        """)

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        restore_energy(player, connection)
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player["energy"] < 10:
            raise HTTPException(status_code=400, detail="Недостаточно энергии")

        previous = connection.execute(
            "SELECT completed_at FROM farm_completions WHERE username = ?",
            (username,)
        ).fetchone()

        now = datetime.now(timezone.utc)

        if previous is not None:
            last_time = datetime.fromisoformat(previous["completed_at"])

            if (now - last_time).total_seconds() < 300:
                raise HTTPException(
                    status_code=400,
                    detail="Ферма пока отдыхает. Подожди 5 минут!"
                )

        new_experience = player["experience"] + 20
        new_level = player["level"]

        if new_experience >= 100:
            new_experience -= 100
            new_level += 1

        connection.execute(
            """
            UPDATE players
            SET balance = balance + 160,
                energy = energy - 10,
                experience = ?,
                level = ?
            WHERE username = ?
            """,
            (new_experience, new_level, username)
        )

        connection.execute(
            """
            INSERT INTO farm_completions (username, completed_at)
            VALUES (?, ?)
            ON CONFLICT (username)
            DO UPDATE SET completed_at = EXCLUDED.completed_at
            """,
            (username, now.isoformat())
        )

        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return dict(updated_player)

    finally:
        connection.close()


@app.post("/player/{username}/rest")
async def rest(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя изменять энергию чужого игрока")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        if connection.is_postgres:
            connection.execute(
                """
                UPDATE players
                SET energy = LEAST(energy + 10, 100)
                WHERE username = ?
                """,
                (username,)
            )
        else:
            connection.execute(
                """
                UPDATE players
                SET energy = MIN(energy + 10, 100)
                WHERE username = ?
                """,
                (username,)
            )

        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return dict(updated_player)

    finally:
        connection.close()


@app.post("/player/{username}/mine")
async def finish_mine(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)

    if username != telegram_id:
        raise HTTPException(status_code=403, detail="Нельзя выполнять действия от имени другого игрока")

    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS mine_progress (
                username TEXT PRIMARY KEY,
                mined_ore INTEGER DEFAULT 0
            )
        """)

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        if player["level"] < 2:
            raise HTTPException(status_code=403, detail="Шахта открывается со 2 уровня")

        restore_energy(player, connection)
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player["energy"] < 10:
            raise HTTPException(status_code=400, detail="Недостаточно энергии")

        progress = connection.execute(
            "SELECT mined_ore FROM mine_progress WHERE username = ?",
            (username,)
        ).fetchone()

        mined_ore = progress["mined_ore"] if progress else 0
        mined_ore += 1

        reward = 0

        if mined_ore >= 10:
            mined_ore = 0
            reward = 200

            new_experience = player["experience"] + 15
            new_level = player["level"]

            if new_experience >= 100:
                new_experience -= 100
                new_level += 1

            connection.execute(
                """
                UPDATE players
                SET balance = balance + 200,
                    energy = energy - 10,
                    experience = ?,
                    level = ?
                WHERE username = ?
                """,
                (new_experience, new_level, username)
            )

            connection.execute(
                """
                INSERT INTO mine_progress (username, mined_ore)
                VALUES (?, ?)
                ON CONFLICT (username)
                DO UPDATE SET mined_ore = EXCLUDED.mined_ore
                """,
                (username, mined_ore)
            )

        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return {
            "player": dict(updated_player),
            "mined_ore": mined_ore,
            "reward": reward
        }

    finally:
        connection.close()
