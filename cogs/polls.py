import random
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from database.database import db


class Polls(commands.Cog):
    """Suggestions box and persistent per-server quote book. (For polls, use /poll in fun.py.)"""

    def __init__(self, bot):
        self.bot = bot

    async def cog_check(self, ctx: commands.Context) -> bool:
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    @commands.hybrid_command(name="suggest", description="Submit a suggestion to the server's suggestion channel")
    @app_commands.describe(text="Your suggestion")
    async def suggest(self, ctx: commands.Context, *, text: str):
        channel_id = await db.get_guild_setting(ctx.guild.id, "suggestion_channel")
        if not channel_id or not channel_id.isdigit():
            await ctx.send("No suggestion channel configured. Ask an admin to run `/setsuggestchannel`.")
            return
        channel = ctx.guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            await ctx.send("Suggestion channel not found.")
            return
        embed = discord.Embed(title="💡 Suggestion", description=text[:4000], color=discord.Color.green())
        embed.set_footer(text=f"By {ctx.author}", icon_url=ctx.author.display_avatar.url)
        msg = await channel.send(embed=embed)
        for emoji in ("✅", "❌"):
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException:
                pass
        await ctx.send("Suggestion submitted!", delete_after=5)

    @commands.hybrid_command(name="setsuggestchannel", description="Set the server's suggestion channel")
    @app_commands.describe(channel="Suggestion channel")
    @commands.has_permissions(manage_guild=True)
    async def setsuggestchannel(self, ctx: commands.Context, channel: discord.TextChannel):
        await db.set_guild_setting(ctx.guild.id, "suggestion_channel", str(channel.id))
        await ctx.send(f"Suggestion channel set to {channel.mention}.")

    @commands.hybrid_command(name="quote", description="Save a quote to this server's quote book")
    @app_commands.describe(message="Quote text", author="Quote author (optional)")
    async def quote(self, ctx: commands.Context, message: str, author: Optional[str] = None):
        by = author or ctx.author.display_name
        quotes = await db.get_list_setting(ctx.guild.id, "quotes")
        quotes.append(f"*{message}* — **{by}**")
        await db.set_list_setting(ctx.guild.id, "quotes", quotes)
        embed = discord.Embed(title="💬 Quote Saved", description=f"*{message}*", color=discord.Color.purple())
        embed.set_footer(text=f"— {by} (Quote #{len(quotes)})")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="randomquote", description="Show a random saved quote from this server")
    async def randomquote(self, ctx: commands.Context):
        quotes = await db.get_list_setting(ctx.guild.id, "quotes")
        if not quotes:
            await ctx.send("No saved quotes yet! Add one with `/quote`.")
            return
        embed = discord.Embed(title="💬 Random Quote", description=random.choice(quotes), color=discord.Color.purple())
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Polls(bot))
