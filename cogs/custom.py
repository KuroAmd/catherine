import discord
from discord import app_commands
from discord.ext import commands

from config import DEFAULT_PREFIXES
from database.database import db


class CustomCmd(commands.Cog):
    """Per-guild custom command triggers using the server's active prefix."""

    def __init__(self, bot):
        self.bot = bot

    async def cog_check(self, ctx: commands.Context) -> bool:
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    async def _guild_prefix(self, guild_id: int) -> str:
        custom = await db.get_guild_setting(guild_id, "prefix")
        return custom or DEFAULT_PREFIXES[0]

    @commands.hybrid_command(name="addcommand", description="Add a custom trigger/response command")
    @app_commands.describe(trigger="Trigger word (without prefix)", response="Reply text")
    @commands.has_permissions(manage_guild=True)
    async def addcommand(self, ctx: commands.Context, trigger: str, *, response: str):
        key = trigger.strip().lower()
        if not key:
            await ctx.send("Trigger cannot be empty.")
            return
        await db.set_guild_setting(ctx.guild.id, f"custom_cmd:{key}", response)
        prefix = await self._guild_prefix(ctx.guild.id)
        await ctx.send(f"Saved custom command `{prefix}{key}`.")

    @commands.hybrid_command(name="removecommand", description="Remove a custom command")
    @app_commands.describe(trigger="Trigger word to remove")
    @commands.has_permissions(manage_guild=True)
    async def removecommand(self, ctx: commands.Context, trigger: str):
        key = trigger.strip().lower()
        await db.delete_guild_setting(ctx.guild.id, f"custom_cmd:{key}")
        await ctx.send(f"Removed custom command `{key}`.")

    @commands.hybrid_command(name="listcommands", description="List all custom commands in this server")
    async def listcommands(self, ctx: commands.Context):
        async with db._conn.execute(
            "SELECT key, value FROM guild_settings WHERE guild_id=? AND key LIKE 'custom_cmd:%' ORDER BY key",
            (ctx.guild.id,),
        ) as cursor:
            rows = await cursor.fetchall()
        if not rows:
            await ctx.send("No custom commands configured.")
            return
        prefix = await self._guild_prefix(ctx.guild.id)
        lines = [f"`{prefix}{row['key'].split(':', 1)[1]}` → {row['value'][:120]}" for row in rows[:20]]
        embed = discord.Embed(title="Custom Commands", description="\n".join(lines), color=discord.Color.blue())
        await ctx.send(embed=embed)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or db._conn is None:
            return
        prefix = await self._guild_prefix(message.guild.id)
        content = message.content.strip()
        if not content.startswith(prefix):
            return
        remainder = content[len(prefix):].strip()
        if not remainder:
            return
        trigger = remainder.split()[0].lower()
        value = await db.get_guild_setting(message.guild.id, f"custom_cmd:{trigger}")
        if value:
            try:
                await message.channel.send(value)
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(CustomCmd(bot))
