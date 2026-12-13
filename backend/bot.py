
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
                KeyboardButton(text="🎮 Играть"),
                KeyboardButton(text="🛠 Поддержка")
            ]
        ],
        resize_keyboard=True
    )


@dp.message(CommandStart())
async def start(message: Message):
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


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
