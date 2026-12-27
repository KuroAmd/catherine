import re
import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timedelta, timezone
from config import DEFAULT_PREFIX

from database.database import db


def parse_time_duration(duration_str: str) -> int | None:
    """Parse a time duration string like '5m', '2h', '1d', '30s' into seconds."""
    match = re.fullmatch(r"(\d+)(s|m|h|d)", duration_str.strip())
    if not match:
        return None
    value, unit = int(match.group(1)), match.group(2)
    multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return value * multiplier[unit]


class ReminderCog(commands.Cog):
    """Persistent reminder system with aiosqlite backend."""

    def __init__(self, bot):
        self.bot = bot

    def cog_load(self):
        self._reminder_check.start()

    def cog_unload(self):
        self._reminder_check.stop()

    @tasks.loop(minutes=1)
    async def _reminder_check(self):
        now = datetime.now(timezone.utc).isoformat()
        async with db._conn.execute(
            "SELECT id, user_id, channel_id, message FROM reminders WHERE run_at <= ?", (now,)
        ) as rows:
            due = await rows.fetchall()
        for reminder_id, user_id, channel_id, message in due:
            try:
                channel = self.bot.get_channel(channel_id)
                if channel is not None:
                    await channel.send(f"<@!{user_id}> {message}")
                else:
                    user = await self.bot.fetch_user(user_id)
                    await user.send(message)
            except Exception:
                pass
            await db._conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
        await db._conn.commit()

    @_reminder_check.before_loop
    async def before_reminder_check(self):
        await self.bot.wait_until_ready()

    @commands.hybrid_command(
        name="remind",
        aliases=["reminder"],
        description="Set a reminder (e.g. /remind 10m Buy milk)",
    )
    @app_commands.describe(
        duration="How long from now (e.g. 5m, 2h, 1d)",
        text="What to remind you about",
    )
    async def set_reminder(self, ctx: commands.Context, duration: str, *, text: str):
        seconds = parse_time_duration(duration)
        if seconds is None:
            await ctx.send(
                "Invalid duration format. Use `s`, `m`, `h`, or `d` (e.g. `5m`, `2h`, `1d`, `30s`)."
            )
            return

        run_at = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
        await db._conn.execute(
            "INSERT INTO reminders (user_id, channel_id, message, run_at) VALUES (?, ?, ?, ?)",
            (ctx.author.id, ctx.channel.id, text, run_at),
        )
        await db._conn.commit()

        await ctx.send(
            f"✅ Reminder set! I'll remind you in `{duration}`: \"{text}\""
        )

    @commands.hybrid_command(name="reminders", description="List all your active reminders")
    async def list_reminders(self, ctx: commands.Context):
        async with db._conn.execute(
            "SELECT id, message, run_at FROM reminders WHERE user_id=?", (ctx.author.id,)
        ) as rows:
            rows_data = await rows.fetchall()

        if not rows_data:
            await ctx.send("You have no active reminders.")
            return

        lines = []
        now = datetime.now(timezone.utc)
        for reminder_id, message, run_at in rows_data:
            try:
                run_dt = datetime.fromisoformat(run_at)
                delta = run_dt - now
                total_seconds = int(delta.total_seconds())
                if total_seconds > 0:
                    hours = total_seconds // 3600
                    minutes = (total_seconds % 3600) // 60
                    time_str = f"{hours}h {minutes}m" if hours else f"{minutes}m"
                else:
                    time_str = "Due now!"
            except Exception:
                time_str = "Unknown"

            lines.append(f"• ID {reminder_id}: {message} (due: {time_str})")

        await ctx.send("\n".join(lines))

    @commands.hybrid_command(
        name="reminder_remove", aliases=["remrem", "delreminder"], description="Remove a reminder by ID"
    )
    async def remove_reminder(self, ctx: commands.Context, reminder_id: int):
        await db._conn.execute(
            "DELETE FROM reminders WHERE id=? AND user_id=?", (reminder_id, ctx.author.id)
        )
        await db._conn.commit()
        cursor = await db._conn.execute("SELECT changes()")
        changes = (await cursor.fetchone())[0]

        if changes == 0:
            await ctx.send(f"❌ No reminder found with ID `{reminder_id}`. Use `{DEFAULT_PREFIX}reminders` to list your IDs.")
        else:
            await ctx.send(f"✅ Reminder ID `{reminder_id}` removed.")


async def setup(bot):
    await bot.add_cog(ReminderCog(bot))