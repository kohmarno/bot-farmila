
import os
import asyncio
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

from database import get_connection

OWNER_ID = "8716608050"

bot = Bot(token=os.getenv("ADMIN_BOT_TOKEN", ""))
dp = Dispatcher()


def get_admin_role(telegram_id):
    connection = get_connection()

    try:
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


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="👥 Игроки",
                callback_data="players:0"
            )
        ],
        [
            InlineKeyboardButton(
                text="💰 Управление балансом",
                callback_data="balance"
            )
        ],
        [
            InlineKeyboardButton(
                text="⭐ Уровни и опыт",
                callback_data="levels"
            )
        ],
        [
            InlineKeyboardButton(
                text="🚫 Блокировки",
                callback_data="bans"
            )
        ],
        [
            InlineKeyboardButton(
                text="🛡️ Администрация",
                callback_data="staff"
            )
        ],
        [
            InlineKeyboardButton(
                text="📜 История действий",
                callback_data="logs"
            )
        ],
        [
            InlineKeyboardButton(
                text="📊 Статистика",
                callback_data="stats"
            )
        ]
    ])


async def check_access(event):
    telegram_id = str(event.from_user.id)
    role = get_admin_role(telegram_id)

    if role is None:
        text = (
            "⛔ Тебе здесь нечего делать.\n"
            "Этот бот предназначен только для администрации."
        )

        if isinstance(event, CallbackQuery):
            await event.answer("⛔ Доступ запрещён", show_alert=True)
        else:
            await event.answer(text)

        return None

    return role


@dp.message(CommandStart())
async def start(message: Message):
    role = await check_access(message)

    if role is None:
        return

    roles = {
        "owner": "👑 Владелец",
        "admin": "🛡️ Администратор",
        "moderator": "🔧 Модератор"
    }

    await message.answer(
        "🏢 FARMILA ADMIN\n\n"
        f"Твоя роль: {roles.get(role, role)}\n\n"
        "Выбери нужный раздел:",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "menu")
async def back_to_menu(callback: CallbackQuery):
    role = await check_access(callback)

    if role is None:
        return

    await callback.message.edit_text(
        "🏢 FARMILA ADMIN\n\nВыбери нужный раздел:",
        reply_markup=main_menu()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("players:"))
async def show_players(callback: CallbackQuery):
    role = await check_access(callback)

    if role is None:
        return

    page = int(callback.data.split(":")[1])
    limit = 10
    offset = page * limit

    connection = get_connection()

    try:
        total = connection.execute(
            "SELECT COUNT(*) AS total FROM players"
        ).fetchone()["total"]

        players = connection.execute(
            """
            SELECT username, balance, level
            FROM players
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset)
        ).fetchall()

    finally:
        connection.close()

    text = f"👥 ИГРОКИ\nВсего игроков: {total}\n\n"

    if not players:
        text += "Игроков на этой странице нет."
    else:
        for player in players:
            text += (
                f"👤 ID: {player['username']}\n"
                f"💰 Баланс: {player['balance']:,}\n"
                f"⭐ Уровень: {player['level']}\n"
                "──────────────\n"
            )

    buttons = []

    navigation = []

    if page > 0:
        navigation.append(
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"players:{page - 1}"
            )
        )

    if offset + limit < total:
        navigation.append(
            InlineKeyboardButton(
                text="Вперёд ➡️",
                callback_data=f"players:{page + 1}"
            )
        )

    if navigation:
        buttons.append(navigation)

    buttons.append([
        InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await callback.message.edit_text(
        text,
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data.in_({
    "balance", "levels", "bans", "staff", "logs", "stats"
}))
async def coming_soon(callback: CallbackQuery):
    role = await check_access(callback)

    if role is None:
        return

    sections = {
        "balance": "💰 Управление балансом",
        "levels": "⭐ Уровни и опыт",
        "bans": "🚫 Блокировки",
        "staff": "🛡️ Управление администрацией",
        "logs": "📜 История действий",
        "stats": "📊 Статистика"
    }

    await callback.answer(
        f"{sections[callback.data]} — скоро появится!",
        show_alert=True
    )


async def main():
    if not bot.token:
        raise RuntimeError("Не задан ADMIN_BOT_TOKEN")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
