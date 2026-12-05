import asyncio
import os
import time
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = "9015934248:AAHSyfiSE5FiEOif8RdX3Ndf64Yi5pci4h8"
WEBAPP_URL = "https://coinbob123321-code.github.io/Site/"
ADMIN_TG_ID = 8263464763
START_BONUS = 20

# Если на Render есть Disk с mount path /data — используем его
DB_PATH = os.environ.get("DB_PATH", "/data/jonostars.db")
# Локально (без /data) — падаем на текущую папку
try:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
except Exception:
    DB_PATH = "jonostars.db"

API_PORT = int(os.environ.get("PORT", 8080))
API_HOST = "0.0.0.0"

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

# ==================== БД ====================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS players (
                key         TEXT PRIMARY KEY,
                tg_id       INTEGER,
                username    TEXT,
                first_name  TEXT,
                nickname    TEXT,
                photo_url   TEXT,
                balance     REAL DEFAULT 0,
                first_seen  INTEGER,
                last_seen   INTEGER
            )
        """)
        # миграция старых БД: добавить nickname если нет
        async with db.execute("PRAGMA table_info(players)") as cur:
            cols = [r[1] for r in await cur.fetchall()]
        if "nickname" not in cols:
            await db.execute("ALTER TABLE players ADD COLUMN nickname TEXT")
        await db.commit()

async def upsert_player(key, tg_id=None, username=None, first_name=None,
                        photo_url=None, nickname=None):
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT key FROM players WHERE key=? OR tg_id=?", (key, tg_id)
        ) as cur:
            exists = await cur.fetchone()

        if exists:
            await db.execute("""
                UPDATE players SET
                    key=?, tg_id=COALESCE(?, tg_id),
                    username=COALESCE(?, username),
                    first_name=COALESCE(?, first_name),
                    nickname=COALESCE(?, nickname),
                    photo_url=COALESCE(?, photo_url),
                    last_seen=?
                WHERE key=? OR tg_id=?
            """, (key, tg_id, username, first_name, nickname, photo_url,
                  now, key, tg_id))
        else:
            await db.execute("""
                INSERT INTO players
                    (key, tg_id, username, first_name, nickname, photo_url,
                     balance, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (key, tg_id, username, first_name, nickname, photo_url,
                  START_BONUS, now, now))
        await db.commit()

# ==================== API ====================
@web.middleware
async def cors_middleware(request, handler):
    if request.method == "OPTIONS":
        response = web.Response()
    else:
        response = await handler(request)
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return response

async def api_register(request):
    try:
        data = await request.json()
        tg_id = data.get("tg_id")
        jono = (data.get("jono_username") or "").strip().lstrip("@").lower()
        nickname = (data.get("nickname") or "").strip() or None

        if tg_id:
            key = f"tg_{int(tg_id)}"
        elif jono:
            key = f"jono_{jono}"
        else:
            return web.json_response({"ok": False, "error": "no identity"}, status=400)

        await upsert_player(
            key=key,
            tg_id=int(tg_id) if tg_id else None,
            username=data.get("username"),
            first_name=data.get("first_name"),
            photo_url=data.get("photo_url"),
            nickname=nickname,
        )
        return web.json_response({"ok": True, "key": key})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)

async def api_leaderboard(request):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT key, tg_id, username, first_name, nickname, photo_url, balance
            FROM players
            WHERE key IS NOT NULL
            ORDER BY balance DESC
            LIMIT 200
        """) as cur:
            rows = await cur.fetchall()

    players = []
    for r in rows:
        key, tg_id, uname, fname, nick, photo, bal = r
        if nick:
            name = nick
        elif uname:
            name = "@" + uname
        else:
            name = fname or "Пилот"
        players.append({
            "key": key,
            "tg_id": tg_id,
            "name": name,
            "photo": photo or "",
            "balance": round(bal or 0, 2),
        })
    return web.json_response({"players": players})

async def api_get_balance(request):
    key = request.query.get("key", "")
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT balance FROM players WHERE key=?", (key,)) as cur:
            row = await cur.fetchone()
    return web.json_response({"balance": round(row[0], 2) if row else 0})

async def api_set_balance(request):
    try:
        data = await request.json()
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE players SET balance=? WHERE key=?",
                (float(data["balance"]), data["key"])
            )
            await db.commit()
        return web.json_response({"ok": True})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)

async def api_give_all(request):
    print("📥 ПОЛУЧЕН ЗАПРОС НА РАЗДАЧУ!")
    try:
        data = await request.json()
        amount = float(data.get("amount", 0))
        if amount <= 0:
            return web.json_response({"ok": False, "error": "Неверное количество"}, status=400)

        async with aiosqlite.connect(DB_PATH) as db:
            # Начисляем ВСЕМ (по key), а не только с tg_id
            await db.execute("UPDATE players SET balance = balance + ?", (amount,))
            await db.commit()
            async with db.execute(
                "SELECT tg_id FROM players WHERE tg_id IS NOT NULL"
            ) as cur:
                users = await cur.fetchall()

        success = 0
        for (tg_id,) in users:
            try:
                await bot.send_message(
                    tg_id,
                    f"🎁 <b>Вам начислено {amount} ★!</b>\n\n"
                    f"Администрация JonoStars сделала подарок всем игрокам!",
                    parse_mode="HTML"
                )
                success += 1
                await asyncio.sleep(0.05)
            except Exception as e:
                print(f"Ошибка отправки {tg_id}: {e}")

        print(f"✅ РАЗДАЧА ЗАВЕРШЕНА. Отправлено {success} игрокам.")
        return web.json_response({"ok": True, "count": success})
    except Exception as e:
        print(f"❌ ОШИБКА РАЗДАЧИ: {e}")
        return web.json_response({"ok": False, "error": str(e)}, status=500)

async def api_give_one(request):
    try:
        data = await request.json()
        key = data["key"]
        amount = float(data["amount"])
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE players SET balance = balance + ? WHERE key=?",
                (amount, key)
            )
            await db.commit()
            async with db.execute(
                "SELECT balance, tg_id FROM players WHERE key=?", (key,)
            ) as cur:
                row = await cur.fetchone()
        if not row:
            return web.json_response({"ok": False, "error": "player not found"}, status=404)
        return web.json_response(
            {"ok": True, "balance": round(row[0], 2), "tg_id": row[1]}
        )
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)

async def api_notify_drop(request):
    print("📥 ПОЛУЧЕН ЗАПРОС НА ДРОП!")
    try:
        data = await request.json()
        msg = (
            f"🎁 <b>Новый дроп!</b>\n\n"
            f"👤 Ник: <b>{data.get('jono_user')}</b>\n"
            f"📱 TG: {data.get('tg_user')}\n"
            f"📦 Кейс: <b>{data.get('case_name')}</b>\n"
            f"💎 Выпало: <b>{data.get('drop_name')} ★</b>"
        )
        await bot.send_message(ADMIN_TG_ID, msg, parse_mode="HTML")
        return web.json_response({"ok": True})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)

async def index(request):
    return web.Response(
        text="Server is running. Please use the Telegram Mini App URL.",
        content_type='text/plain'
    )

# ==================== БОТ ====================
@dp.message(Command("start"))
async def cmd_start(msg: types.Message):
    u = msg.from_user
    await upsert_player(f"tg_{u.id}", u.id, u.username, u.first_name)
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="🎰 Открыть JonoStars",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )
    ]])
    await msg.answer(f"Привет, {u.first_name}! 👋\n\nЖми кнопку 👇", reply_markup=kb)

# ==================== ЗАПУСК ====================
async def main():
    await init_db()

    app = web.Application(middlewares=[cors_middleware])
    app.router.add_get("/", index)
    app.router.add_post("/api/register", api_register)
    app.router.add_get("/api/leaderboard", api_leaderboard)
    app.router.add_get("/api/balance", api_get_balance)
    app.router.add_post("/api/set_balance", api_set_balance)
    app.router.add_post("/api/give_all", api_give_all)
    app.router.add_post("/api/give_one", api_give_one)
    app.router.add_post("/api/notify_drop", api_notify_drop)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, API_HOST, API_PORT)
    await site.start()

    print(f"✅ HTTP API на :{API_PORT}")
    print(f"✅ Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
