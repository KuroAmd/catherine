import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "soulworker.db"


async def connect():
    conn = await aiosqlite.connect(str(DB_PATH))
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA journal_mode=WAL")
    await init_schema(conn)
    return conn


async def close(conn):
    if conn:
        try:
            await conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
        await conn.close()


async def init_schema(conn):
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            balance INTEGER DEFAULT 0,
            last_daily TEXT,
            role TEXT DEFAULT 'member',
            xp INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            guild_id INTEGER,
            moderator_id INTEGER,
            reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS guild_settings (
            guild_id INTEGER,
            key TEXT,
            value TEXT,
            PRIMARY KEY (guild_id, key)
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            channel_id INTEGER,
            message TEXT,
            run_at TEXT
        );
    """)
    await conn.commit()


class db:
    _conn = None

    @staticmethod
    async def connect():
        db._conn = await connect()

    @staticmethod
    async def close():
        if db._conn:
            await close(db._conn)
            db._conn = None

    @staticmethod
    async def create_user(user_id, username):
        async with db._conn.execute("SELECT id FROM users WHERE id=?", (user_id,)) as row:
            if not await row.fetchone():
                await db._conn.execute("INSERT INTO users (id, username, balance) VALUES (?, ?, 0)", (user_id, username))
                await db._conn.commit()

    @staticmethod
    async def get_user(user_id):
        async with db._conn.execute("SELECT * FROM users WHERE id=?", (user_id,)) as row:
            d = await row.fetchone()
            return dict(d) if d else None

    @staticmethod
    async def update_balance(user_id, amount):
        await db._conn.execute("UPDATE users SET balance=balance+? WHERE id=?", (amount, user_id))
        await db._conn.commit()

    @staticmethod
    async def add_warning(user_id, guild_id, moderator_id, reason):
        await db._conn.execute("INSERT INTO warnings (user_id, guild_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
                               (user_id, guild_id, moderator_id, reason))
        await db._conn.commit()

    @staticmethod
    async def clear_warnings(user_id):
        await db._conn.execute("DELETE FROM warnings WHERE user_id=?", (user_id,))
        await db._conn.commit()

    @staticmethod
    async def get_warnings(user_id):
        async with db._conn.execute("SELECT * FROM warnings WHERE user_id=? ORDER BY id DESC", (user_id,)) as rows:
            return [dict(r) for r in await rows.fetchall()]

    @staticmethod
    async def set_guild_setting(guild_id, key, value):
        await db._conn.execute("INSERT INTO guild_settings (guild_id, key, value) VALUES (?, ?, ?) "
                               "ON CONFLICT(guild_id, key) DO UPDATE SET value=excluded.value",
                               (guild_id, key, str(value)))
        await db._conn.commit()

    @staticmethod
    async def get_guild_setting(guild_id, key):
        async with db._conn.execute("SELECT value FROM guild_settings WHERE guild_id=? AND key=?", (guild_id, key)) as row:
            d = await row.fetchone()
            return d["value"] if d else None