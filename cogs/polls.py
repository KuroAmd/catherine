import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Polls(commands.Cog):
    """Polls with emoji reactions, Suggestion box, and Quote system."""

    def __init__(self, bot):
        self.bot = bot
        self.emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
        self.polls = {}  # message_id -> {question, options}

    # ---------------- CREATEPOLL ----------------
    @app_commands.command(name="createpoll", description="Create a poll with emoji reactions")
    @app_commands.describe(question="Poll question", option1="Option 1", option2="Option 2", option3="Option 3")
    async def poll_slash(self, interaction: discord.Interaction, question: str, option1: str, option2: str, option3: str = None):
        await interaction.response.defer(thinking=True)
        options = [option1, option2]
        if option3:
            options.append(option3)
        description = "\n".join(f"{self.emojis[i]} {opt}" for i, opt in enumerate(options))
        embed = discord.Embed(title="📊 Poll", description=f"**{question}**\n{description}", color=discord.Color.blue())
        msg = await interaction.followup.send(embed=embed)
        for i in range(len(options)):
            await msg.add_reaction(self.emojis[i])
        self.polls[msg.id] = {"question": question, "options": options, "channel": msg.channel.id}

    @commands.command(name="createpoll")
    async def poll_prefix(self, ctx, question: str, option1: str, option2: str, option3: str = None):
        """Prefix command: create a poll."""
        options = [option1, option2]
        if option3:
            options.append(option3)
        description = "\n".join(f"{self.emojis[i]} {opt}" for i, opt in enumerate(options))
        embed = discord.Embed(title="📊 Poll", description=f"**{question}**\n{description}", color=discord.Color.blue())
        msg = await ctx.send(embed=embed)
        for i in range(len(options)):
            await msg.add_reaction(self.emojis[i])
        self.polls[msg.id] = {"question": question, "options": options, "channel": msg.channel.id}

    # ---------------- SUGGESTION BOX ----------------
    @app_commands.command(name="suggest", description="Submit a suggestion")
    @app_commands.describe(text="Your suggestion")
    async def suggest_slash(self, interaction: discord.Interaction, text: str):
        guild_id = interaction.guild.id
        channel_id = await db.get_guild_setting(guild_id, "suggestion_channel")
        if not channel_id:
            await interaction.response.send_message("No suggestion channel configured. Ask an admin to set one with `/setsuggestchannel`.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(int(channel_id))
        if not channel:
            await interaction.response.send_message("Suggestion channel not found.", ephemeral=True)
            return
        embed = discord.Embed(title="💡 Suggestion", description=text, color=discord.Color.green())
        embed.set_footer(text=f"By {interaction.user}", icon_url=interaction.user.display_avatar.url)
        msg = await channel.send(embed=embed)
        await msg.add_reaction("✅")
        await msg.add_reaction("❌")
        await interaction.response.send_message("Suggestion submitted!", ephemeral=True)

    @app_commands.command(name="setsuggestchannel", description="Set suggestion channel")
    @app_commands.describe(channel="Suggestion channel")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setsuggestchannel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await db.set_guild_setting(interaction.guild.id, "suggestion_channel", str(channel.id))
        await interaction.response.send_message(f"Suggestion channel set to {channel.mention}", ephemeral=True)

    @commands.command(name="suggest")
    async def suggest_prefix(self, ctx, *, text: str):
        """Prefix command: submit suggestion."""
        guild_id = ctx.guild.id
        channel_id = await db.get_guild_setting(guild_id, "suggestion_channel")
        if not channel_id:
            await ctx.send("No suggestion channel configured.")
            return
        channel = ctx.guild.get_channel(int(channel_id))
        if not channel:
            await ctx.send("Suggestion channel not found.")
            return
        embed = discord.Embed(title="💡 Suggestion", description=text, color=discord.Color.green())
        embed.set_footer(text=f"By {ctx.author}", icon_url=ctx.author.display_avatar.url)
        msg = await channel.send(embed=embed)
        await msg.add_reaction("✅")
        await msg.add_reaction("❌")
        await ctx.send("Suggestion submitted!", delete_after=5)

    @commands.command(name="setsuggestchannel")
    @commands.has_permissions(manage_guild=True)
    async def setsuggestchannel_prefix(self, ctx, channel: discord.TextChannel):
        await db.set_guild_setting(ctx.guild.id, "suggestion_channel", str(channel.id))
        await ctx.send(f"Suggestion channel set to {channel.mention}")

    # ---------------- QUOTE ----------------
    @app_commands.command(name="quote", description="Save a quote")
    @app_commands.describe(message="Quote text", author="Quote author")
    async def quote_slash(self, interaction: discord.Interaction, message: str, author: str = "Unknown"):
        embed = discord.Embed(title="💬 Quote", description=f"*{message}*", color=discord.Color.purple())
        embed.set_footer(text=f"— {author}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="randomquote", description="Show a random saved quote")
    async def randomquote_slash(self, interaction: discord.Interaction):
        quotes = [
            "The only way to do great work is to love what you do. — Steve Jobs",
            "Innovation distinguishes between a leader and a follower. — Steve Jobs",
            "Stay hungry, stay foolish. — Steve Jobs",
        ]
        import random
        quote = random.choice(quotes)
        await interaction.response.send_message(quote, ephemeral=True)

    @commands.command(name="quote")
    async def quote_prefix(self, ctx, *, message: str):
        """Prefix command: save a quote."""
        embed = discord.Embed(title="💬 Quote", description=f"*{message}*", color=discord.Color.purple())
        embed.set_footer(text="— Unknown")
        await ctx.send(embed=embed)

    @commands.command(name="randomquote")
    async def randomquote_prefix(self, ctx):
        import random
        quotes = [
            "The only way to do great work is to love what you do. — Steve Jobs",
            "Innovation distinguishes between a leader and a follower. — Steve Jobs",
            "Stay hungry, stay foolish. — Steve Jobs",
        ]
        quote = random.choice(quotes)
        await ctx.send(quote)


async def setup(bot):
    await bot.add_cog(Polls(bot))
