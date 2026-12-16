
import os
import asyncio

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

TOKEN = os.getenv("TEST_BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "Привет! Я Farmila Test 🤖\n\n"
        "Я тестовый бот для управления Telegram-группами.\n"
        "Скоро здесь появятся инструменты модерации!"
    )


async def main():
    if not TOKEN:
        raise RuntimeError("Не задан TEST_BOT_TOKEN")

    print("Farmila Test запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
