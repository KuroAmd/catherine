import json
import aiosqlite
from config import DB_PATH


async def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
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
        CREATE TABLE IF NOT EXISTS github_links (
            discord_user_id INTEGER PRIMARY KEY,
            github_username TEXT NOT NULL,
            linked_at TEXT DEFAULT CURRENT_TIMESTAMP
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
                await db._conn.execute(
                    "INSERT INTO users (id, username, balance) VALUES (?, ?, 0)",
                    (user_id, username),
                )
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
        await db._conn.execute(
            "INSERT INTO warnings (user_id, guild_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (user_id, guild_id, moderator_id, reason),
        )
        await db._conn.commit()

    @staticmethod
    async def clear_warnings(user_id, guild_id=None):
        if guild_id is not None:
            await db._conn.execute(
                "DELETE FROM warnings WHERE user_id=? AND guild_id=?", (user_id, guild_id)
            )
        else:
            await db._conn.execute("DELETE FROM warnings WHERE user_id=?", (user_id,))
        await db._conn.commit()

    @staticmethod
    async def get_warnings(user_id, guild_id=None):
        if guild_id is not None:
            sql = "SELECT * FROM warnings WHERE user_id=? AND guild_id=? ORDER BY id DESC"
            params = (user_id, guild_id)
        else:
            sql = "SELECT * FROM warnings WHERE user_id=? ORDER BY id DESC"
            params = (user_id,)
        async with db._conn.execute(sql, params) as rows:
            return [dict(r) for r in await rows.fetchall()]

    @staticmethod
    async def set_guild_setting(guild_id, key, value):
        await db._conn.execute(
            "INSERT INTO guild_settings (guild_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, key) DO UPDATE SET value=excluded.value",
            (guild_id, key, str(value)),
        )
        await db._conn.commit()

    @staticmethod
    async def get_guild_setting(guild_id, key):
        if db._conn is None or guild_id is None:
            return None
        async with db._conn.execute(
            "SELECT value FROM guild_settings WHERE guild_id=? AND key=?", (guild_id, key)
        ) as row:
            d = await row.fetchone()
            return d["value"] if d else None

    @staticmethod
    async def delete_guild_setting(guild_id, key):
        await db._conn.execute(
            "DELETE FROM guild_settings WHERE guild_id=? AND key=?", (guild_id, key)
        )
        await db._conn.commit()

    @staticmethod
    async def get_list_setting(guild_id, key) -> list[str]:
        raw = await db.get_guild_setting(guild_id, key)
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    @staticmethod
    async def set_list_setting(guild_id, key, items: list[str]):
        await db.set_guild_setting(guild_id, key, json.dumps(items, ensure_ascii=False))

    @staticmethod
    async def set_github_link(discord_user_id: int, github_username: str):
        await db._conn.execute(
            "INSERT INTO github_links (discord_user_id, github_username) VALUES (?, ?) "
            "ON CONFLICT(discord_user_id) DO UPDATE SET github_username=excluded.github_username, linked_at=CURRENT_TIMESTAMP",
            (discord_user_id, github_username),
        )
        await db._conn.commit()

    @staticmethod
    async def get_github_link(discord_user_id: int):
        if db._conn is None:
            return None
        async with db._conn.execute(
            "SELECT github_username FROM github_links WHERE discord_user_id=?",
            (discord_user_id,),
        ) as row:
            d = await row.fetchone()
            return d["github_username"] if d else None

    @staticmethod
    async def delete_github_link(discord_user_id: int):
        await db._conn.execute(
            "DELETE FROM github_links WHERE discord_user_id=?",
            (discord_user_id,),
        )
        await db._conn.commit()
