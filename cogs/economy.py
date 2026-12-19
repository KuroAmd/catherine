import discord
from discord import app_commands
from discord.ext import commands
from database.database import db
import random
from datetime import datetime, timedelta


class Economy(commands.Cog):
    """Economy and leveling system."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="balance", description="Check your balance")
    async def balance_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        user = await db.get_user(interaction.user.id)
        balance = user["balance"] if user else 0
        embed = discord.Embed(title="💰 Balance", color=discord.Color.gold())
        embed.add_field(name="Balance", value=f"**{balance} coins**", inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="balance", aliases=["bal"])
    async def balance_prefix(self, ctx):
        user = await db.get_user(ctx.author.id)
        balance = user["balance"] if user else 0
        embed = discord.Embed(title="💰 Balance", color=discord.Color.gold())
        embed.add_field(name="Balance", value=f"**{balance} coins**", inline=False)
        await ctx.send(embed=embed)

    @app_commands.command(name="daily", description="Claim daily reward")
    async def daily_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        user = await db.get_user(interaction.user.id)
        now = datetime.utcnow()
        last_daily = user["last_daily"] if user else None

        if last_daily:
            last = last_daily.replace(tzinfo=None) if hasattr(last_daily, 'replace') else last_daily
            if now - last < timedelta(hours=24):
                remaining = timedelta(hours=24) - (now - last)
                hours = int(remaining.total_seconds() / 3600)
                minutes = int((remaining.total_seconds() % 3600) / 60)
                await interaction.followup.send(f"Daily already claimed! Try again in {hours}h {minutes}m.", ephemeral=True)
                return

        amount = 500
        await db.create_user(interaction.user.id, interaction.user.name)
        await db.update_balance(interaction.user.id, amount)
        await interaction.followup.send(f"Claimed daily reward of **{amount} coins**!", ephemeral=True)

    @commands.command(name="daily")
    async def daily_prefix(self, ctx):
        user = await db.get_user(ctx.author.id)
        now = datetime.utcnow()
        last_daily = user["last_daily"] if user else None

        if last_daily:
            if now - last_daily < timedelta(hours=24):
                remaining = timedelta(hours=24) - (now - last_daily)
                hours = int(remaining.total_seconds() / 3600)
                minutes = int((remaining.total_seconds() % 3600) / 60)
                await ctx.send(f"Daily already claimed! Try again in {hours}h {minutes}m.")
                return

        amount = 500
        await db.create_user(ctx.author.id, ctx.author.name)
        await db.update_balance(ctx.author.id, amount)
        await ctx.send(f"Claimed daily reward of **{amount} coins**!")

    @app_commands.command(name="leaderboard", description="View server economy leaderboard")
    @app_commands.describe(limit="Number of top users to show (default: 10)")
    async def leaderboard_slash(self, interaction: discord.Interaction, limit: int = 10):
        await interaction.response.defer(thinking=True)
        if limit > 25:
            limit = 25
        if limit < 1:
            limit = 1

        async with db._conn.execute("SELECT id, username, balance, level, xp FROM users ORDER BY balance DESC LIMIT ?", (limit,)) as cursor:
            rows = await cursor.fetchall()

        embed = discord.Embed(title="🏆 Economy Leaderboard", color=discord.Color.gold())
        for i, row in enumerate(rows, 1):
            embed.add_field(name=f"{i}. {row['username']}", value=f"Balance: {row['balance']} coins\nLevel: {row['level']} (XP: {row['xp']})", inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="leaderboard")
    async def leaderboard_prefix(self, ctx, limit: int = 10):
        if limit > 25:
            limit = 25
        if limit < 1:
            limit = 1

        async with db._conn.execute("SELECT id, username, balance, level, xp FROM users ORDER BY balance DESC LIMIT ?", (limit,)) as cursor:
            rows = await cursor.fetchall()

        embed = discord.Embed(title="🏆 Economy Leaderboard", color=discord.Color.gold())
        for i, row in enumerate(rows, 1):
            embed.add_field(name=f"{i}. {row['username']}", value=f"Balance: {row['balance']} coins\nLevel: {row['level']} (XP: {row['xp']})", inline=False)
        await ctx.send(embed=embed)

    @app_commands.command(name="work", description="Earn coins by working")
    async def work_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        amount = random.randint(50, 500)
        await db.create_user(interaction.user.id, interaction.user.name)
        await db.update_balance(interaction.user.id, amount)
        await interaction.followup.send(f"You worked and earned **{amount} coins**!", ephemeral=True)

    @commands.command(name="work")
    async def work_prefix(self, ctx):
        amount = random.randint(50, 500)
        await db.create_user(ctx.author.id, ctx.author.name)
        await db.update_balance(ctx.author.id, amount)
        await ctx.send(f"You worked and earned **{amount} coins**!")


async def setup(bot):
    await bot.add_cog(Economy(bot))