
import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    ReplyKeyboardMarkup,
    KeyboardButton
)

from database import get_connection
from group_features.handlers import register_group_handlers

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("Не найден токен BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

GAME_URL = "https://bot-farmila-production.up.railway.app"
SUPPORT_URL = "https://t.me/bot0farmila_bot"


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🎮 Играть")
            ],
            [
                KeyboardButton(text="🛠 Поддержка"),
                KeyboardButton(text="➕ Добавить бота в чат")
            ]
        ],
        resize_keyboard=True
    )

@dp.message(CommandStart())
async def start(message: Message):
    # В группах не показываем меню
    if message.chat.type != "private":
        return

    username = str(message.from_user.id)

    connection = get_connection()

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

    connection.close()

    await message.answer(
        "🌾 Добро пожаловать в Бот Фармилка!\n\n"
        "🎮 Нажми «Играть», чтобы открыть свою ферму.\n"
        "🛠 Если нужна помощь — нажми «Поддержка».",
        reply_markup=main_keyboard()
    )


@dp.message(lambda message: message.text == "🎮 Играть")
async def play(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎮 Открыть игру",
                    web_app=WebAppInfo(url=GAME_URL)
                )
            ]
        ]
    )

    await message.answer(
        "🌾 Твоя ферма уже ждёт тебя!",
        reply_markup=keyboard
    )


@dp.message(lambda message: message.text == "🛠 Поддержка")
async def support(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🛠 Перейти в поддержку",
                    url=SUPPORT_URL
                )
            ]
        ]
    )

    await message.answer(
        "Если нужна помощь, наша команда поддержки здесь:",
        reply_markup=keyboard
    )

@dp.message(lambda message: message.text == "➕ Добавить бота в чат")
async def add_bot_to_group(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="➕ Добавить Farmila в группу",
                    url="https://t.me/FarmilaGamebot?startgroup=true"
                )
            ]
        ]
    )

    await message.answer(
        "Добавь Farmila в свою группу и выдай боту права администратора, "
        "чтобы он мог модерировать чат.",
        reply_markup=keyboard
    )

async def main():
    register_group_handlers(dp)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
