import random
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands

from database.database import db


class Economy(commands.Cog):
    """Economy system: balance, daily rewards, work, and leaderboard."""

    DAILY_AMOUNT = 500
    DAILY_COOLDOWN = timedelta(hours=24)

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="balance", aliases=["bal"], description="Check your coin balance")
    async def balance(self, ctx: commands.Context, user: discord.User = None):
        target = user or ctx.author
        data = await db.get_user(target.id)
        bal = data["balance"] if data else 0
        embed = discord.Embed(title=f"💰 {target.display_name}'s Balance", color=discord.Color.gold())
        embed.add_field(name="Coins", value=f"**{bal:,}**", inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="daily", description="Claim your daily coin reward (24h cooldown)")
    async def daily(self, ctx: commands.Context):
        await db.create_user(ctx.author.id, ctx.author.name)
        user = await db.get_user(ctx.author.id)
        now = datetime.now(timezone.utc)

        last_raw = user.get("last_daily") if user else None
        if last_raw:
            try:
                last_dt = datetime.fromisoformat(last_raw)
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=timezone.utc)
                elapsed = now - last_dt
                if elapsed < self.DAILY_COOLDOWN:
                    remaining = self.DAILY_COOLDOWN - elapsed
                    hours, rem = divmod(int(remaining.total_seconds()), 3600)
                    minutes = rem // 60
                    await ctx.send(f"Daily already claimed! Try again in **{hours}h {minutes}m**.")
                    return
            except ValueError:
                pass

        await db._conn.execute(
            "UPDATE users SET balance = balance + ?, last_daily = ? WHERE id = ?",
            (self.DAILY_AMOUNT, now.isoformat(), ctx.author.id),
        )
        await db._conn.commit()
        await ctx.send(f"Claimed your daily reward of **{self.DAILY_AMOUNT:,} coins**!")

    @commands.hybrid_command(name="work", description="Earn coins by working (1h cooldown)")
    @commands.cooldown(1, 3600, commands.BucketType.user)
    async def work(self, ctx: commands.Context):
        amount = random.randint(50, 500)
        await db.create_user(ctx.author.id, ctx.author.name)
        await db.update_balance(ctx.author.id, amount)
        await ctx.send(f"You worked and earned **{amount:,} coins**!")

    @commands.hybrid_command(name="leaderboard", description="View the top coin balances")
    @app_commands.describe(limit="Number of top users to show (1-25)")
    async def leaderboard(self, ctx: commands.Context, limit: int = 10):
        limit = max(1, min(25, limit))
        async with db._conn.execute(
            "SELECT username, balance, level, xp FROM users ORDER BY balance DESC LIMIT ?",
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
        if not rows:
            await ctx.send("No users on the leaderboard yet.")
            return
        lines = [
            f"**{i}.** {row['username']} — `{row['balance']:,}` coins (Lv.{row['level']})"
            for i, row in enumerate(rows, 1)
        ]
        embed = discord.Embed(title="🏆 Economy Leaderboard", description="\n".join(lines), color=discord.Color.gold())
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Economy(bot))
