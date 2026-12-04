import asyncio
import time
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = "9015934248:AAHSyfiSE5FiEOif8RdX3Ndf64Yi5pci4h8" # Твой токен
WEBAPP_URL = "https://coinbob123321-code.github.io/Site/"     
API_HOST = "0.0.0.0"
API_PORT = 8080
DB_PATH = "jonostars.db"
START_BONUS = 20
ADMIN_TG_ID = 8263464763 # Твой Telegram ID для уведомлений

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
                photo_url   TEXT,
                balance     REAL DEFAULT 0,
                first_seen  INTEGER,
                last_seen   INTEGER
            )
        """)
        try:
            await db.execute("SELECT key FROM players LIMIT 1")
        except aiosqlite.OperationalError:
            await db.execute("ALTER TABLE players ADD COLUMN key TEXT")
            await db.execute("UPDATE players SET key = 'tg_' || tg_id WHERE key IS NULL")
            await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_key ON players(key)")

        await db.execute("CREATE INDEX IF NOT EXISTS idx_balance ON players(balance DESC)")
        await db.commit()

async def upsert_player(key: str, tg_id=None, username=None, first_name=None,
                        photo_url=None, add_bonus=False):
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT key FROM players WHERE key=? OR tg_id=?", (key, tg_id)) as cur:
            exists = await cur.fetchone()

        if exists:
            await db.execute("""
                UPDATE players
                SET key=?, tg_id=COALESCE(?, tg_id), username=COALESCE(?, username),
                    first_name=COALESCE(?, first_name), photo_url=COALESCE(?, photo_url),
                    last_seen=?
                WHERE key = ? OR tg_id = ?
            """, (key, tg_id, username, first_name, photo_url, now, key, tg_id))
        else:
            await db.execute("""
                INSERT INTO players (key, tg_id, username, first_name, photo_url, balance, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (key, tg_id, username, first_name, photo_url, START_BONUS, now, now))
        await db.commit()

# ==================== API ДЛЯ САЙТА ====================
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

async def api_register(request: web.Request):
    try:
        data = await request.json()
        tg_id = data.get("tg_id")
        jono = (data.get("jono_username") or "").strip().lstrip("@").lower()

        if tg_id:
            key = f"tg_{int(tg_id)}"
        elif jono:
            key = f"jono_{jono}"
        else:
            return web.json_response({"ok": False, "error": "no identity"}, status=400)

        await upsert_player(
            key=key, tg_id=int(tg_id) if tg_id else None,
            username=data.get("username"), first_name=data.get("first_name"),
            photo_url=data.get("photo_url"),
        )
        return web.json_response({"ok": True, "key": key})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)

async def api_leaderboard(request: web.Request):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT key, tg_id, username, first_name, photo_url, balance
            FROM players 
            WHERE key IS NOT NULL 
            ORDER BY balance DESC, last_seen DESC LIMIT 200
        """) as cur:
            rows = await cur.fetchall()

    players = []
    for r in rows:
        name = ("@" + r[2]) if r[2] else (r[3] or "Пилот")
        players.append({
            "key": r[0], "tg_id": r[1], "name": name,
            "photo": r[4] or "", "balance": round(r[5] or 0, 2)
        })
    return web.json_response({"players": players})

# --- НОВЫЙ API: ВЫДАТЬ ВСЕМ ---
async def api_give_all(request: web.Request):
    try:
        data = await request.json()
        amount = float(data.get("amount", 0))
        if amount <= 0:
            return web.json_response({"ok": False, "error": "Invalid amount"}, status=400)

        async with aiosqlite.connect(DB_PATH) as db:
            # Получаем всех игроков, у кого есть tg_id
            async with db.execute("SELECT tg_id, key FROM players WHERE tg_id IS NOT NULL") as cur:
                users = await cur.fetchall()
            
            # Начисляем всем
            await db.execute("UPDATE players SET balance = balance + ? WHERE tg_id IS NOT NULL", (amount,))
            await db.commit()

        # Рассылка уведомлений в ТГ
        success_count = 0
        for tg_id, key in users:
            try:
                await bot.send_message(tg_id, f"🎁 <b>Вам начислено {amount} ★!</b>\n\nАдминистрация JonoStars сделала подарок всем игрокам!", parse_mode="HTML")
                success_count += 1
                await asyncio.sleep(0.05) # Защита от лимитов ТГ
            except Exception as e:
                print(f"Не удалось отправить сообщение {tg_id}: {e}")

        return web.json_response({"ok": True, "count": success_count})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)

# --- НОВЫЙ API: УВЕДОМЛЕНИЕ О ДРОПЕ ---
async def api_notify_drop(request: web.Request):
    try:
        data = await request.json()
        jono_user = data.get("jono_user", "Неизвестно")
        tg_user = data.get("tg_user", "Неизвестно")
        case_name = data.get("case_name", "Неизвестный кейс")
        drop_name = data.get("drop_name", "Неизвестно")
        
        now = time.strftime("%H:%M:%S", time.localtime())

        msg = (
            f"🎁 <b>Новый дроп!</b>\n\n"
            f"👤 Ник в приложении: <b>{jono_user}</b>\n"
            f"📱 TG Юзер: {tg_user}\n"
            f"📦 Кейс: <b>{case_name}</b>\n"
            f"💎 Выпало: <b>{drop_name} ★</b>\n"
            f"🕒 Время: {now}"
        )
        
        await bot.send_message(ADMIN_TG_ID, msg, parse_mode="HTML")
        return web.json_response({"ok": True})
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500)

# ==================== СТАТИКА ====================
async def index(request: web.Request):
    try:
        return web.FileResponse("./static/index.html")
    except FileNotFoundError:
        return web.Response(text="Server is running. Please use the Telegram Mini App URL.", content_type='text/plain')

# ==================== БОТ ====================
@dp.message(Command("start"))
async def cmd_start(msg: types.Message):
    u = msg.from_user
    key = f"tg_{u.id}"
    await upsert_player(key=key, tg_id=u.id, username=u.username, first_name=u.first_name)

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🎰 Открыть JonoStars", web_app=WebAppInfo(url=WEBAPP_URL))
    ]])
    await msg.answer(
        f"Привет, {u.first_name}! 👋\n\nТы уже в общем лидерборде 🏆\nЖми кнопку 👇",
        reply_markup=kb
    )

# ==================== ЗАПУСК ====================
async def main():
    await init_db()

    app = web.Application(middlewares=[cors_middleware]) 
    app.router.add_get("/", index)
    app.router.add_post("/api/register", api_register)
    app.router.add_get("/api/leaderboard", api_leaderboard)
    app.router.add_get("/api/balance", api_get_balance)
    app.router.add_post("/api/set_balance", api_set_balance)
    
    # Новые роуты
    app.router.add_post("/api/give_all", api_give_all)
    app.router.add_post("/api/notify_drop", api_notify_drop)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, API_HOST, API_PORT)
    await site.start()

    print(f"✅ HTTP API запущено на порту :{API_PORT}")
    print(f"✅ Бот запущен")
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
