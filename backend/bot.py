
import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

from database import get_connection

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("Не найден токен BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()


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

    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎮 Открыть игру")],
            [KeyboardButton(text="🛠 Поддержка (скоро будет)")]
        ],
        resize_keyboard=True
    )

    await message.answer(
        "🌾 Добро пожаловать в Бот Фармилка!\n\n"
        "Здесь тебя ждёт собственная ферма, "
        "заработок монет, прокачка и новые возможности!\n\n"
        "Нажми кнопку ниже, чтобы начать!",
        reply_markup=keyboard
    )


@dp.message(lambda message: message.text == "🛠 Поддержка (скоро будет)")
async def support(message: Message):
    await message.answer("🛠 Поддержка скоро появится! Следи за обновлениями ❤️")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

