from fastapi import FastAPI, HTTPException, Header, Body
from datetime import datetime, timezone, timedelta
from database import init_db, get_connection
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

import random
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

# Личный транспорт
VEHICLES = {
    "priora": {
        "name": "🚗 LADA Priora",
        "price": 50000,
        "travel_seconds": 35
    },
    "octavia": {
        "name": "🚙 Škoda Octavia A7",
        "price": 150000,
        "travel_seconds": 30
    },
    "gtr": {
        "name": "🏎️ Nissan GT-R R35",
        "price": 400000,
        "travel_seconds": 25
    },
    "lamborghini": {
        "name": "🏁 Lamborghini Huracán",
        "price": 1000000,
        "travel_seconds": 20
    },
    "bugatti": {
        "name": "💎 Bugatti Chiron",
        "price": 5000000,
        "travel_seconds": 15
    }
}

# Настройки магазина
UPGRADES = {
    "max_health": {
        "name": "❤️ Максимальное здоровье",
        "base_price": 500,
        "description": "+20 к максимальному здоровью за уровень"
    },
    "max_energy": {
        "name": "⚡ Максимальная энергия",
        "base_price": 500,
        "description": "+20 к максимальной энергии за уровень"
    },
    "health_regen": {
        "name": "💚 Регенерация здоровья",
        "base_price": 400,
        "description": "Ускоряет восстановление здоровья"
    },
    "energy_regen": {
        "name": "🔋 Регенерация энергии",
        "base_price": 400,
        "description": "Ускоряет восстановление энергии"
    },
    "experience_bonus": {
        "name": "⭐ Бонус опыта",
        "base_price": 600,
        "description": "+10% к получаемому опыту за уровень"
    }
}

# Настройки игрового автомата казино

import random

CASINO_SYMBOLS = ["🍒", "🍋", "🍇", "💎", "7️⃣"]

CASINO_MIN_BET = 100
CASINO_MAX_BET = 10000

CASINO_MULTIPLIERS = {
    "🍒": 3,
    "🍋": 4,
    "🍇": 5,
    "💎": 10,
    "7️⃣": 20
}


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
def get_telegram_user(init_data: str):
    bot_token = os.getenv("BOT_TOKEN")
    data = dict(parse_qsl(init_data, keep_blank_values=True))
    user = json.loads(data["user"])

    telegram_id = verify_telegram_init_data(init_data)

    if str(user["id"]) != telegram_id:
        raise HTTPException(status_code=403, detail="Ошибка Telegram ID")

    return user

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
    seconds_passed = max(0, (now - last_time).total_seconds())

    regen_level = player["energy_regen_level"] or 0
    regen_seconds = max(15, 60 - regen_level * 10)

    energy_to_add = int(seconds_passed // regen_seconds)

    if energy_to_add > 0:
        max_energy = player["max_energy"] or 100
        new_energy = min(player["energy"] + energy_to_add, max_energy)

        if new_energy >= max_energy:
            new_update = now
        else:
            new_update = last_time + timedelta(
                seconds=energy_to_add * regen_seconds
            )

        connection.execute(
            """
            UPDATE players
            SET energy = ?,
                last_energy_update = ?
            WHERE username = ?
            """,
            (new_energy, new_update.isoformat(), player["username"])
        )


def restore_health(player, connection):
    now = datetime.now(timezone.utc)
    last_update = player["last_health_update"]

    if last_update is None:
        connection.execute(
            """
            UPDATE players
            SET last_health_update = ?
            WHERE username = ?
            """,
            (now.isoformat(), player["username"])
        )
        return

    last_time = datetime.fromisoformat(last_update)
    seconds_passed = max(0, (now - last_time).total_seconds())

    regen_level = player["health_regen_level"] or 0
    regen_seconds = max(15, 60 - regen_level * 10)

    health_to_add = int(seconds_passed // regen_seconds)

    if health_to_add > 0:
        max_health = player["max_health"] or 100
        new_health = min(player["health"] + health_to_add, max_health)

        if new_health >= max_health:
            new_update = now
        else:
            new_update = last_time + timedelta(
                seconds=health_to_add * regen_seconds
            )

        connection.execute(
            """
            UPDATE players
            SET health = ?,
                last_health_update = ?
            WHERE username = ?
            """,
            (new_health, new_update.isoformat(), player["username"])
        )


def add_experience(player, base_experience):
    bonus_level = player["experience_bonus_level"] or 0
    gained_experience = base_experience * (100 + bonus_level * 10) // 100

    new_experience = player["experience"] + gained_experience
    new_level = player["level"]

    while new_experience >= 100:
        new_experience -= 100
        new_level += 1

    return new_experience, new_level, gained_experience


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



def check_player_access(username, init_data):
    telegram_id = verify_telegram_init_data(init_data)

    if username != telegram_id:
        raise HTTPException(
            status_code=403,
            detail="Нельзя управлять чужим игроком"
        )

    connection = get_connection()

    try:
        now = datetime.now(timezone.utc).isoformat()

        ban = connection.execute(
            """
            SELECT reason, expires_at
            FROM banned_players
            WHERE username = ?
              AND unbanned_at IS NULL
            ORDER BY id DESC
            LIMIT 1
            """,
            (telegram_id,)
        ).fetchone()

        if ban:
            expires_at = ban["expires_at"]

            if expires_at is None or expires_at > now:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Ваш аккаунт заблокирован. "
                        f"Причина: {ban['reason']}"
                    )
                )

    finally:
        connection.close()

def ensure_taxi_destination_column(connection):
    """Добавляет поле маршрута для старых и новых баз данных."""
    if connection.is_postgres:
        connection.execute("""
            ALTER TABLE taxi_jobs
            ADD COLUMN IF NOT EXISTS destination TEXT
        """)
    else:
        columns = [
            row["name"]
            for row in connection.execute("PRAGMA table_info(taxi_jobs)").fetchall()
        ]
        if "destination" not in columns:
            connection.execute("ALTER TABLE taxi_jobs ADD COLUMN destination TEXT")


def get_active_taxi_job(connection, username):
    ensure_taxi_destination_column(connection)
    return connection.execute(
        "SELECT * FROM taxi_jobs WHERE username = ?",
        (username,)
    ).fetchone()


def block_during_taxi(connection, username):
    job = get_active_taxi_job(connection, username)
    if job:
        started_at = datetime.fromisoformat(job["started_at"])
        elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
        remaining = max(0, TAXI_TRIP_SECONDS - int(elapsed))
        raise HTTPException(
            status_code=400,
            detail=f"Ты выполняешь заказ такси. Осталось секунд: {remaining}. Сначала заверши поездку."
        )


def get_admin_role(telegram_id):
    connection = get_connection()

    try:
        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (str(telegram_id),)
        ).fetchone()

        if admin:
            return admin["role"]

        return None

    finally:
        connection.close()


def require_admin(init_data, allowed_roles):
    telegram_id = verify_telegram_init_data(init_data)
    role = get_admin_role(telegram_id)

    if role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail="Недостаточно прав"
        )

    return telegram_id, role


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

    connection = get_connection()

    try:
        ensure_taxi_destination_column(connection)
        connection.commit()
        connection.execute(
            """
            INSERT INTO admins (telegram_id, role, added_at)
            VALUES (?, ?, ?)
            ON CONFLICT (telegram_id)
            DO UPDATE SET role = 'owner'
            """,
            (
                "8716608050",
                "owner",
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.commit()

    finally:
        connection.close()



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
    check_player_access(username, x_telegram_init_data)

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


@app.post("/player/{username}/daily")
async def claim_daily_bonus(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    try:
        # Блокируем запись игрока до завершения операции
        if connection.is_postgres:
            player = connection.execute(
                """
                SELECT balance, daily_last_claim, daily_streak
                FROM players
                WHERE username = ?
                FOR UPDATE
                """,
                (username,)
            ).fetchone()
        else:
            connection.execute("BEGIN IMMEDIATE")
            player = connection.execute(
                """
                SELECT balance, daily_last_claim, daily_streak
                FROM players
                WHERE username = ?
                """,
                (username,)
            ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        now = datetime.now(timezone.utc)
        today = now.date()
        today_text = today.isoformat()

        last_claim = player["daily_last_claim"]

        if last_claim and last_claim[:10] == today_text:
            raise HTTPException(
                status_code=400,
                detail="Сегодня бонус уже получен. Возвращайся завтра!"
            )

        streak = player["daily_streak"] or 0

        if last_claim:
            last_date = datetime.fromisoformat(
                last_claim.replace("Z", "+00:00")
            ).date()

            if (today - last_date).days == 1:
                streak += 1
            else:
                streak = 1
        else:
            streak = 1

        reward = random.randint(100, 500)

        connection.execute(
            """
            UPDATE players
            SET balance = balance + ?,
                daily_last_claim = ?,
                daily_streak = ?
            WHERE username = ?
            """,
            (reward, now.isoformat(), streak, username)
        )

        connection.commit()

        return {
            "success": True,
            "reward": reward,
            "balance": player["balance"] + reward,
            "streak": streak,
            "message": f"Ты получил ежедневный бонус: {reward} монет!"
        }

    except Exception:
        connection.connection.rollback()
        raise

    finally:
        connection.close()



@app.post("/player/{username}/transfer")
async def transfer_coins(
    username: str,
    recipient: str = Body(..., embed=True),
    amount: int = Body(..., embed=True),
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1 or amount > 1_000_000:
        raise HTTPException(
            status_code=400,
            detail="Перевод должен быть от 1 до 1 000 000 монет"
        )

    if not isinstance(recipient, str):
        raise HTTPException(status_code=400, detail="Некорректный получатель")

    recipient = recipient.strip().lstrip("@").lower()

    if not recipient:
        raise HTTPException(status_code=400, detail="Укажи получателя")

    connection = get_connection()

    try:
        # Начинаем транзакцию и блокируем отправителя
        if connection.is_postgres:
            sender = connection.execute(
                """
                SELECT balance FROM players
                WHERE username = ?
                FOR UPDATE
                """,
                (username,)
            ).fetchone()
        else:
            connection.execute("BEGIN IMMEDIATE")
            sender = connection.execute(
                "SELECT balance FROM players WHERE username = ?",
                (username,)
            ).fetchone()

        if sender is None:
            raise HTTPException(status_code=404, detail="Ваш игрок не найден")

        if sender["balance"] < amount:
            raise HTTPException(status_code=400, detail="Недостаточно монет")

        if recipient.isdigit():
            target = connection.execute(
                "SELECT username FROM players WHERE username = ?",
                (recipient,)
            ).fetchone()
        else:
            target = connection.execute(
                """
                SELECT username FROM players
                WHERE LOWER(telegram_username) = ?
                """,
                (recipient,)
            ).fetchone()

        if target is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        target_id = target["username"]

        if target_id == username:
            raise HTTPException(
                status_code=400,
                detail="Нельзя переводить монеты самому себе"
            )

        debit = connection.execute(
            """
            UPDATE players
            SET balance = balance - ?
            WHERE username = ? AND balance >= ?
            """,
            (amount, username, amount)
        )

        if debit.rowcount != 1:
            raise HTTPException(status_code=400, detail="Недостаточно монет")

        credit = connection.execute(
            "UPDATE players SET balance = balance + ? WHERE username = ?",
            (amount, target_id)
        )

        if credit.rowcount != 1:
            raise HTTPException(status_code=404, detail="Не удалось зачислить монеты")

        updated_sender = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        connection.execute(
            """
            INSERT INTO player_transfers
            (sender, recipient, amount, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                username,
                target_id,
                amount,
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.commit()

        return {
            "success": True,
            "amount": amount,
            "balance": updated_sender["balance"],
            "message": f"Перевод {amount} монет выполнен!"
        }

    except Exception:
        connection.connection.rollback()
        raise

    finally:
        connection.close()



@app.get("/player/{username}")
async def get_player(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    telegram_user = get_telegram_user(x_telegram_init_data)
    telegram_username = telegram_user.get("username")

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

        if telegram_username:
            connection.execute(
                """
                UPDATE players
                SET telegram_username = ?
                WHERE username = ?
                """,
                (telegram_username.lower(), username)
            )
            connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        restore_energy(player, connection)
        restore_health(player, connection)
        connection.commit()

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        player = update_travel_status(player, connection)

        return dict(player)

    finally:
        connection.close()


@app.get("/player/{username}/vehicles")
async def get_vehicles(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)
    connection = get_connection()

    try:
        # Находим самую позднюю из отмеченных выбранными машин
        selected_rows = connection.execute(
            """
            SELECT vehicle_id
            FROM player_vehicles
            WHERE username = ? AND selected = 1
            ORDER BY purchased_at DESC
            """,
            (username,)
        ).fetchall()

        # Снимаем отметку со всех машин
        connection.execute(
            "UPDATE player_vehicles SET selected = 0 WHERE username = ?",
            (username,)
        )

        # Оставляем выбранной только одну
        if selected_rows:
            connection.execute(
                """
                UPDATE player_vehicles
                SET selected = 1
                WHERE username = ? AND vehicle_id = ?
                """,
                (username, selected_rows[0]["vehicle_id"])
            )

        connection.commit()

        owned = connection.execute(
            """
            SELECT vehicle_id, selected
            FROM player_vehicles
            WHERE username = ?
            """,
            (username,)
        ).fetchall()

        owned_ids = {row["vehicle_id"] for row in owned}
        selected_ids = {
            row["vehicle_id"] for row in owned if row["selected"]
        }

        return {
            "vehicles": [
                {
                    "id": vehicle_id,
                    **vehicle,
                    "owned": vehicle_id in owned_ids,
                    "selected": vehicle_id in selected_ids
                }
                for vehicle_id, vehicle in VEHICLES.items()
            ]
        }
    finally:
        connection.close()


@app.post("/player/{username}/vehicles/{vehicle_id}/buy")
async def buy_vehicle(
    username: str,
    vehicle_id: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    if vehicle_id not in VEHICLES:
        raise HTTPException(status_code=404, detail="Такой машины нет")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        if player["current_district"] != "Восточный район":
            raise HTTPException(
                status_code=403,
                detail="Автосалон находится в Восточном районе"
            )

        existing = connection.execute(
            """
            SELECT vehicle_id FROM player_vehicles
            WHERE username = ? AND vehicle_id = ?
            """,
            (username, vehicle_id)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Эта машина уже куплена"
            )

        vehicle = VEHICLES[vehicle_id]

        if player["balance"] < vehicle["price"]:
            raise HTTPException(
                status_code=400,
                detail="Недостаточно монет"
            )

        # Списываем деньги
        connection.execute(
            "UPDATE players SET balance = balance - ? WHERE username = ?",
            (vehicle["price"], username)
        )

        # Снимаем выбор со старой машины
        connection.execute(
            "UPDATE player_vehicles SET selected = 0 WHERE username = ?",
            (username,)
        )

        # Покупаем и выбираем новую машину
        connection.execute(
            """
            INSERT INTO player_vehicles
            (username, vehicle_id, purchased_at, selected)
            VALUES (?, ?, ?, 1)
            """,
            (username, vehicle_id, datetime.now(timezone.utc).isoformat())
        )

        connection.commit()

        return {
            "success": True,
            "message": f"Ты купил {vehicle['name']}! Теперь она выбрана."
        }

    finally:
        connection.close()


@app.post("/player/{username}/vehicles/{vehicle_id}/select")
async def select_vehicle(
    username: str,
    vehicle_id: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    try:
        owned = connection.execute(
            """
            SELECT vehicle_id FROM player_vehicles
            WHERE username = ? AND vehicle_id = ?
            """,
            (username, vehicle_id)
        ).fetchone()

        if not owned:
            raise HTTPException(status_code=400, detail="У тебя нет этой машины")

        connection.execute(
            "UPDATE player_vehicles SET selected = 0 WHERE username = ?",
            (username,)
        )
        connection.execute(
            """
            UPDATE player_vehicles SET selected = 1
            WHERE username = ? AND vehicle_id = ?
            """,
            (username, vehicle_id)
        )

        connection.commit()

        return {"success": True, "message": "Машина выбрана!"}
    finally:
        connection.close()

@app.post("/player/{username}/vehicles/{vehicle_id}/sell")
async def sell_vehicle(
    username: str,
    vehicle_id: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    if vehicle_id not in VEHICLES:
        raise HTTPException(status_code=404, detail="Такой машины нет")

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        if player["current_district"] != "Восточный район":
            raise HTTPException(
                status_code=403,
                detail="Продать машину можно только в Восточном районе"
            )

        owned = connection.execute(
            """
            SELECT vehicle_id, selected
            FROM player_vehicles
            WHERE username = ? AND vehicle_id = ?
            """,
            (username, vehicle_id)
        ).fetchone()

        if not owned:
            raise HTTPException(
                status_code=400,
                detail="У тебя нет этой машины"
            )

        vehicle = VEHICLES[vehicle_id]
        refund = vehicle["price"] * 60 // 100

        # Удаляем автомобиль
        connection.execute(
            """
            DELETE FROM player_vehicles
            WHERE username = ? AND vehicle_id = ?
            """,
            (username, vehicle_id)
        )

        # Возвращаем 60% стоимости
        connection.execute(
            "UPDATE players SET balance = balance + ? WHERE username = ?",
            (refund, username)
        )

        # Если продана выбранная машина, выбираем другую
        if owned["selected"]:
            connection.execute(
                "UPDATE player_vehicles SET selected = 0 WHERE username = ?",
                (username,)
            )

            next_vehicle = connection.execute(
                """
                SELECT vehicle_id
                FROM player_vehicles
                WHERE username = ?
                ORDER BY purchased_at DESC
                LIMIT 1
                """,
                (username,)
            ).fetchone()

            if next_vehicle:
                connection.execute(
                    """
                    UPDATE player_vehicles
                    SET selected = 1
                    WHERE username = ? AND vehicle_id = ?
                    """,
                    (username, next_vehicle["vehicle_id"])
                )

        connection.commit()

        return {
            "success": True,
            "refund": refund,
            "message": f"Машина {vehicle['name']} продана за {refund} монет!"
        }

    finally:
        connection.close()

@app.post("/player/{username}/travel")
async def start_travel(
    username: str,
    destination: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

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

        block_during_taxi(connection, username)
        player = update_travel_status(player, connection)

        if player["travel_destination"]:
            arrival_time = datetime.fromisoformat(player["travel_arrives_at"])
            remaining = max(
                0,
                int((arrival_time - datetime.now(timezone.utc)).total_seconds())
            )
            raise HTTPException(
                status_code=400,
                detail=f"Поездка уже началась! Осталось секунд: {remaining}"
            )

        if destination == player["current_district"]:
            raise HTTPException(
                status_code=400,
                detail="Ты уже находишься в этом районе"
            )

        # Определяем выбранную машину игрока
        selected = connection.execute(
            """
            SELECT vehicle_id
            FROM player_vehicles
            WHERE username = ? AND selected = 1
            """,
            (username,)
        ).fetchone()

        travel_seconds = TRAVEL_SECONDS

        if selected:
            vehicle = VEHICLES.get(selected["vehicle_id"])
            if vehicle:
                travel_seconds = vehicle["travel_seconds"]

        arrival_time = datetime.now(timezone.utc) + timedelta(
            seconds=travel_seconds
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


# Получить список улучшений и их цены
@app.get("/player/{username}/upgrades")
async def get_upgrades(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        player = update_travel_status(player, connection)

        result = []

        level_fields = {
            "max_health": "max_health",
            "max_energy": "max_energy",
            "health_regen": "health_regen_level",
            "energy_regen": "energy_regen_level",
            "experience_bonus": "experience_bonus_level"
        }

        for upgrade_id, upgrade in UPGRADES.items():
            level = player[level_fields[upgrade_id]] or 0

            result.append({
                "id": upgrade_id,
                "name": upgrade["name"],
                "description": upgrade["description"],
                "level": level,
                "price": upgrade["base_price"] * (level + 1)
            })

        return {
            "player": dict(player),
            "upgrades": result
        }

    finally:
        connection.close()


# Купить один уровень улучшения
@app.post("/player/{username}/upgrade/{upgrade_type}")
async def buy_upgrade(
    username: str,
    upgrade_type: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    if upgrade_type not in UPGRADES:
        raise HTTPException(status_code=400, detail="Такого улучшения нет")

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        player = update_travel_status(player, connection)

        if player["current_district"] != "Северный район":
            raise HTTPException(
                status_code=403,
                detail="Магазин улучшений находится в Северном районе"
            )

        if player["travel_destination"]:
            raise HTTPException(
                status_code=400,
                detail="Нельзя покупать улучшения во время поездки"
            )

        level_fields = {
            "max_health": "max_health",
            "max_energy": "max_energy",
            "health_regen": "health_regen_level",
            "energy_regen": "energy_regen_level",
            "experience_bonus": "experience_bonus_level"
        }

        level = player[level_fields[upgrade_type]] or 0
        price = UPGRADES[upgrade_type]["base_price"] * (level + 1)

        if player["balance"] < price:
            raise HTTPException(
                status_code=400,
                detail=f"Не хватает монет. Нужно: {price}"
            )

      
        if upgrade_type == "max_health":
            if connection.is_postgres:
                connection.execute(
                    """
                    UPDATE players
                    SET balance = balance - ?,
                        max_health = max_health + 20,
                        health = LEAST(health + 20, max_health + 20)
                    WHERE username = ?
                    """,
                    (price, username)
                )
            else:
                connection.execute(
                    """
                    UPDATE players
                    SET balance = balance - ?,
                        max_health = max_health + 20,
                        health = MIN(health + 20, max_health + 20)
                    WHERE username = ?
                    """,
                    (price, username)
                )

        elif upgrade_type == "max_energy":
            if connection.is_postgres:
                connection.execute(
                    """
                    UPDATE players
                    SET balance = balance - ?,
                        max_energy = max_energy + 20,
                        energy = LEAST(energy + 20, max_energy + 20)
                    WHERE username = ?
                    """,
                    (price, username)
                )
            else:
                connection.execute(
                    """
                    UPDATE players
                    SET balance = balance - ?,
                        max_energy = max_energy + 20,
                        energy = MIN(energy + 20, max_energy + 20)
                    WHERE username = ?
                    """,
                    (price, username)
                )

        elif upgrade_type == "health_regen":
            connection.execute(
                """
                UPDATE players
                SET balance = balance - ?,
                    health_regen_level = health_regen_level + 1
                WHERE username = ?
                """,
                (price, username)
            )

        elif upgrade_type == "energy_regen":
            connection.execute(
                """
                UPDATE players
                SET balance = balance - ?,
                    energy_regen_level = energy_regen_level + 1
                WHERE username = ?
                """,
                (price, username)
            )

        elif upgrade_type == "experience_bonus":
            connection.execute(
                """
                UPDATE players
                SET balance = balance - ?,
                    experience_bonus_level = experience_bonus_level + 1
                WHERE username = ?
                """,
                (price, username)
            )

        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        new_level = updated_player[level_fields[upgrade_type]]

        return {
            "message": "Улучшение куплено!",
            "upgrade": upgrade_type,
            "level": new_level,
            "paid": price,
            "player": dict(updated_player)
        }

    finally:
        connection.close()



@app.post("/player/{username}/work")
async def work(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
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

        new_experience, new_level, gained_experience = add_experience(
            player, 10
        )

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

        return {
            **dict(updated_player),
            "gained_experience": gained_experience
        }

    finally:
        connection.close()


@app.post("/player/{username}/farm")
async def finish_farm(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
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

        new_experience, new_level, gained_experience = add_experience(
            player, 20
        )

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

        return {
            **dict(updated_player),
            "gained_experience": gained_experience
        }

    finally:
        connection.close()


@app.post("/player/{username}/rest")
async def rest(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        max_energy = player["max_energy"] or 100

        if connection.is_postgres:
            connection.execute(
                """
                UPDATE players
                SET energy = LEAST(energy + 10, ?),
                    last_energy_update = ?
                WHERE username = ?
                """,
                (max_energy, datetime.now(timezone.utc).isoformat(), username)
            )
        else:
            connection.execute(
                """
                UPDATE players
                SET energy = MIN(energy + 10, ?),
                    last_energy_update = ?
                WHERE username = ?
                """,
                (max_energy, datetime.now(timezone.utc).isoformat(), username)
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
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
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
        gained_experience = 0

        if mined_ore >= 10:
            mined_ore = 0
            reward = 200

            new_experience, new_level, gained_experience = add_experience(
                player, 15
            )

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
            "reward": reward,
            "gained_experience": gained_experience
        }

    finally:
        connection.close()


@app.post("/player/{username}/casino/spin")
async def casino_spin(
    username: str,
    bet: int,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    if bet < CASINO_MIN_BET or bet > CASINO_MAX_BET:
        raise HTTPException(
            status_code=400,
            detail="Ставка должна быть от 100 до 10000 монет"
        )

    if bet % 100 != 0:
        raise HTTPException(
            status_code=400,
            detail="Ставка должна быть кратна 100"
        )

    connection = get_connection()

    # Во время заказа такси другие действия недоступны.

    try:
        block_during_taxi(connection, username)
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        player = update_travel_status(player, connection)

        if player["current_district"] != "Западный район":
            raise HTTPException(
                status_code=403,
                detail="Казино находится в Западном районе"
            )

        if player["travel_destination"]:
            raise HTTPException(
                status_code=400,
                detail="Нельзя играть во время поездки"
            )

        cursor = connection.execute(
            """
            UPDATE players
            SET balance = balance - ?
            WHERE username = ? AND balance >= ?
            """,
            (bet, username, bet)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=400,
                detail="Недостаточно монет для ставки"
            )

        symbols = [
            random.choice(CASINO_SYMBOLS)
            for _ in range(3)
        ]

        payout = 0

        if symbols[0] == symbols[1] == symbols[2]:
            payout = bet * CASINO_MULTIPLIERS[symbols[0]]

            connection.execute(
                """
                UPDATE players
                SET balance = balance + ?
                WHERE username = ?
                """,
                (payout, username)
            )

        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return {
            "symbols": symbols,
            "bet": bet,
            "payout": payout,
            "net": payout - bet,
            "balance": updated_player["balance"],
            "win": payout > 0
        }

    finally:
        connection.close()


@app.post("/admin/players/{target_id}/balance")
async def admin_change_balance(
    target_id: str,
    action: str,
    amount: int = 0,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    admin_id, role = require_admin(
        x_telegram_init_data,
        ["owner", "admin"]
    )

    if action not in ["give", "take", "reset"]:
        raise HTTPException(
            status_code=400,
            detail="Неизвестное действие"
        )

    if action in ["give", "take"] and amount <= 0:
        raise HTTPException(
            status_code=400,
            detail="Количество монет должно быть больше нуля"
        )

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (target_id,)
        ).fetchone()

        if not player:
            raise HTTPException(
                status_code=404,
                detail="Игрок не найден"
            )

        old_balance = player["balance"]

        if action == "give":
            connection.execute(
                "UPDATE players SET balance = balance + ? WHERE username = ?",
                (amount, target_id)
            )
            log_amount = amount

        elif action == "take":
            if old_balance < amount:
                raise HTTPException(
                    status_code=400,
                    detail="У игрока недостаточно монет"
                )

            connection.execute(
                "UPDATE players SET balance = balance - ? WHERE username = ?",
                (amount, target_id)
            )
            log_amount = amount

        else:
            connection.execute(
                "UPDATE players SET balance = 0 WHERE username = ?",
                (target_id,)
            )
            log_amount = old_balance

        updated = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (target_id,)
        ).fetchone()

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                admin_id,
                action,
                target_id,
                log_amount,
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.commit()

        return {
            "success": True,
            "target_id": target_id,
            "old_balance": old_balance,
            "new_balance": updated["balance"]
        }

    finally:
        connection.close()


@app.post("/admin/moderators/{target_id}")
async def add_moderator(
    target_id: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    owner_id, role = require_admin(
        x_telegram_init_data,
        ["owner"]
    )

    if target_id == owner_id:
        raise HTTPException(
            status_code=400,
            detail="Владелец уже имеет максимальные права"
        )

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target_id,)
        ).fetchone()

        if existing and existing["role"] == "owner":
            raise HTTPException(
                status_code=403,
                detail="Нельзя изменить права владельца"
            )

        connection.execute(
            """
            INSERT INTO admins (telegram_id, role, added_at)
            VALUES (?, 'moderator', ?)
            ON CONFLICT (telegram_id)
            DO UPDATE SET role = 'moderator'
            """,
            (
                target_id,
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                owner_id,
                "add_moderator",
                target_id,
                0,
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.commit()

        return {"success": True, "message": "Модератор назначен"}

    finally:
        connection.close()


@app.delete("/admin/moderators/{target_id}")
async def remove_moderator(
    target_id: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    owner_id, role = require_admin(
        x_telegram_init_data,
        ["owner"]
    )

    if target_id == owner_id:
        raise HTTPException(
            status_code=400,
            detail="Нельзя удалить самого владельца"
        )

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target_id,)
        ).fetchone()

        if not existing:
            raise HTTPException(
                status_code=404,
                detail="Администратор не найден"
            )

        if existing["role"] == "owner":
            raise HTTPException(
                status_code=403,
                detail="Нельзя удалить владельца"
            )

        connection.execute(
            "DELETE FROM admins WHERE telegram_id = ?",
            (target_id,)
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                owner_id,
                "remove_moderator",
                target_id,
                0,
                datetime.now(timezone.utc).isoformat()
            )
        )

        connection.commit()

        return {"success": True, "message": "Права сняты"}

    finally:
        connection.close()


@app.get("/admin/me")
async def admin_me(
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    telegram_id = verify_telegram_init_data(x_telegram_init_data)
    role = get_admin_role(telegram_id)

    return {
        "telegram_id": telegram_id,
        "role": role
    }


# =====================================
# РУЛЕТКА И БЛЭКДЖЕК
# =====================================

ROULETTE_RED = {
    1, 3, 5, 7, 9, 12, 14, 16, 18,
    19, 21, 23, 25, 27, 30, 32, 34, 36
}

BLACKJACK_MIN_BET = 100
BLACKJACK_MAX_BET = 10000


def check_casino_player(username, connection):
    block_during_taxi(connection, username)
    player = connection.execute(
        "SELECT * FROM players WHERE username = ?",
        (username,)
    ).fetchone()

    if player is None:
        raise HTTPException(status_code=404, detail="Игрок не найден")

    player = update_travel_status(player, connection)

    if player["current_district"] != "Западный район":
        raise HTTPException(
            status_code=403,
            detail="Казино находится в Западном районе"
        )

    if player["travel_destination"]:
        raise HTTPException(
            status_code=400,
            detail="Нельзя играть во время поездки"
        )

    return player


def validate_casino_bet(bet):
    if bet < 100 or bet > 10000 or bet % 100 != 0:
        raise HTTPException(
            status_code=400,
            detail="Ставка должна быть от 100 до 10000 и кратна 100"
        )


# -------------------------------------
# РУЛЕТКА
# -------------------------------------

@app.post("/player/{username}/casino/roulette")
async def roulette(
    username: str,
    bet: int,
    bet_type: str,
    bet_value: int = -1,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)
    validate_casino_bet(bet)

    allowed_types = ["red", "black", "even", "odd", "number"]

    if bet_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Неизвестный тип ставки"
        )

    if bet_type == "number" and not 0 <= bet_value <= 36:
        raise HTTPException(
            status_code=400,
            detail="Выбери число от 0 до 36"
        )

    connection = get_connection()

    try:
        player = check_casino_player(username, connection)

        cursor = connection.execute(
            """
            UPDATE players
            SET balance = balance - ?
            WHERE username = ? AND balance >= ?
            """,
            (bet, username, bet)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=400,
                detail="Недостаточно монет"
            )

        number = random.SystemRandom().randint(0, 36)

        if number == 0:
            color = "green"
        elif number in ROULETTE_RED:
            color = "red"
        else:
            color = "black"

        won = False
        multiplier = 0

        if bet_type == "red" and color == "red":
            won = True
            multiplier = 2

        elif bet_type == "black" and color == "black":
            won = True
            multiplier = 2

        elif bet_type == "even" and number != 0 and number % 2 == 0:
            won = True
            multiplier = 2

        elif bet_type == "odd" and number % 2 == 1:
            won = True
            multiplier = 2

        elif bet_type == "number" and number == bet_value:
            won = True
            multiplier = 36

        payout = bet * multiplier if won else 0

        if payout:
            connection.execute(
                """
                UPDATE players
                SET balance = balance + ?
                WHERE username = ?
                """,
                (payout, username)
            )

        connection.commit()

        updated = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return {
            "number": number,
            "color": color,
            "bet": bet,
            "bet_type": bet_type,
            "bet_value": bet_value if bet_type == "number" else None,
            "win": won,
            "multiplier": multiplier,
            "payout": payout,
            "net": payout - bet,
            "balance": updated["balance"]
        }

    finally:
        connection.close()


# -------------------------------------
# БЛЭКДЖЕК: ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# -------------------------------------

def ensure_blackjack_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS blackjack_games (
            username TEXT PRIMARY KEY,
            bet INTEGER NOT NULL,
            player_cards TEXT NOT NULL,
            dealer_cards TEXT NOT NULL,
            deck TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    if connection.is_postgres:
        connection.execute("""
            ALTER TABLE blackjack_games
            ADD COLUMN IF NOT EXISTS deck TEXT
        """)
    else:
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(blackjack_games)"
            ).fetchall()
        ]

        if "deck" not in columns:
            connection.execute(
                "ALTER TABLE blackjack_games ADD COLUMN deck TEXT"
            )

    connection.execute("""
        UPDATE blackjack_games
        SET deck = '[]'
        WHERE deck IS NULL
    """)


def blackjack_deck():
    suits = ["♠", "♥", "♦", "♣"]
    ranks = [
        "2", "3", "4", "5", "6", "7",
        "8", "9", "10", "J", "Q", "K", "A"
    ]

    deck = [
        {"rank": rank, "suit": suit}
        for suit in suits
        for rank in ranks
    ]

    random.SystemRandom().shuffle(deck)
    return deck


def blackjack_card_value(card):
    rank = card["rank"]

    if rank in ["J", "Q", "K"]:
        return 10

    if rank == "A":
        return 11

    return int(rank)


def blackjack_score(cards):
    score = sum(blackjack_card_value(card) for card in cards)
    aces = sum(1 for card in cards if card["rank"] == "A")

    while score > 21 and aces:
        score -= 10
        aces -= 1

    return score


def blackjack_draw(deck, cards):
    if not deck:
        deck.extend(blackjack_deck())

    cards.append(deck.pop())


def blackjack_response(player_cards, dealer_cards, status, bet, payout=0):
    return {
        "player_cards": player_cards,
        "dealer_cards": dealer_cards,
        "player_score": blackjack_score(player_cards),
        "dealer_score": blackjack_score(dealer_cards),
        "status": status,
        "bet": bet,
        "payout": payout
    }


# -------------------------------------
# НАЧАТЬ БЛЭКДЖЕК
# -------------------------------------

@app.post("/player/{username}/casino/blackjack/start")
async def blackjack_start(
    username: str,
    bet: int,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)
    validate_casino_bet(bet)

    connection = get_connection()

    try:
        ensure_blackjack_table(connection)

        player = check_casino_player(username, connection)

        existing = connection.execute(
            "SELECT * FROM blackjack_games WHERE username = ?",
            (username,)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=400,
                detail="Сначала закончи предыдущую партию"
            )

        cursor = connection.execute(
            """
            UPDATE players
            SET balance = balance - ?
            WHERE username = ? AND balance >= ?
            """,
            (bet, username, bet)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=400,
                detail="Недостаточно монет"
            )

        deck = blackjack_deck()

        player_cards = []
        dealer_cards = []

        blackjack_draw(deck, player_cards)
        blackjack_draw(deck, dealer_cards)
        blackjack_draw(deck, player_cards)
        blackjack_draw(deck, dealer_cards)

        player_score = blackjack_score(player_cards)
        dealer_score = blackjack_score(dealer_cards)

        status = "playing"
        payout = 0

        if player_score == 21 and dealer_score == 21:
            status = "push"
            payout = bet

        elif player_score == 21:
            status = "blackjack"
            payout = bet * 5 // 2

        elif dealer_score == 21:
            status = "dealer_blackjack"

        if status != "playing":
            if payout:
                connection.execute(
                    "UPDATE players SET balance = balance + ? WHERE username = ?",
                    (payout, username)
                )

            connection.commit()

            updated = connection.execute(
                "SELECT balance FROM players WHERE username = ?",
                (username,)
            ).fetchone()

            return {
                **blackjack_response(
                    player_cards,
                    dealer_cards,
                    status,
                    bet,
                    payout
                ),
                "balance": updated["balance"]
            }

        connection.execute(
                       """
            INSERT INTO blackjack_games
            (username, bet, player_cards, dealer_cards, deck, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'playing', ?)
            """,
            (
                username,
                bet,
                json.dumps(player_cards),
                json.dumps(dealer_cards),
                json.dumps(deck),
                datetime.now(timezone.utc).isoformat()
            )
        )
        connection.commit()

        return {
            **blackjack_response(
                player_cards,
                [dealer_cards[0]],
                "playing",
                bet
            ),
            "balance": player["balance"] - bet
        }

    finally:
        connection.close()


# -------------------------------------
# ВЗЯТЬ КАРТУ
# -------------------------------------

@app.post("/player/{username}/casino/blackjack/hit")
async def blackjack_hit(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    try:
        ensure_blackjack_table(connection)
        check_casino_player(username, connection)

        game = connection.execute(
            "SELECT * FROM blackjack_games WHERE username = ?",
            (username,)
        ).fetchone()

        if not game or game["status"] != "playing":
            raise HTTPException(
                status_code=400,
                detail="Нет активной партии"
            )

        player_cards = json.loads(game["player_cards"])
        dealer_cards = json.loads(game["dealer_cards"])
        deck = json.loads(game["deck"])

        blackjack_draw(deck, player_cards)

        score = blackjack_score(player_cards)

        if score > 21:
            connection.execute(
                "DELETE FROM blackjack_games WHERE username = ?",
                (username,)
            )
            connection.commit()

            updated = connection.execute(
                "SELECT balance FROM players WHERE username = ?",
                (username,)
            ).fetchone()

            return {
                **blackjack_response(
                    player_cards,
                    dealer_cards,
                    "bust",
                    game["bet"]
                ),
                "balance": updated["balance"]
            }

        connection.execute(
            """
            UPDATE blackjack_games
            SET player_cards = ?, deck = ?
            WHERE username = ?
            """,
            (json.dumps(player_cards), json.dumps(deck), username)
        )

        connection.commit()

        return blackjack_response(
            player_cards,
            [dealer_cards[0]],
            "playing",
            game["bet"]
        )

    finally:
        connection.close()

# -------------------------------------
# ОСТАНОВИТЬСЯ И ЗАВЕРШИТЬ БЛЭКДЖЕК
# -------------------------------------

@app.post("/player/{username}/casino/blackjack/stand")
async def blackjack_stand(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)

    connection = get_connection()

    try:
        ensure_blackjack_table(connection)
        check_casino_player(username, connection)

        game = connection.execute(
            "SELECT * FROM blackjack_games WHERE username = ?",
            (username,)
        ).fetchone()

        if not game or game["status"] != "playing":
            raise HTTPException(
                status_code=400,
                detail="Нет активной партии"
            )

        player_cards = json.loads(game["player_cards"])
        dealer_cards = json.loads(game["dealer_cards"])
        deck = json.loads(game["deck"])
        bet = game["bet"]

        while blackjack_score(dealer_cards) < 17:
            blackjack_draw(deck, dealer_cards)

        player_score = blackjack_score(player_cards)
        dealer_score = blackjack_score(dealer_cards)

        if dealer_score > 21 or player_score > dealer_score:
            status = "win"
            payout = bet * 2

        elif player_score == dealer_score:
            status = "push"
            payout = bet

        else:
            status = "lose"
            payout = 0

        connection.execute(
            "DELETE FROM blackjack_games WHERE username = ?",
            (username,)
        )

        if payout:
            connection.execute(
                """
                UPDATE players
                SET balance = balance + ?
                WHERE username = ?
                """,
                (payout, username)
            )

        connection.commit()

        updated = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (username,)
        ).fetchone()

        return {
            **blackjack_response(
                player_cards,
                dealer_cards,
                status,
                bet,
                payout
            ),
            "balance": updated["balance"]
        }

    finally:
        connection.close()


# =====================================
# РАБОТА ТАКСИСТА
# =====================================

TAXI_TRIP_SECONDS = 40
TAXI_ENERGY_COST = 6


@app.post("/player/{username}/taxi/start")
async def start_taxi_job(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)
    connection = get_connection()

    try:
        ensure_taxi_destination_column(connection)
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?", (username,)
        ).fetchone()
        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        player = update_travel_status(player, connection)
        if player["travel_destination"]:
            raise HTTPException(
                status_code=400,
                detail="Нельзя брать заказ во время обычной поездки между районами"
            )

        existing_job = get_active_taxi_job(connection, username)
        if existing_job:
            started_at_old = datetime.fromisoformat(existing_job["started_at"])
            elapsed_old = (datetime.now(timezone.utc) - started_at_old).total_seconds()
            remaining_old = max(0, TAXI_TRIP_SECONDS - int(elapsed_old))
            if remaining_old > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Заказ уже выполняется. Осталось секунд: {remaining_old}"
                )
            raise HTTPException(
                status_code=400,
                detail="Заказ завершён по времени. Забери награду кнопкой завершения поездки."
            )

        restore_energy(player, connection)
        connection.commit()
        player = connection.execute(
            "SELECT * FROM players WHERE username = ?", (username,)
        ).fetchone()

        cursor = connection.execute(
            """UPDATE players
               SET energy = energy - ?, last_energy_update = ?
               WHERE username = ? AND energy >= ?""",
            (TAXI_ENERGY_COST, datetime.now(timezone.utc).isoformat(), username, TAXI_ENERGY_COST)
        )
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=400,
                detail="Недостаточно энергии. Для заказа нужно 6 единиц."
            )

        possible_destinations = [
            district for district in DISTRICTS
            if district != player["current_district"]
        ]
        destination = random.choice(possible_destinations)
        started_at = datetime.now(timezone.utc)
        reward = random.randint(300, 800)

        connection.execute(
            """INSERT INTO taxi_jobs (username, started_at, reward, destination)
               VALUES (?, ?, ?, ?)""",
            (username, started_at.isoformat(), reward, destination)
        )
        connection.commit()

        return {
            "success": True,
            "message": "Заказ принят! Поехали!",
            "duration": TAXI_TRIP_SECONDS,
            "started_at": started_at.isoformat(),
            "destination": destination,
            "energy_cost": TAXI_ENERGY_COST,
            "energy": player["energy"] - TAXI_ENERGY_COST
        }
    finally:
        connection.close()


@app.post("/player/{username}/taxi/finish")
async def finish_taxi_job(
    username: str,
    x_telegram_init_data: str = Header(..., alias="X-Telegram-Init-Data")
):
    check_player_access(username, x_telegram_init_data)
    connection = get_connection()

    try:
        ensure_taxi_destination_column(connection)
        job = get_active_taxi_job(connection, username)
        if job is None:
            raise HTTPException(status_code=400, detail="У тебя нет активного заказа такси")

        started_at = datetime.fromisoformat(job["started_at"])
        elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
        remaining = max(0, TAXI_TRIP_SECONDS - int(elapsed))
        if elapsed < TAXI_TRIP_SECONDS:
            raise HTTPException(
                status_code=400,
                detail=f"Поездка ещё не завершена. Осталось секунд: {remaining}"
            )

        player = connection.execute(
            "SELECT * FROM players WHERE username = ?", (username,)
        ).fetchone()
        if player is None:
            raise HTTPException(status_code=404, detail="Игрок не найден")

        destination = job["destination"]
        if not destination or destination not in DISTRICTS:
            destination = random.choice([
                district for district in DISTRICTS
                if district != player["current_district"]
            ])

        reward = job["reward"]
        new_experience, new_level, gained_experience = add_experience(player, 20)

        cursor = connection.execute(
            "DELETE FROM taxi_jobs WHERE username = ? AND started_at = ?",
            (username, job["started_at"])
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=400, detail="Этот заказ уже был завершён")

        connection.execute(
            """UPDATE players
               SET current_district = ?, travel_destination = NULL,
                   travel_arrives_at = NULL, balance = balance + ?,
                   experience = ?, level = ?
               WHERE username = ?""",
            (destination, reward, new_experience, new_level, username)
        )
        connection.commit()

        updated_player = connection.execute(
            "SELECT * FROM players WHERE username = ?", (username,)
        ).fetchone()
        return {
            "success": True,
            "message": "Поездка завершена! Ты прибыл в новый район.",
            "reward": reward,
            "gained_experience": gained_experience,
            "destination": destination,
            "player": dict(updated_player)
        }
    finally:
        connection.close()
