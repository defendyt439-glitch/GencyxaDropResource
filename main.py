import asyncio
import secrets
import time
from typing import Dict, List

import aiosqlite
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
)

# ================= НАСТРОЙКИ =================
BOT_TOKEN = "1780303920:fOeo3mOl_H0WPAEZCyl7zO_P27m59MYt7M4"
WIN_FEED_CHAT_ID = ""  # Например "-1001234567890" (оставь пустым, если группа не нужна)
DB_PATH = "gencyxa_bot.db"
UPGRADE_RTP = 0.92
# =============================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def make_drops(base: int) -> List[dict]:
    return [
        {"name": f"{max(5, int(base * 0.6))} Stars", "value": max(5, int(base * 0.6)), "rarity": "common", "weight": 46},
        {"name": f"{base} Stars", "value": base, "rarity": "common", "weight": 28},
        {"name": f"{base * 2} Stars", "value": base * 2, "rarity": "rare", "weight": 16},
        {"name": f"{base * 5} Stars", "value": base * 5, "rarity": "epic", "weight": 8},
        {"name": f"{base * 12} Stars", "value": base * 12, "rarity": "legendary", "weight": 2},
    ]


CASES: List[dict] = [
    {"id": "obsidian", "title": "Obsidian Glass", "price": 25, "drops": make_drops(25)},
    {"id": "titanium", "title": "Titanium Pulse", "price": 75, "drops": make_drops(75)},
    {"id": "gold_enamel", "title": "Liquid Gold", "price": 200, "drops": make_drops(200)},
    {"id": "neon_core", "title": "Neon Core", "price": 40, "drops": make_drops(40)},
    {"id": "carbon_vault", "title": "Carbon Vault", "price": 120, "drops": make_drops(120)},
    {"id": "phantom_xtr", "title": "Phantom XTR", "price": 150, "drops": make_drops(150)},
    {"id": "royal_prism", "title": "Royal Prism", "price": 300, "drops": make_drops(300)},
    {"id": "ether_box", "title": "Ether Box", "price": 500, "drops": make_drops(500)},
    {"id": "hyper_drop", "title": "Hyper Drop", "price": 750, "drops": make_drops(750)},
    {"id": "gencyxa_prime", "title": "Gencyxa Prime", "price": 1000, "drops": make_drops(1000)},
]
CASES_BY_ID: Dict[str, dict] = {c["id"]: c for c in CASES}
TOPUP_PACKAGES = [50, 100, 250, 500, 1000, 2500]
RARITY_EMOJI = {
    "common": "⚪",
    "rare": "🔵",
    "epic": "🟣",
    "legendary": "🟡",
}


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA synchronous=NORMAL;")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance INTEGER NOT NULL DEFAULT 0,
                opened_cases INTEGER NOT NULL DEFAULT 0,
                total_deposited INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                charge_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                payload TEXT,
                created_at INTEGER NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                item_value INTEGER NOT NULL,
                rarity TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'owned',
                created_at INTEGER NOT NULL
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_inv_user ON inventory(user_id, status);")
        await db.commit()


async def ensure_user(tg_user: types.User):
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, username, first_name, balance, created_at)
            VALUES (?, ?, ?, 0, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name
            """,
            (tg_user.id, tg_user.username or "", tg_user.first_name or "Player", now),
        )
        await db.commit()


async def get_profile(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return dict(row) if row else {"balance": 0, "opened_cases": 0, "total_deposited": 0}


def roll_drop(drops: List[dict]) -> dict:
    total = sum(d["weight"] for d in drops)
    r = secrets.randbelow(total)
    acc = 0
    for d in drops:
        acc += d["weight"]
        if r < acc:
            return d
    return drops[0]


async def send_win_to_group(tg_user: types.User, source: str, item_name: str, item_value: int, rarity: str):
    if not WIN_FEED_CHAT_ID:
        return
    try:
        chat_id = int(WIN_FEED_CHAT_ID) if WIN_FEED_CHAT_ID.lstrip("-").isdigit() else WIN_FEED_CHAT_ID
        who = f"@{tg_user.username}" if tg_user.username else tg_user.first_name
        badge = f"{RARITY_EMOJI.get(rarity, '⭐')} {rarity.title()}"
        text = (
            f"🎰 <b>GencyxaDrop</b> • Новый выигрыш!\n"
            f"👤 Игрок: <b>{who}</b>\n"
            f"📦 Источник: {source}\n"
            f"🎁 Дроп: <b>{item_name}</b> ({item_value} ⭐)\n"
            f"✨ Редкость: {badge}"
        )
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")
    except Exception:
        pass


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🎁 Кейсы (10)", callback_data="menu:cases"),
            InlineKeyboardButton(text="⚡ Апгрейдер", callback_data="menu:upgrade"),
        ],
        [
            InlineKeyboardButton(text="⭐ Пополнить", callback_data="menu:topup"),
            InlineKeyboardButton(text="👤 Профиль", callback_data="menu:profile"),
        ],
    ])


# ---------- ГЛАВНОЕ МЕНЮ ----------
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await ensure_user(message.from_user)
    prof = await get_profile(message.from_user.id)
    await message.answer(
        f"👋 Добро пожаловать в <b>GencyxaDrop</b>!\n\n"
        f"💰 Баланс: <b>{prof['balance']} ⭐</b>\n"
        f"Выбирай режим ниже:",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )


@dp.callback_query(F.data == "menu:home")
async def cb_home(call: CallbackQuery):
    await ensure_user(call.from_user)
    prof = await get_profile(call.from_user.id)
    await call.message.edit_text(
        f"🏠 <b>GencyxaDrop</b>\n\n"
        f"💰 Баланс: <b>{prof['balance']} ⭐</b>\n"
        f"Выбирай режим ниже:",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await call.answer()


# ---------- 10 КЕЙСОВ ----------
@dp.callback_query(F.data == "menu:cases")
async def cb_cases(call: CallbackQuery):
    rows = []
    for i in range(0, len(CASES), 2):
        row = []
        for c in CASES[i : i + 2]:
            row.append(InlineKeyboardButton(
                text=f"{c['title']} • {c['price']}⭐",
                callback_data=f"case:{c['id']}",
            ))
        rows.append(row)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:home")])
    await call.message.edit_text(
        "🎁 <b>Премиальные кейсы (10)</b>\nВыбери кейс для открытия:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("case:"))
async def cb_open_case(call: CallbackQuery):
    case_id = call.data.split(":", 1)[1]
    case = CASES_BY_ID.get(case_id)
    if not case:
        return await call.answer("Кейс не найден", show_alert=True)

    await ensure_user(call.from_user)
    uid = call.from_user.id
    price = int(case["price"])
    won = roll_drop(case["drops"])
    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
        row = await cur.fetchone()
        if not row or row[0] < price:
            await db.rollback()
            return await call.answer("Недостаточно Stars! Пополни баланс.", show_alert=True)

        new_balance = row[0] - price
        await db.execute(
            "UPDATE users SET balance = ?, opened_cases = opened_cases + 1 WHERE user_id = ?",
            (new_balance, uid),
        )
        cur = await db.execute(
            "INSERT INTO inventory (user_id, item_name, item_value, rarity, status, created_at) "
            "VALUES (?, ?, ?, ?, 'owned', ?)",
            (uid, won["name"], won["value"], won["rarity"], now),
        )
        inv_id = cur.lastrowid
        await db.commit()

    await call.answer()
    # Анимация прокрутки в сообщении
    frames = [
        "🎰 [ ⚪ | 🔵 | 🟣 ] Крутим...",
        "🎰 [ 🔵 | 🟣 | 🟡 ] Крутим...",
        "🎰 [ 🟣 | 🟡 | ⚪ ] Замедление...",
    ]
    for f in frames:
        try:
            await call.message.edit_text(
                f"📦 <b>{case['title']}</b>\n\n{f}",
                parse_mode="HTML",
            )
            await asyncio.sleep(0.55)
        except Exception:
            pass

    badge = RARITY_EMOJI.get(won["rarity"], "⭐")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=f"💰 Продать +{won['value']}⭐", callback_data=f"sell:{inv_id}"),
            InlineKeyboardButton(text="⚡ В апгрейд", callback_data=f"upg_pick:{inv_id}"),
        ],
        [
            InlineKeyboardButton(text="🔁 Открыть ещё", callback_data=f"case:{case_id}"),
            InlineKeyboardButton(text="🎁 К кейсам", callback_data="menu:cases"),
        ],
    ])
    await call.message.edit_text(
        f"🎉 <b>Выпало из «{case['title']}»!</b>\n\n"
        f"{badge} Предмет: <b>{won['name']}</b>\n"
        f"💰 Баланс: <b>{new_balance} ⭐</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    asyncio.create_task(
        send_win_to_group(call.from_user, f"Кейс «{case['title']}»", won["name"], won["value"], won["rarity"])
    )


# ---------- ПОПОЛНЕНИЕ TELEGRAM STARS (XTR) ----------
@dp.callback_query(F.data == "menu:topup")
async def cb_topup(call: CallbackQuery):
    rows = []
    for i in range(0, len(TOPUP_PACKAGES), 3):
        rows.append([
            InlineKeyboardButton(text=f"+{p} ⭐", callback_data=f"pay:{p}")
            for p in TOPUP_PACKAGES[i : i + 3]
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:home")])
    await call.message.edit_text(
        "⭐ <b>Пополнение баланса (Telegram Stars / XTR)</b>\n"
        "Выбери пакет — бот отправит официальный счёт Telegram:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("pay:"))
async def cb_send_invoice(call: CallbackQuery):
    amount = int(call.data.split(":", 1)[1])
    if amount not in TOPUP_PACKAGES:
        return await call.answer("Неверный пакет", show_alert=True)

    payload = f"topup:{call.from_user.id}:{amount}:{secrets.token_hex(6)}"
    await bot.send_invoice(
        chat_id=call.message.chat.id,
        title=f"Пополнение GencyxaDrop ({amount} ⭐)",
        description="Реальные Telegram Stars на внутренний баланс GencyxaDrop.",
        payload=payload,
        currency="XTR",
        provider_token="",  # Обязательно пусто для Stars
        prices=[LabeledPrice(label="Telegram Stars", amount=amount)],
    )
    await call.answer("Счёт отправлен!")


@dp.pre_checkout_query()
async def on_pre_checkout(query: types.PreCheckoutQuery):
    if query.currency != "XTR" or query.total_amount <= 0:
        await query.answer(ok=False, error_message="Некорректный счёт.")
        return
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    payment = message.successful_payment
    if payment.currency != "XTR":
        return

    uid = message.from_user.id
    amount = int(payment.total_amount)
    charge_id = payment.telegram_payment_charge_id
    payload = payment.invoice_payload
    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute("SELECT 1 FROM payments WHERE charge_id = ?", (charge_id,))
        if await cur.fetchone():
            await db.rollback()
            return

        await db.execute(
            "INSERT INTO payments (charge_id, user_id, amount, payload, created_at) VALUES (?, ?, ?, ?, ?)",
            (charge_id, uid, amount, payload, now),
        )
        await db.execute(
            """
            INSERT INTO users (user_id, username, first_name, balance, total_deposited, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                balance = balance + excluded.balance,
                total_deposited = total_deposited + excluded.total_deposited
            """,
            (uid, message.from_user.username or "", message.from_user.first_name or "Player", amount, amount, now),
        )
        await db.commit()

    await message.answer(
        f"✅ Оплата прошла! Баланс пополнен на <b>{amount} ⭐</b>.",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )


# ---------- ПРОФИЛЬ И ИНВЕНТАРЬ ----------
@dp.callback_query(F.data == "menu:profile")
async def cb_profile(call: CallbackQuery):
    await ensure_user(call.from_user)
    uid = call.from_user.id
    prof = await get_profile(uid)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, item_name, item_value, rarity FROM inventory "
            "WHERE user_id = ? AND status = 'owned' ORDER BY id DESC LIMIT 10",
            (uid,),
        )
        items = [dict(r) for r in await cur.fetchall()]

    rows = []
    for it in items:
        badge = RARITY_EMOJI.get(it["rarity"], "⭐")
        rows.append([
            InlineKeyboardButton(
                text=f"{badge} {it['item_name']} — продать",
                callback_data=f"sell:{it['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:home")])

    text = (
        f"👤 <b>Профиль</b>\n"
        f"💰 Баланс: <b>{prof['balance']} ⭐</b>\n"
        f"📦 Открыто кейсов: <b>{prof['opened_cases']}</b>\n"
        f"💳 Пополнено всего: <b>{prof['total_deposited']} ⭐</b>\n\n"
        f"🎒 <b>Инвентарь (последние 10):</b>"
    )
    if not items:
        text += "\n<i>Пусто — открой кейс!</i>"

    await call.message.edit_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await call.answer()


@dp.callback_query(F.data.startswith("sell:"))
async def cb_sell(call: CallbackQuery):
    inv_id = int(call.data.split(":", 1)[1])
    uid = call.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "SELECT item_value, status FROM inventory WHERE id = ? AND user_id = ?",
            (inv_id, uid),
        )
        row = await cur.fetchone()
        if not row or row[1] != "owned":
            await db.rollback()
            return await call.answer("Предмет уже продан или не найден", show_alert=True)

        val = int(row[0])
        await db.execute("UPDATE inventory SET status = 'sold' WHERE id = ?", (inv_id,))
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (val, uid))
        cur = await db.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
        new_balance = (await cur.fetchone())[0]
        await db.commit()

    await call.answer(f"Продано за +{val} ⭐!", show_alert=True)
    await call.message.edit_text(
        f"✅ Предмет продан за <b>+{val} ⭐</b>\n💰 Баланс: <b>{new_balance} ⭐</b>",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )


# ---------- АПГРЕЙДЕР ----------
@dp.callback_query(F.data == "menu:upgrade")
async def cb_upgrade_menu(call: CallbackQuery):
    uid = call.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT id, item_name, item_value, rarity FROM inventory "
            "WHERE user_id = ? AND status = 'owned' ORDER BY id DESC LIMIT 10",
            (uid,),
        )
        items = [dict(r) for r in await cur.fetchall()]

    if not items:
        await call.message.edit_text(
            "⚡ <b>Апгрейдер</b>\n\nВ инвентаре пока нет предметов. Сначала открой кейс!",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🎁 К кейсам", callback_data="menu:cases")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:home")],
            ]),
        )
        return await call.answer()

    rows = [
        [InlineKeyboardButton(
            text=f"{RARITY_EMOJI.get(it['rarity'], '⭐')} {it['item_name']} ({it['item_value']}⭐)",
            callback_data=f"upg_pick:{it['id']}",
        )]
        for it in items
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:home")])
    await call.message.edit_text(
        "⚡ <b>Апгрейдер</b>\nВыбери предмет, который хочешь улучшить:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("upg_pick:"))
async def cb_upgrade_pick(call: CallbackQuery):
    inv_id = int(call.data.split(":", 1)[1])
    uid = call.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT item_name, item_value, status FROM inventory WHERE id = ? AND user_id = ?",
            (inv_id, uid),
        )
        row = await cur.fetchone()
    if not row or row[2] != "owned":
        return await call.answer("Предмет не найден", show_alert=True)

    mults = [1.5, 2.0, 3.0, 5.0]
    rows = []
    for i in range(0, len(mults), 2):
        r = []
        for m in mults[i : i + 2]:
            chance = min(85.0, max(5.0, (UPGRADE_RTP / m) * 100.0))
            r.append(InlineKeyboardButton(
                text=f"{m}x ({chance:.0f}%)",
                callback_data=f"upg_go:{inv_id}:{m}",
            ))
        rows.append(r)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu:upgrade")])

    await call.message.edit_text(
        f"⚡ <b>Апгрейд предмета:</b> {row[0]} ({row[1]} ⭐)\nВыбери множитель:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("upg_go:"))
async def cb_upgrade_go(call: CallbackQuery):
    _, inv_id_s, mult_s = call.data.split(":")
    inv_id = int(inv_id_s)
    mult = float(mult_s)
    uid = call.from_user.id
    chance = min(85.0, max(5.0, (UPGRADE_RTP / mult) * 100.0))
    now = int(time.time())

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "SELECT item_name, item_value, status FROM inventory WHERE id = ? AND user_id = ?",
            (inv_id, uid),
        )
        row = await cur.fetchone()
        if not row or row[2] != "owned":
            await db.rollback()
            return await call.answer("Предмет не найден", show_alert=True)

        target_val = int(round(int(row[1]) * mult))
        roll = secrets.randbelow(10000) / 100.0
        w
