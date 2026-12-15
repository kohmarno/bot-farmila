
import re
import random
import time
from collections import defaultdict, deque

from datetime import datetime, timedelta, timezone
from aiogram import Dispatcher
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from .database import (
    init_db, get_group, set_group_value, add_warning, get_warnings,
    clear_warnings, add_filter, remove_filter, get_filters,
    count_message, get_stats
)

recent_messages = defaultdict(lambda: deque(maxlen=8))

LINK_RE = re.compile(
    r"(https?://|www\.|t\.me/|telegram\.me/)",
    re.IGNORECASE
)


def is_group(message: Message) -> bool:
    return message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP)


async def is_admin(message: Message) -> bool:
    if not message.from_user or not is_group(message):
        return False

    try:
        member = await message.bot.get_chat_member(
            message.chat.id,
            message.from_user.id
        )
        return member.status in ("administrator", "creator")
    except (TelegramBadRequest, TelegramForbiddenError):
        return False


async def require_admin(message: Message) -> bool:
    if not is_group(message):
        await message.answer("Эта команда работает только в группе.")
        return False

    if not await is_admin(message):
        await message.answer("⛔ Эта команда доступна только администраторам группы.")
        return False

    return True


async def get_target_or_explain(message: Message):
    if not message.reply_to_message:
        await message.answer("Ответь командой на сообщение участника.")
        return None

    target = message.reply_to_message.from_user
    if not target:
        await message.answer("Не удалось определить участника.")
        return None

    return target


def register_group_handlers(dp: Dispatcher):
    init_db()

    @dp.message(Command("ban"))
    async def ban_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        try:
            await message.bot.ban_chat_member(
                message.chat.id,
                target.id
            )
            await message.answer(f"🔨 {target.full_name} заблокирован.")
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(
                f"Не удалось заблокировать участника: {error}"
            )

    @dp.message(Command("unban"))
    async def unban_command(message: Message):
        if not await require_admin(message):
            return

        raw = (message.text or "").partition(" ")[2].strip()
        if not raw.isdigit():
            await message.answer("Укажи Telegram ID: /unban 123456789")
            return

        try:
            await message.bot.unban_chat_member(
                message.chat.id,
                int(raw),
                only_if_banned=True
            )
            await message.answer(
                "✅ Блокировка снята, если пользователь был заблокирован."
            )
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(
                f"Не удалось снять блокировку: {error}"
            )

    @dp.message(Command("kick"))
    async def kick_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        try:
            await message.bot.ban_chat_member(
                message.chat.id,
                target.id
            )
            await message.bot.unban_chat_member(
                message.chat.id,
                target.id,
                only_if_banned=True
            )
            await message.answer(
                f"👢 {target.full_name} удалён из группы."
            )
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(
                f"Не удалось удалить участника: {error}"
            )

    @dp.message(Command("mute"))
    async def mute_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        raw = (message.text or "").partition(" ")[2].strip()

        try:
            minutes = int(raw) if raw else 60
            if not 1 <= minutes <= 10080:
                raise ValueError
        except ValueError:
            await message.answer(
                "Укажи срок от 1 до 10080 минут. Пример: /mute 30"
            )
            return

        until = datetime.now(timezone.utc) + timedelta(minutes=minutes)

        try:
            await message.bot.restrict_chat_member(
                message.chat.id,
                target.id,
                permissions={"can_send_messages": False},
                until_date=until
            )
            await message.answer(
                f"🔇 {target.full_name} не сможет писать {minutes} мин."
            )
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(f"Не удалось выдать мут: {error}")

    @dp.message(Command("unmute"))
    async def unmute_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        try:
            await message.bot.restrict_chat_member(
                message.chat.id,
                target.id,
                permissions={
                    "can_send_messages": True,
                    "can_send_audios": True,
                    "can_send_documents": True,
                    "can_send_photos": True,
                    "can_send_videos": True,
                    "can_send_video_notes": True,
                    "can_send_voice_notes": True,
                    "can_send_polls": True,
                    "can_send_other_messages": True,
                    "can_add_web_page_previews": True
                }
            )
            await message.answer(
                f"🔊 Ограничения сняты с {target.full_name}."
            )
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(f"Не удалось снять мут: {error}")

    @dp.message(Command("warn"))
    async def warn_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        reason = (message.text or "").partition(" ")[2].strip() or "Причина не указана"
        total = add_warning(
            message.chat.id,
            target.id,
            message.from_user.id,
            reason[:300]
        )

        await message.answer(
            f"⚠️ {target.full_name}: предупреждение {total}/3.\nПричина: {reason}"
        )

        if total >= 3:
            try:
                await message.bot.ban_chat_member(message.chat.id, target.id)
                await message.answer(
                    f"🔨 {target.full_name} автоматически заблокирован за 3 предупреждения."
                )
            except (TelegramBadRequest, TelegramForbiddenError):
                await message.answer(
                    "Не удалось автоматически заблокировать участника. Проверь права бота."
                )

    @dp.message(Command("warnings"))
    async def warnings_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        rows = get_warnings(message.chat.id, target.id)
        if not rows:
            await message.answer("У участника нет предупреждений.")
            return

        lines = [f"⚠️ Предупреждения {target.full_name}:"]
        for index, row in enumerate(rows[:20], 1):
            lines.append(f"{index}. {row['reason']} ({row['created_at']})")

        await message.answer("\n".join(lines))

    @dp.message(Command("clearwarns"))
    async def clearwarns_command(message: Message):
        if not await require_admin(message):
            return

        target = await get_target_or_explain(message)
        if not target:
            return

        removed = clear_warnings(message.chat.id, target.id)
        await message.answer(f"✅ Удалено предупреждений: {removed}.")

    @dp.message(Command("purge"))
    async def purge_command(message: Message):
        if not await require_admin(message):
            return

        if not message.reply_to_message:
            await message.answer(
                "Ответь командой /purge на сообщение, начиная с которого удалять."
            )
            return

        raw = (message.text or "").partition(" ")[2].strip()
        try:
            amount = int(raw) if raw else 10
            if not 1 <= amount <= 100:
                raise ValueError
        except ValueError:
            await message.answer("Количество должно быть от 1 до 100.")
            return

        start_id = message.reply_to_message.message_id
        ids = list(range(
            start_id,
            min(start_id + amount, message.message_id + 1)
        ))

        try:
            await message.bot.delete_messages(message.chat.id, ids)
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(f"Не удалось удалить сообщения: {error}")

    @dp.message(Command("pin"))
    async def pin_command(message: Message):
        if not await require_admin(message):
            return
        if not message.reply_to_message:
            await message.answer("Ответь /pin на сообщение, которое нужно закрепить.")
            return
        try:
            await message.bot.pin_chat_message(
                message.chat.id,
                message.reply_to_message.message_id
            )
            await message.answer("📌 Сообщение закреплено.")
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            await message.answer(f"Не удалось закрепить сообщение: {error}")

    @dp.message(Command("welcome"))
    async def welcome_command(message: Message):
        if not await require_admin(message):
            return
        value = (message.text or "").partition(" ")[2].strip()
        if not value:
            await message.answer("Использование: /welcome текст или /welcome off")
            return
        if value.lower() == "off":
            value = ""
        set_group_value(message.chat.id, "welcome", value[:1000])
        await message.answer(
            "✅ Приветствие выключено." if not value
            else "✅ Приветствие сохранено.\nИспользуй {name} для имени участника."
        )

    @dp.message(Command("goodbye"))
    async def goodbye_command(message: Message):
        if not await require_admin(message):
            return
        value = (message.text or "").partition(" ")[2].strip()
        if not value:
            await message.answer("Использование: /goodbye текст или /goodbye off")
            return
        if value.lower() == "off":
            value = ""
        set_group_value(message.chat.id, "goodbye", value[:1000])
        await message.answer(
            "✅ Прощание выключено." if not value
            else "✅ Прощание сохранено.\nИспользуй {name} для имени участника."
        )

    @dp.message(Command("antilinks"))
    async def antilinks_command(message: Message):
        if not await require_admin(message):
            return
        value = (message.text or "").partition(" ")[2].strip().lower()
        if value not in ("on", "off"):
            await message.answer("Использование: /antilinks on или /antilinks off")
            return
        set_group_value(message.chat.id, "anti_links", int(value == "on"))
        await message.answer(
            "🔗 Фильтр ссылок включён." if value == "on"
            else "🔗 Фильтр ссылок выключен."
        )

    @dp.message(Command("antispam"))
    async def antispam_command(message: Message):
        if not await require_admin(message):
            return
        value = (message.text or "").partition(" ")[2].strip().lower()
        if value not in ("on", "off"):
            await message.answer("Использование: /antispam on или /antispam off")
            return
        set_group_value(message.chat.id, "anti_spam", int(value == "on"))
        await message.answer(
            "🛡️ Защита от флуда включена." if value == "on"
            else "🛡️ Защита от флуда выключена."
        )

    @dp.message(Command("filteradd"))
    async def filteradd_command(message: Message):
        if not await require_admin(message):
            return
        word = (message.text or "").partition(" ")[2].strip().lower()
        if len(word) < 2:
            await message.answer("Укажи слово: /filteradd слово")
            return
        add_filter(message.chat.id, word[:80])
        await message.answer(f"✅ Слово «{word[:80]}» добавлено в фильтр.")

    @dp.message(Command("filterdel"))
    async def filterdel_command(message: Message):
        if not await require_admin(message):
            return
        word = (message.text or "").partition(" ")[2].strip().lower()
        if not word:
            await message.answer("Укажи слово: /filterdel слово")
            return
        removed = remove_filter(message.chat.id, word)
        await message.answer("✅ Удалено." if removed else "Такого слова нет в фильтре.")

    @dp.message(Command("filters"))
    async def filters_command(message: Message):
        if not await require_admin(message):
            return
        rows = get_filters(message.chat.id)
        if not rows:
            await message.answer("Список запрещённых слов пуст.")
        else:
            await message.answer(
                "🚫 Запрещённые слова:\n"
                + "\n".join(f"• {row['word']}" for row in rows)
            )

    @dp.message(Command("stats"))
    async def stats_command(message: Message):
        if not is_group(message):
            await message.answer("Эта команда работает в группе.")
            return
        total, users, _ = get_stats(message.chat.id)
        await message.answer(
            f"📊 Статистика группы\nСообщений учтено: {total}\n"
            f"Активных участников: {users}"
        )

    @dp.message(Command("top"))
    async def top_command(message: Message):
        if not is_group(message):
            await message.answer("Эта команда работает в группе.")
            return
        _, _, rows = get_stats(message.chat.id)
        if not rows:
            await message.answer("Статистика пока пустая. Напишите немного сообщений.")
            return
        lines = ["🏆 Самые активные участники:"]
        for index, row in enumerate(rows, 1):
            name = row["full_name"] or row["username"] or "Участник"
            lines.append(f"{index}. {name} — {row['messages']} сообщ.")
        await message.answer("\n".join(lines))

   
    @dp.chat_member()
    async def member_update(event):
        old = event.old_chat_member.status
        new = event.new_chat_member.status
        user = event.new_chat_member.user

        joined = old in ("left", "kicked") and new in ("member", "restricted")
        left = old in ("member", "restricted", "administrator") and new in ("left", "kicked")

        try:
            settings = get_group(event.chat.id)

            if joined and settings["welcome"]:
                text = settings["welcome"].replace("{name}", user.full_name)
                await event.bot.send_message(event.chat.id, text)

            elif left and settings["goodbye"]:
                text = settings["goodbye"].replace("{name}", user.full_name)
                await event.bot.send_message(event.chat.id, text)

        except (TelegramBadRequest, TelegramForbiddenError):
            pass

    @dp.message(Command("id"))
    async def id_command(message: Message):
        user_id = message.from_user.id if message.from_user else "неизвестен"
        await message.answer(
            f"ID чата: {message.chat.id}\nТвой ID: {user_id}"
        )

    @dp.message(Command("dice"))
    async def dice_command(message: Message):
        await message.answer_dice(emoji="🎲")

    @dp.message(Command("coin"))
    async def coin_command(message: Message):
        await message.answer(
            "🪙 " + random.choice(["Орёл!", "Решка!"])
        )

    @dp.message(Command("choose"))
    async def choose_command(message: Message):
        raw = (message.text or "").partition(" ")[2]
        choices = [
            item.strip()
            for item in raw.split("|")
            if item.strip()
        ]

        if len(choices) < 2:
            await message.answer(
                "Пример: /choose Пицца | Суши | Бургер"
            )
            return

        await message.answer(
            "🎯 Мой выбор: " + random.choice(choices)
        )

    @dp.message(Command("help"))
    async def group_help_command(message: Message):
        await message.answer(
            "🤖 FARMILA — команды управления группой\n\n"
            "МОДЕРАЦИЯ:\n"
            "/ban — заблокировать\n"
            "/unban ID — разблокировать\n"
            "/kick — удалить из группы\n"
            "/mute [минуты] — выдать мут\n"
            "/unmute — снять мут\n"
            "/warn [причина] — предупреждение\n"
            "/warnings — список предупреждений\n"
            "/clearwarns — очистить предупреждения\n"
            "/purge [количество] — удалить сообщения\n"
            "/pin — закрепить сообщение\n\n"
            "НАСТРОЙКИ:\n"
            "/welcome текст или /welcome off\n"
            "/goodbye текст или /goodbye off\n"
            "/antilinks on|off — фильтр ссылок\n"
            "/antispam on|off — защита от флуда\n"
            "/filteradd слово — добавить запрещённое слово\n"
            "/filterdel слово — удалить слово\n"
            "/filters — список запрещённых слов\n\n"
            "ИНФОРМАЦИЯ И РАЗВЛЕЧЕНИЯ:\n"
            "/stats — статистика\n"
            "/top — активные участники\n"
            "/id — показать ID\n"
            "/dice — кубик\n"
            "/coin — монетка\n"
            "/choose вариант1 | вариант2 — выбор"
        )
        @dp.message()
        async def message_guard_and_stats(message: Message):
                if not is_group(message) or not message.from_user or message.from_user.is_bot:
                    return
        
                count_message(
                    message.chat.id,
                    message.from_user.id,
                    message.from_user.username or "",
                    message.from_user.full_name
                )
        
                # Не модерируем администраторов групп.
                if await is_admin(message):
                    return
        
                settings = get_group(message.chat.id)
                text = message.text or message.caption or ""
                now = time.monotonic()
                key = (message.chat.id, message.from_user.id)
                history = recent_messages[key]
                history.append(now)
        
                if (
                    settings["anti_spam"]
                    and len(history) >= 6
                    and history[-1] - history[-6] < 5
                ):
                    try:
                        await message.bot.delete_message(
                            message.chat.id,
                            message.message_id
                        )
                        await message.bot.restrict_chat_member(
                            message.chat.id,
                            message.from_user.id,
                            permissions={"can_send_messages": False},
                            until_date=int(time.time()) + 60
                        )
                        await message.answer(
                            f"🚫 {message.from_user.full_name}, слишком много сообщений. Мут на 1 минуту."
                        )
                    except (TelegramBadRequest, TelegramForbiddenError):
                        pass
                    history.clear()
                    return
        
                if settings["anti_links"] and LINK_RE.search(text):
                    try:
                        await message.bot.delete_message(
                            message.chat.id,
                            message.message_id
                        )
                        await message.answer(
                            f"🔗 {message.from_user.full_name}, ссылки запрещены в этой группе."
                        )
                    except (TelegramBadRequest, TelegramForbiddenError):
                        pass
                    return
        
                lowered = text.lower()
                for row in get_filters(message.chat.id):
                    if row["word"] in lowered:
                        try:
                            await message.bot.delete_message(
                                message.chat.id,
                                message.message_id
                            )
                        except (TelegramBadRequest, TelegramForbiddenError):
                            pass
                        return
                    






