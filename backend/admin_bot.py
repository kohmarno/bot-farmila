
import asyncio
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

from database import get_connection

OWNER_ID = "8716608050"

bot = Bot(token=__import__("os").getenv("ADMIN_BOT_TOKEN", ""))
dp = Dispatcher()


def get_admin_role(telegram_id):
    connection = get_connection()

    try:
        # Автоматически регистрируем владельца.
        if telegram_id == OWNER_ID:
            connection.execute(
                """
                INSERT INTO admins (telegram_id, role, added_at)
                VALUES (?, 'owner', ?)
                ON CONFLICT (telegram_id) DO NOTHING
                """,
                (OWNER_ID, datetime.now(timezone.utc).isoformat())
            )
            connection.commit()

        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (telegram_id,)
        ).fetchone()

        return admin["role"] if admin else None

    finally:
        connection.close()


@dp.message(CommandStart())
async def start(message: Message):
    telegram_id = str(message.from_user.id)
    role = get_admin_role(telegram_id)

    if role is None:
        await message.answer(
            "⛔ Тебе здесь нечего делать.\n"
            "Этот бот предназначен только для администрации."
        )
        return

    if role == "owner":
        role_name = "👑 Владелец"
    elif role == "admin":
        role_name = "🛡 Администратор"
    else:
        role_name = "🔧 Модератор"

    await message.answer(
        f"Добро пожаловать в Farmila Admin!\n\n"
        f"Твоя роль: {role_name}\n\n"
        "🔐 Доступ разрешён.\n"
        "Панель управления скоро появится здесь."
    )


async def main():
    if not bot.token:
        raise RuntimeError("Не задан ADMIN_BOT_TOKEN в Railway")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
