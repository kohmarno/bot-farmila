
import os
import asyncio
from datetime import datetime, timezone, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

from database import get_connection


OWNER_ID = "8716608050"

ROLES = {
    "owner": "👑 Владелец",
    "chief_admin": "💎 Главный администратор",
    "admin": "🛡️ Администратор",
    "moderator": "🔧 Модератор"
}

ROLE_RANK = {
    "moderator": 1,
    "admin": 2,
    "chief_admin": 3,
    "owner": 4
}

BALANCE_ROLES = {"owner", "chief_admin", "admin"}
ADMIN_ROLES = {"owner", "chief_admin"}
BAN_ROLES = {"owner", "chief_admin", "admin"}

bot = Bot(token=os.getenv("ADMIN_BOT_TOKEN", ""))
dp = Dispatcher(storage=MemoryStorage())


class BalanceForm(StatesGroup):
    target = State()
    amount = State()
    confirm = State()


class BanForm(StatesGroup):
    target = State()
    reason = State()


class UnbanForm(StatesGroup):
    target = State()


class StaffForm(StatesGroup):
    target = State()
    role = State()
    remove_target = State()


class LevelForm(StatesGroup):
    target = State()
    value = State()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def main_menu(role):
    buttons = [
        [InlineKeyboardButton(
            text="👥 Игроки",
            callback_data="players:0"
        )]
    ]

    if role in BALANCE_ROLES:
        buttons.append([
            InlineKeyboardButton(
                text="💰 Управление балансом",
                callback_data="balance"
            )
        ])

    if role in BALANCE_ROLES:
        buttons.append([
            InlineKeyboardButton(
                text="⭐ Уровни и опыт",
                callback_data="levels"
            )
        ])

    if role in BAN_ROLES:
        buttons.append([
            InlineKeyboardButton(
                text="🚫 Блокировки",
                callback_data="bans"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="📜 История действий",
            callback_data="logs:0"
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text="📊 Статистика",
            callback_data="stats"
        )
    ])

    if role in ADMIN_ROLES:
        buttons.append([
            InlineKeyboardButton(
                text="🛡️ Управление администрацией",
                callback_data="staff"
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_button():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )]
    ])


def get_admin_role(telegram_id):
    connection = get_connection()

    try:
        if telegram_id == OWNER_ID:
            connection.execute(
                """
                INSERT INTO admins (telegram_id, role, added_at)
                VALUES (?, 'owner', ?)
                ON CONFLICT (telegram_id)
                DO UPDATE SET role = 'owner'
                """,
                (OWNER_ID, now_iso())
            )
            connection.commit()

        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (telegram_id,)
        ).fetchone()

        return admin["role"] if admin else None

    finally:
        connection.close()


async def check_access(event):
    role = get_admin_role(str(event.from_user.id))

    if role not in ROLES:
        if isinstance(event, CallbackQuery):
            await event.answer(
                "⛔ Доступ запрещён.",
                show_alert=True
            )
        else:
            await event.answer(
                "⛔ У тебя нет доступа к админ-боту."
            )
        return None

    return role


def add_log(admin_id, action, target_id, amount=0):
    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(admin_id),
                action,
                str(target_id),
                int(amount),
                now_iso()
            )
        )
        connection.commit()
    finally:
        connection.close()


def can_manage_target(actor_role, target_id, target_role=None):
    if str(target_id) == OWNER_ID:
        return False

    if actor_role == "owner":
        return True

    if actor_role == "chief_admin":
        return True

    if actor_role == "admin":
        return target_role is None

    return False


async def show_main_menu(message, role, edit=False):
    text = (
        "🏢 FARMILA ADMIN\n\n"
        f"Твоя роль: {ROLES[role]}\n\n"
        "Выбери нужный раздел:"
    )

    if edit:
        await message.edit_text(
            text,
            reply_markup=main_menu(role)
        )
    else:
        await message.answer(
            text,
            reply_markup=main_menu(role)
        )


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()

    role = await check_access(message)
    if role is None:
        return

    await show_main_menu(message, role)


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()

    role = await check_access(message)
    if role is None:
        return

    await message.answer(
        "❌ Действие отменено.",
        reply_markup=main_menu(role)
    )


@dp.callback_query(F.data == "menu")
async def menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()

    role = await check_access(callback)
    if role is None:
        return

    await show_main_menu(callback.message, role, edit=True)
    await callback.answer()


# -------------------------
# ИГРОКИ
# -------------------------

@dp.callback_query(F.data.startswith("players:"))
async def show_players(callback: CallbackQuery):
    role = await check_access(callback)
    if role is None:
        return

    page = max(0, int(callback.data.split(":")[1]))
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

    for player in players:
        text += (
            f"👤 ID: {player['username']}\n"
            f"💰 Баланс: {player['balance']:,}\n"
            f"⭐ Уровень: {player['level']}\n"
            "──────────────\n"
        )

    if not players:
        text += "Игроков на этой странице нет."

    buttons = []
    navigation = []

    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data=f"players:{page - 1}"
        ))

    if offset + limit < total:
        navigation.append(InlineKeyboardButton(
            text="Вперёд ➡️",
            callback_data=f"players:{page + 1}"
        ))

    if navigation:
        buttons.append(navigation)

    buttons.append([
        InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )
    ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


# -------------------------
# БАЛАНС
# -------------------------

@dp.callback_query(F.data == "balance")
async def balance_menu(callback: CallbackQuery):
    role = await check_access(callback)
    if role is None:
        return

    if role not in BALANCE_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="➕ Выдать монеты",
            callback_data="balance:give"
        )],
        [InlineKeyboardButton(
            text="➖ Забрать монеты",
            callback_data="balance:take"
        )],
        [InlineKeyboardButton(
            text="♻️ Обнулить баланс",
            callback_data="balance:reset"
        )],
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )]
    ])

    await callback.message.edit_text(
        "💰 УПРАВЛЕНИЕ БАЛАНСОМ\n\nВыбери действие:",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(
    F.data.in_({
        "balance:give",
        "balance:take",
        "balance:reset"
    })
)
async def begin_balance(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)
    if role not in BALANCE_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        action=callback.data.split(":")[1]
    )
    await state.set_state(BalanceForm.target)

    await callback.message.answer(
        "👤 Введи Telegram ID игрока:"
    )
    await callback.answer()


@dp.message(BalanceForm.target)
async def balance_target(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BALANCE_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT username, balance FROM players WHERE username = ?",
            (target,)
        ).fetchone()
    finally:
        connection.close()

    if not player:
        await message.answer("❌ Игрок не найден.")
        return

    if target == OWNER_ID and role != "owner":
        await message.answer("⛔ Нельзя изменять баланс владельца.")
        return

    data = await state.get_data()

    await state.update_data(
        target=target,
        old_balance=player["balance"]
    )

    if data["action"] == "reset":
        await state.update_data(amount=player["balance"])
        await show_balance_confirmation(message, state)
    else:
        await state.set_state(BalanceForm.amount)
        await message.answer(
            f"Игрок: {target}\n"
            f"Баланс: {player['balance']:,}\n\n"
            "Введи количество монет:"
        )


@dp.message(BalanceForm.amount)
async def balance_amount(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BALANCE_ROLES:
        await state.clear()
        return

    value = (message.text or "").strip()

    if not value.isdigit() or int(value) <= 0:
        await message.answer("❌ Введи положительное число.")
        return

    await state.update_data(amount=int(value))
    await show_balance_confirmation(message, state)


async def show_balance_confirmation(message, state):
    data = await state.get_data()

    names = {
        "give": "Выдать монеты",
        "take": "Забрать монеты",
        "reset": "Обнулить баланс"
    }

    text = (
        "⚠️ ПОДТВЕРЖДЕНИЕ\n\n"
        f"Действие: {names[data['action']]}\n"
        f"Игрок: {data['target']}\n"
    )

    if data["action"] == "reset":
        text += "Баланс будет обнулён."
    else:
        text += f"Количество: {data['amount']:,} монет"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✅ Подтвердить",
            callback_data="balance:confirm"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="balance:cancel"
        )]
    ])

    await state.set_state(BalanceForm.confirm)
    await message.answer(text, reply_markup=keyboard)


@dp.callback_query(F.data == "balance:cancel")
async def cancel_balance(callback: CallbackQuery, state: FSMContext):
    await state.clear()

    role = await check_access(callback)
    if role is None:
        return

    await callback.message.edit_text(
        "❌ Операция отменена.",
        reply_markup=back_button()
    )
    await callback.answer()


@dp.callback_query(
    F.data == "balance:confirm",
    BalanceForm.confirm
)
async def confirm_balance(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in BALANCE_ROLES:
        await state.clear()
        return

    data = await state.get_data()
    target = data["target"]
    action = data["action"]
    amount = int(data["amount"])

    if target == OWNER_ID and role != "owner":
        await state.clear()
        await callback.answer(
            "⛔ Нельзя изменять баланс владельца.",
            show_alert=True
        )
        return

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT balance FROM players WHERE username = ?",
            (target,)
        ).fetchone()

        if not player:
            await state.clear()
            await callback.answer("Игрок не найден.", show_alert=True)
            return

        old_balance = player["balance"]

        if action == "give":
            new_balance = old_balance + amount
        elif action == "take":
            if old_balance < amount:
                await callback.answer(
                    "Недостаточно монет.",
                    show_alert=True
                )
                return
            new_balance = old_balance - amount
        else:
            new_balance = 0
            amount = old_balance

        connection.execute(
            "UPDATE players SET balance = ? WHERE username = ?",
            (new_balance, target)
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(callback.from_user.id),
                action,
                target,
                amount,
                now_iso()
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await callback.message.edit_text(
        "✅ ОПЕРАЦИЯ ВЫПОЛНЕНА\n\n"
        f"Игрок: {target}\n"
        f"Старый баланс: {old_balance:,}\n"
        f"Новый баланс: {new_balance:,}",
        reply_markup=back_button()
    )
    await callback.answer("Готово!")


# -------------------------
# УРОВНИ И ОПЫТ
# -------------------------

@dp.callback_query(F.data == "levels")
async def levels_menu(callback: CallbackQuery):
    role = await check_access(callback)
    if role not in BALANCE_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⭐ Изменить уровень",
            callback_data="level:set"
        )],
        [InlineKeyboardButton(
            text="✨ Добавить опыт",
            callback_data="level:xp"
        )],
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )]
    ])

    await callback.message.edit_text(
        "⭐ УРОВНИ И ОПЫТ\n\nВыбери действие:",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data.in_({"level:set", "level:xp"}))
async def begin_level(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in BALANCE_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.update_data(action=callback.data.split(":")[1])
    await state.set_state(LevelForm.target)

    await callback.message.answer("Введи Telegram ID игрока:")
    await callback.answer()


@dp.message(LevelForm.target)
async def level_target(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BALANCE_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT username FROM players WHERE username = ?",
            (target,)
        ).fetchone()
    finally:
        connection.close()

    if not player:
        await message.answer("❌ Игрок не найден.")
        return

    if target == OWNER_ID and role != "owner":
        await message.answer("⛔ Нельзя изменять владельца.")
        return

    await state.update_data(target=target)
    await state.set_state(LevelForm.value)

    data = await state.get_data()

    if data["action"] == "set":
        await message.answer("Введи новый уровень (от 1 до 1000):")
    else:
        await message.answer("Введи количество опыта для добавления:")


@dp.message(LevelForm.value)
async def level_value(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BALANCE_ROLES:
        await state.clear()
        return

    value = (message.text or "").strip()

    if not value.isdigit() or int(value) <= 0:
        await message.answer("❌ Введи положительное целое число.")
        return

    number = int(value)

    data = await state.get_data()
    target = data["target"]
    action = data["action"]

    if action == "set" and number > 1000:
        await message.answer("Максимальный уровень — 1000.")
        return

    connection = get_connection()

    try:
        if action == "set":
            connection.execute(
                "UPDATE players SET level = ? WHERE username = ?",
                (number, target)
            )
            log_action = "set_level"
        else:
            connection.execute(
                """
                UPDATE players
                SET experience = experience + ?
                WHERE username = ?
                """,
                (number, target)
            )
            log_action = "add_experience"

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                str(message.from_user.id),
                log_action,
                target,
                number,
                now_iso()
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await message.answer(
        "✅ Изменение выполнено!\n\n"
        f"Игрок: {target}\n"
        f"Новое значение: {number}",
        reply_markup=back_button()
    )


# -------------------------
# БАНЫ
# -------------------------

@dp.callback_query(F.data == "bans")
async def bans_menu(callback: CallbackQuery):
    role = await check_access(callback)

    if role not in BAN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🚫 Заблокировать игрока",
            callback_data="ban:start"
        )],
        [InlineKeyboardButton(
            text="🔓 Разблокировать игрока",
            callback_data="unban:start"
        )],
        [InlineKeyboardButton(
            text="📋 Список заблокированных",
            callback_data="ban:list"
        )],
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )]
    ])

    await callback.message.edit_text(
        "🚫 УПРАВЛЕНИЕ БЛОКИРОВКАМИ\n\n"
        "Здесь можно выдавать и снимать баны.",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data == "ban:start")
async def begin_ban(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in BAN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.set_state(BanForm.target)

    await callback.message.answer(
        "🚫 Введи Telegram ID игрока, которого нужно заблокировать:"
    )
    await callback.answer()


@dp.message(BanForm.target)
async def ban_target(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BAN_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    if target == OWNER_ID:
        await message.answer("⛔ Владельца нельзя заблокировать.")
        return

    connection = get_connection()

    try:
        player = connection.execute(
            "SELECT username FROM players WHERE username = ?",
            (target,)
        ).fetchone()

        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()
    finally:
        connection.close()

    if not player:
        await message.answer("❌ Игрок не найден.")
        return

    target_role = admin["role"] if admin else None

    if not can_manage_target(role, target, target_role):
        await message.answer(
            "⛔ У тебя недостаточно прав для блокировки этого пользователя."
        )
        return

    await state.update_data(target=target)
    await state.set_state(BanForm.reason)

    await message.answer(
        f"Игрок: {target}\n\n"
        "Напиши причину блокировки:"
    )


@dp.message(BanForm.reason)
async def ban_reason(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BAN_ROLES:
        await state.clear()
        return

    reason = (message.text or "").strip()

    if not reason or len(reason) > 500:
        await message.answer(
            "❌ Причина должна содержать от 1 до 500 символов."
        )
        return

    await state.update_data(reason=reason)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⏳ 1 час",
            callback_data="ban:1"
        )],
        [InlineKeyboardButton(
            text="⏳ 24 часа",
            callback_data="ban:24"
        )],
        [InlineKeyboardButton(
            text="⏳ 7 дней",
            callback_data="ban:168"
        )],
        [InlineKeyboardButton(
            text="⏳ 30 дней",
            callback_data="ban:720"
        )],
        [InlineKeyboardButton(
            text="🔒 Навсегда",
            callback_data="ban:permanent"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="ban:cancel"
        )]
    ])

    await message.answer(
        "Выбери срок блокировки:",
        reply_markup=keyboard
    )


@dp.callback_query(F.data == "ban:cancel")
async def cancel_ban(callback: CallbackQuery, state: FSMContext):
    await state.clear()

    role = await check_access(callback)
    if role is None:
        return

    await callback.message.edit_text(
        "❌ Блокировка отменена.",
        reply_markup=back_button()
    )
    await callback.answer()


@dp.callback_query(
    F.data.startswith("ban:"),
    BanForm.reason
)
async def apply_ban(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in BAN_ROLES:
        await state.clear()
        return

    duration = callback.data.split(":")[1]

    durations = {
        "1": 1,
        "24": 24,
        "168": 168,
        "720": 720
    }

    if duration != "permanent" and duration not in durations:
        await callback.answer("Неизвестный срок.", show_alert=True)
        return

    data = await state.get_data()
    target = data["target"]
    reason = data["reason"]

    if target == OWNER_ID:
        await state.clear()
        await callback.answer(
            "Владельца нельзя заблокировать.",
            show_alert=True
        )
        return

    connection = get_connection()

    try:
        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()

        target_role = admin["role"] if admin else None

        if not can_manage_target(role, target, target_role):
            await state.clear()
            await callback.answer(
                "Недостаточно прав.",
                show_alert=True
            )
            return

        created_at = now_iso()

        if duration == "permanent":
            expires_at = None
            duration_text = "Навсегда"
        else:
            expires_at = (
                datetime.now(timezone.utc)
                + timedelta(hours=durations[duration])
            ).isoformat()
            duration_text = {
                "1": "1 час",
                "24": "24 часа",
                "168": "7 дней",
                "720": "30 дней"
            }[duration]

        # Предыдущие активные записи закрываются,
        # чтобы новая блокировка имела один актуальный срок.
        connection.execute(
            """
            UPDATE banned_players
            SET unbanned_by = ?, unbanned_at = ?
            WHERE username = ?
              AND unbanned_at IS NULL
            """,
            (
                str(callback.from_user.id),
                created_at,
                target
            )
        )

        connection.execute(
            """
            INSERT INTO banned_players
            (username, reason, banned_by, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                target,
                reason,
                str(callback.from_user.id),
                created_at,
                expires_at
            )
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, 'ban', ?, 0, ?)
            """,
            (
                str(callback.from_user.id),
                target,
                created_at
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await callback.message.edit_text(
        "🚫 ИГРОК ЗАБЛОКИРОВАН\n\n"
        f"ID: {target}\n"
        f"Срок: {duration_text}\n"
        f"Причина: {reason}",
        reply_markup=back_button()
    )

    await callback.answer("Бан выдан!")


@dp.callback_query(F.data == "ban:list")
async def ban_list(callback: CallbackQuery):
    role = await check_access(callback)

    if role not in BAN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    now = now_iso()
    connection = get_connection()

    try:
        bans = connection.execute(
            """
            SELECT username, reason, banned_by, created_at, expires_at
            FROM banned_players
            WHERE unbanned_at IS NULL
              AND (expires_at IS NULL OR expires_at > ?)
            ORDER BY id DESC
            LIMIT 30
            """,
            (now,)
        ).fetchall()
    finally:
        connection.close()

    text = "📋 ЗАБЛОКИРОВАННЫЕ ИГРОКИ\n\n"

    if not bans:
        text += "Активных блокировок нет."
    else:
        for ban in bans:
            if ban["expires_at"] is None:
                expiry = "Навсегда"
            else:
                expiry = ban["expires_at"]

            text += (
                f"👤 ID: {ban['username']}\n"
                f"📝 Причина: {ban['reason']}\n"
                f"⏳ До: {expiry}\n"
                f"👮 Выдал: {ban['banned_by']}\n"
                "──────────────\n"
            )

    await callback.message.edit_text(
        text,
        reply_markup=back_button()
    )
    await callback.answer()


@dp.callback_query(F.data == "unban:start")
async def begin_unban(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in BAN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.set_state(UnbanForm.target)

    await callback.message.answer(
        "🔓 Введи Telegram ID игрока для разблокировки:"
    )
    await callback.answer()


@dp.message(UnbanForm.target)
async def unban_target(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in BAN_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    connection = get_connection()

    try:
        ban = connection.execute(
            """
            SELECT id FROM banned_players
            WHERE username = ?
              AND unbanned_at IS NULL
              AND (expires_at IS NULL OR expires_at > ?)
            ORDER BY id DESC
            LIMIT 1
            """,
            (target, now_iso())
        ).fetchone()

        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()

        target_role = admin["role"] if admin else None

        if not can_manage_target(role, target, target_role):
            await message.answer(
                "⛔ У тебя недостаточно прав для разблокировки этого пользователя."
            )
            return

        if not ban:
            await message.answer("Активная блокировка не найдена.")
            return

        connection.execute(
            """
            UPDATE banned_players
            SET unbanned_by = ?, unbanned_at = ?
            WHERE username = ?
              AND unbanned_at IS NULL
              AND (expires_at IS NULL OR expires_at > ?)
            """,
            (
                str(message.from_user.id),
                now_iso(),
                target,
                now_iso()
            )
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, 'unban', ?, 0, ?)
            """,
            (
                str(message.from_user.id),
                target,
                now_iso()
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await message.answer(
        f"🔓 Игрок {target} разблокирован.",
        reply_markup=back_button()
    )


# -------------------------
# УПРАВЛЕНИЕ АДМИНИСТРАЦИЕЙ
# -------------------------

@dp.callback_query(F.data == "staff")
async def staff_menu(callback: CallbackQuery):
    role = await check_access(callback)

    if role not in ADMIN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="➕ Назначить администратора",
            callback_data="staff:add"
        )],
        [InlineKeyboardButton(
            text="➖ Удалить администратора",
            callback_data="staff:remove"
        )],
        [InlineKeyboardButton(
            text="📋 Список администрации",
            callback_data="staff:list"
        )],
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )]
    ])

    await callback.message.edit_text(
        "🛡️ УПРАВЛЕНИЕ АДМИНИСТРАЦИЕЙ",
        reply_markup=keyboard
    )
    await callback.answer()


@dp.callback_query(F.data == "staff:add")
async def begin_staff_add(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in ADMIN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.set_state(StaffForm.target)

    await callback.message.answer(
        "Введи Telegram ID пользователя, которого нужно назначить:"
    )
    await callback.answer()


@dp.message(StaffForm.target)
async def staff_target(message: Message, state: FSMContext):
    role = await check_access(message)

    if role not in ADMIN_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    if target == OWNER_ID:
        await message.answer("⛔ Владелец уже имеет высшую роль.")
        return

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()
    finally:
        connection.close()

    if existing and not can_manage_target(role, target, existing["role"]):
        await message.answer("⛔ Недостаточно прав.")
        return

    await state.update_data(target=target)
    await state.set_state(StaffForm.role)

    buttons = []

    for role_id, role_name in ROLES.items():
        if role_id == "owner":
            continue

        buttons.append([
            InlineKeyboardButton(
                text=role_name,
                callback_data=f"staff:role:{role_id}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="staff:cancel"
        )
    ])

    await message.answer(
        f"Выбери роль для пользователя {target}:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@dp.callback_query(F.data == "staff:cancel")
async def staff_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()

    role = await check_access(callback)
    if role is None:
        return

    await callback.message.edit_text(
        "Действие отменено.",
        reply_markup=back_button()
    )
    await callback.answer()


@dp.callback_query(
    F.data.startswith("staff:role:"),
    StaffForm.role
)
async def set_staff_role(callback: CallbackQuery, state: FSMContext):
    actor_role = await check_access(callback)

    if actor_role not in ADMIN_ROLES:
        await state.clear()
        return

    new_role = callback.data.split(":")[2]

    if new_role not in {"chief_admin", "admin", "moderator"}:
        await callback.answer("Неизвестная роль.", show_alert=True)
        return

    data = await state.get_data()
    target = data["target"]

    if target == OWNER_ID:
        await state.clear()
        await callback.answer("Нельзя менять роль владельца.", show_alert=True)
        return

    connection = get_connection()

    try:
        existing = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()

        old_role = existing["role"] if existing else None

        if not can_manage_target(actor_role, target, old_role):
            await state.clear()
            await callback.answer("Недостаточно прав.", show_alert=True)
            return

        connection.execute(
            """
            INSERT INTO admins (telegram_id, role, added_at)
            VALUES (?, ?, ?)
            ON CONFLICT (telegram_id)
            DO UPDATE SET role = excluded.role
            """,
            (target, new_role, now_iso())
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, ?, ?, 0, ?)
            """,
            (
                str(callback.from_user.id),
                "set_role_" + new_role,
                target,
                now_iso()
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await callback.message.edit_text(
        "✅ Роль назначена!\n\n"
        f"Пользователь: {target}\n"
        f"Новая роль: {ROLES[new_role]}",
        reply_markup=back_button()
    )
    await callback.answer("Готово!")


@dp.callback_query(F.data == "staff:remove")
async def begin_staff_remove(callback: CallbackQuery, state: FSMContext):
    role = await check_access(callback)

    if role not in ADMIN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    await state.clear()
    await state.set_state(StaffForm.remove_target)

    await callback.message.answer(
        "Введи Telegram ID администратора, которого нужно удалить:"
    )
    await callback.answer()


@dp.message(StaffForm.remove_target)
async def staff_remove_target(message: Message, state: FSMContext):
    actor_role = await check_access(message)

    if actor_role not in ADMIN_ROLES:
        await state.clear()
        return

    target = (message.text or "").strip()

    if not target.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return

    if target == OWNER_ID:
        await message.answer("⛔ Нельзя удалить владельца.")
        return

    connection = get_connection()

    try:
        admin = connection.execute(
            "SELECT role FROM admins WHERE telegram_id = ?",
            (target,)
        ).fetchone()

        if not admin:
            await message.answer("Администратор не найден.")
            return

        if not can_manage_target(actor_role, target, admin["role"]):
            await message.answer("⛔ Недостаточно прав.")
            return

        connection.execute(
            "DELETE FROM admins WHERE telegram_id = ?",
            (target,)
        )

        connection.execute(
            """
            INSERT INTO admin_logs
            (admin_id, action, target_id, amount, created_at)
            VALUES (?, 'remove_admin', ?, 0, ?)
            """,
            (
                str(message.from_user.id),
                target,
                now_iso()
            )
        )

        connection.commit()

    finally:
        connection.close()

    await state.clear()

    await message.answer(
        f"✅ Администратор {target} удалён.",
        reply_markup=back_button()
    )


@dp.callback_query(F.data == "staff:list")
async def staff_list(callback: CallbackQuery):
    role = await check_access(callback)

    if role not in ADMIN_ROLES:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    connection = get_connection()

    try:
        admins = connection.execute(
            """
            SELECT telegram_id, role
            FROM admins
            ORDER BY telegram_id
            """
        ).fetchall()
    finally:
        connection.close()

    text = "🛡️ СПИСОК АДМИНИСТРАЦИИ\n\n"

    for admin in admins:
        text += (
            f"{ROLES.get(admin['role'], admin['role'])}\n"
            f"ID: {admin['telegram_id']}\n"
            "──────────────\n"
        )

    if not admins:
        text += "Администраторов пока нет."

    await callback.message.edit_text(
        text,
        reply_markup=back_button()
    )
    await callback.answer()


# -------------------------
# ИСТОРИЯ ДЕЙСТВИЙ
# -------------------------

@dp.callback_query(F.data.startswith("logs:"))
async def show_logs(callback: CallbackQuery):
    role = await check_access(callback)
    if role is None:
        return

    page = max(0, int(callback.data.split(":")[1]))
    limit = 15
    offset = page * limit

    connection = get_connection()

    try:
        total = connection.execute(
            "SELECT COUNT(*) AS total FROM admin_logs"
        ).fetchone()["total"]

        logs = connection.execute(
            """
            SELECT admin_id, action, target_id, amount, created_at
            FROM admin_logs
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset)
        ).fetchall()
    finally:
        connection.close()

    text = f"📜 ИСТОРИЯ ДЕЙСТВИЙ\nВсего записей: {total}\n\n"

    for item in logs:
        text += (
            f"👮 Администратор: {item['admin_id']}\n"
            f"⚙️ Действие: {item['action']}\n"
            f"👤 Игрок: {item['target_id']}\n"
            f"💰 Количество: {item['amount']}\n"
            f"🕒 Дата: {item['created_at']}\n"
            "──────────────\n"
        )

    if not logs:
        text += "Записей пока нет."

    buttons = []
    navigation = []

    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data=f"logs:{page - 1}"
        ))

    if offset + limit < total:
        navigation.append(InlineKeyboardButton(
            text="Вперёд ➡️",
            callback_data=f"logs:{page + 1}"
        ))

    if navigation:
        buttons.append(navigation)

    buttons.append([
        InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="menu"
        )
    ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


# -------------------------
# СТАТИСТИКА
# -------------------------

@dp.callback_query(F.data == "stats")
async def show_stats(callback: CallbackQuery):
    role = await check_access(callback)
    if role is None:
        return

    connection = get_connection()

    try:
        players = connection.execute(
            "SELECT COUNT(*) AS total FROM players"
        ).fetchone()["total"]

        economy = connection.execute(
            "SELECT COALESCE(SUM(balance), 0) AS total FROM players"
        ).fetchone()["total"]

        admins = connection.execute(
            "SELECT COUNT(*) AS total FROM admins"
        ).fetchone()["total"]

        bans = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM banned_players
            WHERE unbanned_at IS NULL
              AND (expires_at IS NULL OR expires_at > ?)
            """,
            (now_iso(),)
        ).fetchone()["total"]

    finally:
        connection.close()

    await callback.message.edit_text(
        "📊 СТАТИСТИКА FARMILA\n\n"
        f"👥 Игроков: {players}\n"
        f"💰 Всего монет: {economy:,}\n"
        f"🛡️ Администраторов: {admins}\n"
        f"🚫 Активных банов: {bans}",
        reply_markup=back_button()
    )
    await callback.answer()


async def main():
    if not os.getenv("ADMIN_BOT_TOKEN"):
        raise RuntimeError("Не задан ADMIN_BOT_TOKEN")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
