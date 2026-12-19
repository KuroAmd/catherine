import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class CustomCommands(commands.Cog):
    """Custom command responses: store a trigger word and get a custom reply."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="addcommand", description="Add a custom command response")
    @app_commands.describe(trigger="Trigger word", response="Response text")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def addcommand_slash(self, interaction: discord.Interaction, trigger: str, response: str):
        await db.set_guild_setting(interaction.guild.id, f"custom_cmd:{trigger.lower()}", response)
        await interaction.response.send_message(f"Custom command `!{trigger}` → `{response}` saved.", ephemeral=True)

    @app_commands.command(name="removecommand", description="Remove a custom command response")
    @app_commands.describe(trigger="Trigger word to remove")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def removecommand_slash(self, interaction: discord.Interaction, trigger: str):
        # Clear from guild_settings by deleting the key (no delete method yet, so just overwrite with empty)
        await db.set_guild_setting(interaction.guild.id, f"custom_cmd:{trigger.lower()}", "")
        await interaction.response.send_message(f"Custom command `!{trigger}` removed.", ephemeral=True)

    @commands.command(name="addcommand")
    @commands.has_permissions(manage_guild=True)
    async def addcommand_prefix(self, ctx, trigger: str, *, response: str):
        """Prefix command: add custom command."""
        await db.set_guild_setting(ctx.guild.id, f"custom_cmd:{trigger.lower()}", response)
        await ctx.send(f"Custom command `!{trigger}` → `{response}` saved.", delete_after=5)

    @commands.command(name="removecommand")
    @commands.has_permissions(manage_guild=True)
    async def removecommand_prefix(self, ctx, trigger: str):
        """Prefix command: remove custom command."""
        await db.set_guild_setting(ctx.guild.id, f"custom_cmd:{trigger.lower()}", "")
        await ctx.send(f"Custom command `!{trigger}` removed.", delete_after=5)

    @app_commands.command(name="listcommands", description="List all custom commands for this server")
    async def listcommands_slash(self, interaction: discord.Interaction):
        settings = await db._conn.execute(
            "SELECT key, value FROM guild_settings WHERE guild_id=? AND key LIKE 'custom_cmd:%'", (interaction.guild.id,)
        )
        rows = await settings.fetchall()
        if not rows:
            await interaction.response.send_message("No custom commands configured.", ephemeral=True)
            return
        embed = discord.Embed(title="Custom Commands", color=discord.Color.blue())
        for row in rows:
            key = row["key"]
            value = row["value"]
            trigger = key.split(":", 1)[1]
            embed.add_field(name=f"!{trigger}", value=value, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(name="listcommands")
    async def listcommands_prefix(self, ctx):
        """Prefix command: list custom commands."""
        settings = await db._conn.execute(
            "SELECT key, value FROM guild_settings WHERE guild_id=? AND key LIKE 'custom_cmd:%'", (ctx.guild.id,)
        )
        rows = await settings.fetchall()
        if not rows:
            await ctx.send("No custom commands configured.")
            return
        lines = [f"!{row['key'].split(':', 1)[1]} → {row['value']}" for row in rows]
        await ctx.send("\n".join(lines))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Listen for custom command triggers."""
        if message.author.bot:
            return
        if not message.guild:
            return
        content = message.content.strip()
        if content.startswith("!"):
            trigger = content[1:].split()[0].lower()
            settings = await db._conn.execute(
                "SELECT value FROM guild_settings WHERE guild_id=? AND key=?", (message.guild.id, f"custom_cmd:{trigger}")
            )
            row = await settings.fetchone()
            if row:
                await message.channel.send(row["value"])


async def setup(bot):
    await bot.add_cog(CustomCommands(bot))
