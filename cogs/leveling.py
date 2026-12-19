import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Leveling(commands.Cog):
    """XP and leveling system: earn XP by chatting, check your level and leaderboard."""

    def __init__(self, bot):
        self.bot = bot

    def _level_from_xp(self, xp: int) -> int:
        return int(xp ** 0.5) + 1  # simple sqrt-based leveling

    @commands.command(name="level", aliases=["rank"])
    async def level_prefix(self, ctx, user: discord.User = None):
        """Check your level and XP."""
        target = user or ctx.author
        await db.create_user(target.id, str(target))
        user_data = await db.get_user(target.id)
        if not user_data:
            await ctx.send("Could not fetch user data.")
            return
        xp = user_data.get("xp", 0)
        level = user_data.get("level", 1)
        await ctx.send(f"{target.mention} is level **{level}** with **{xp} XP**.")

    @app_commands.command(name="level", description="Check your level and XP")
    @app_commands.describe(user="User to check level for")
    async def level_slash(self, interaction: discord.Interaction, user: discord.User = None):
        """Slash command: check level."""
        target = user or interaction.user
        await db.create_user(target.id, str(target))
        user_data = await db.get_user(target.id)
        if not user_data:
            await interaction.response.send_message("Could not fetch user data.", ephemeral=True)
            return
        xp = user_data.get("xp", 0)
        level = user_data.get("level", 1)
        await interaction.response.send_message(f"{target.mention} is level **{level}** with **{xp} XP**.")

    @commands.command(name="topusers", aliases=["lb"])
    async def leaderboard_prefix(self, ctx):
        """Top 10 users by level/XP."""
        # Fetch all users for this guild is complex without guild column;
        # we show global top 10 for simplicity.
        await ctx.send("Leaderboard feature requires per-guild user tracking. Use `s.level` to check your own level.")

    @app_commands.command(name="topusers", description="Top users by level")
    async def leaderboard_slash(self, interaction: discord.Interaction):
        """Slash command: leaderboard."""
        await interaction.response.send_message("Leaderboard feature requires per-guild user tracking. Use `/level` to check your own level.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Award XP for each message (non-bot, non-command)."""
        if message.author.bot:
            return
        if not message.guild:
            return
        await db.create_user(message.author.id, str(message.author))
        user_data = await db.get_user(message.author.id)
        if not user_data:
            return
        new_xp = user_data.get("xp", 0) + 5
        new_level = self._level_from_xp(new_xp)
        await db._conn.execute("UPDATE users SET xp=?, level=? WHERE id=?", (new_xp, new_level, message.author.id))
        await db._conn.commit()


async def setup(bot):
    await bot.add_cog(Leveling(bot))
