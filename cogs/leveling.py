import time

import discord
from discord import app_commands
from discord.ext import commands

from database.database import db


class Leveling(commands.Cog):
    """XP and leveling system with spam cooldown and leaderboard."""

    XP_PER_MESSAGE = 5
    XP_COOLDOWN_SECONDS = 30

    def __init__(self, bot):
        self.bot = bot
        self._last_xp: dict[int, float] = {}

    @staticmethod
    def _level_from_xp(xp: int) -> int:
        return int(xp ** 0.5) + 1

    @commands.hybrid_command(name="level", aliases=["rank"], description="Check level and XP")
    @app_commands.describe(user="User to inspect (defaults to you)")
    async def level(self, ctx: commands.Context, user: discord.User = None):
        target = user or ctx.author
        await db.create_user(target.id, str(target))
        data = await db.get_user(target.id)
        xp = data.get("xp", 0) if data else 0
        lvl = data.get("level", 1) if data else 1
        await ctx.send(f"{target.mention} is **Level {lvl}** with **{xp:,} XP**.")

    @commands.hybrid_command(name="topusers", aliases=["lb"], description="View top users by XP and level")
    @app_commands.describe(limit="Number of top users to show (1-25)")
    async def topusers(self, ctx: commands.Context, limit: int = 10):
        limit = max(1, min(25, limit))
        async with db._conn.execute(
            "SELECT username, xp, level FROM users ORDER BY xp DESC LIMIT ?",
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
        if not rows:
            await ctx.send("No XP data yet.")
            return
        lines = [
            f"**{i}.** {row['username']} — Lv.**{row['level']}** (`{row['xp']:,}` XP)"
            for i, row in enumerate(rows, 1)
        ]
        embed = discord.Embed(title="⭐ XP Leaderboard", description="\n".join(lines), color=discord.Color.blue())
        await ctx.send(embed=embed)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or db._conn is None:
            return
        now = time.monotonic()
        if now - self._last_xp.get(message.author.id, 0.0) < self.XP_COOLDOWN_SECONDS:
            return
        self._last_xp[message.author.id] = now

        await db.create_user(message.author.id, str(message.author))
        data = await db.get_user(message.author.id)
        if not data:
            return
        new_xp = data.get("xp", 0) + self.XP_PER_MESSAGE
        new_level = self._level_from_xp(new_xp)
        await db._conn.execute(
            "UPDATE users SET xp=?, level=? WHERE id=?",
            (new_xp, new_level, message.author.id),
        )
        await db._conn.commit()


async def setup(bot):
    await bot.add_cog(Leveling(bot))
