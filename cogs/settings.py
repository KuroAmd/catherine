import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Settings(commands.Cog):
    """Server settings menu: view and change guild-wide settings."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="settings", description="View server settings")
    async def settings_slash(self, interaction: discord.Interaction):
        guild_id = interaction.guild.id
        prefix = await db.get_guild_setting(guild_id, "prefix") or "s."
        welcome_channel = await db.get_guild_setting(guild_id, "welcome_channel")
        welcome_message = await db.get_guild_setting(guild_id, "welcome_message")
        goodbye_channel = await db.get_guild_setting(guild_id, "goodbye_channel")
        suggestion_channel = await db.get_guild_setting(guild_id, "suggestion_channel")
        autorole = await db.get_guild_setting(guild_id, "autorole")

        embed = discord.Embed(title=f"⚙️ Settings — {interaction.guild.name}", color=discord.Color.purple())
        embed.add_field(name="Prefix", value=f"`{prefix}`", inline=True)
        embed.add_field(name="Welcome Channel", value=f"<#{welcome_channel}>" if welcome_channel else "Not set", inline=True)
        embed.add_field(name="Welcome Message", value=welcome_message or "Not set", inline=False)
        embed.add_field(name="Goodbye Channel", value=f"<#{goodbye_channel}>" if goodbye_channel else "Not set", inline=True)
        embed.add_field(name="Suggestion Channel", value=f"<#{suggestion_channel}>" if suggestion_channel else "Not set", inline=True)
        embed.add_field(name="Auto-Role", value=f"<@&{autorole}>" if autorole else "Not set", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(name="settings")
    async def settings_prefix(self, ctx):
        """Prefix command: view server settings."""
        guild_id = ctx.guild.id
        prefix = await db.get_guild_setting(guild_id, "prefix") or "s."
        welcome_channel = await db.get_guild_setting(guild_id, "welcome_channel")
        welcome_message = await db.get_guild_setting(guild_id, "welcome_message")
        goodbye_channel = await db.get_guild_setting(guild_id, "goodbye_channel")
        suggestion_channel = await db.get_guild_setting(guild_id, "suggestion_channel")
        autorole = await db.get_guild_setting(guild_id, "autorole")

        lines = [
            f"Prefix: `{prefix}`",
            f"Welcome Channel: <#{welcome_channel}>" if welcome_channel else "Welcome Channel: Not set",
            f"Welcome Message: {welcome_message}" if welcome_message else "Welcome Message: Not set",
            f"Goodbye Channel: <#{goodbye_channel}>" if goodbye_channel else "Goodbye Channel: Not set",
            f"Suggestion Channel: <#{suggestion_channel}>" if suggestion_channel else "Suggestion Channel: Not set",
            f"Auto-Role: <@&{autorole}>" if autorole else "Auto-Role: Not set",
        ]
        await ctx.send("\n".join(lines))


async def setup(bot):
    await bot.add_cog(Settings(bot))
