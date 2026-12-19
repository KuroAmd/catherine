import discord
from discord import app_commands
from discord.ext import commands
from database.database import db
import random


class Fun(commands.Cog):
    """Fun and entertainment commands."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="coinflip", description="Flip a coin")
    async def coinflip_slash(self, interaction: discord.Interaction, guess: str):
        await interaction.response.defer(thinking=True)
        result = "Heads" if random.random() < 0.5 else "Tails"
        guessed = guess.capitalize()
        if guessed not in ("heads", "tails"):
            guessed = "heads"
        if result == guessed:
            await interaction.followup.send(f"It's **{result}**! You won! 🎉", ephemeral=True)
        else:
            await interaction.followup.send(f"It's **{result}**! You lost. 😢", ephemeral=True)

    @commands.command(name="coinflip", aliases=["cf"])
    async def coinflip_prefix(self, ctx, guess: str = "heads"):
        result = "Heads" if random.random() < 0.5 else "Tails"
        guessed = guess.capitalize()
        if result == guessed:
            await ctx.send(f"It's **{result}**! You won! 🎉")
        else:
            await ctx.send(f"It's **{result}**! You lost. 😢")

    @app_commands.command(name="8ball", description="Ask the magic 8-ball")
    @app_commands.describe(question="Your question for the 8-ball")
    async def eight_ball_slash(self, interaction: discord.Interaction, question: str):
        answers = [
            "It is certain", "It is decidedly so", "Without a doubt",
            "Yes definitely", "You may rely on it", "As I see it, yes",
            "Most likely", "Outlook good", "Signs point to yes",
            "Yes", "Reply hazy try again", "Ask again later",
            "Better not tell you now", "Cannot predict now",
            "Concentrate and ask again", "Don't count on it",
            "My reply is no", "My sources say no",
            "Outlook not so good", "Very doubtful"
        ]
        answer = random.choice(answers)
        await interaction.followup.send(f"Question: {question}\nAnswer: **{answer}**", ephemeral=True)

    @commands.command(name="8ball", aliases=["magic", "eightball"])
    async def eight_ball_prefix(self, ctx, *, question: str):
        answers = [
            "It is certain", "It is decidedly so", "Without a doubt",
            "Yes definitely", "You may rely on it", "As I see it, yes",
            "Most likely", "Outlook good", "Signs point to yes",
            "Yes", "Reply hazy try again", "Ask again later",
            "Better not tell you now", "Cannot predict now",
            "Concentrate and ask again", "Don't count on it",
            "My reply is no", "My sources say no",
            "Outlook not so good", "Very doubtful"
        ]
        answer = random.choice(answers)
        await ctx.send(f"Question: {question}\nAnswer: **{answer}**")

    @app_commands.command(name="poll", description="Create a poll")
    @app_commands.describe(question="Poll question", options="Comma-separated options (max 10)")
    async def poll_slash(self, interaction: discord.Interaction, question: str, options: str):
        await interaction.response.defer(thinking=True)
        opts = [o.strip() for o in options.split(",") if o.strip()]
        if len(opts) > 10:
            opts = opts[:10]
            await interaction.followup.send("Limited to 10 options.", ephemeral=True)
        elif len(opts) < 2:
            await interaction.followup.send("Please provide at least 2 options.", ephemeral=True)
            return

        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
        message = await interaction.followup.send(f"**Poll:** {question}\n" + "\n".join(f"{emojis[i]} {opt}" for i, opt in enumerate(opts)))

        for i in range(len(opts)):
            await message.add_reaction(emojis[i])

    @commands.command(name="poll", aliases=["vote"])
    async def poll_prefix(self, ctx, *, args: str):
        parts = args.split("|")
        if len(parts) < 2:
            await ctx.send("Usage: !poll <question> | <option1> | <option2> | ...")
            return

        question = parts[0].strip()
        opts = [p.strip() for p in parts[1:] if p.strip()]
        if len(opts) < 2:
            await ctx.send("Please provide at least 2 options.")
            return

        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
        message = await ctx.send(f"**Poll:** {question}\n" + "\n".join(f"{emojis[i]} {opt}" for i, opt in enumerate(opts)))

        for i in range(len(opts)):
            await message.add_reaction(emojis[i])

    @app_commands.command(name="roll", description="Roll dice")
    @app_commands.describe(dice="Dice format (e.g. 1d6, 2d20)")
    async def roll_slash(self, interaction: discord.Interaction, dice: str):
        await interaction.response.defer(thinking=True)
        try:
            rolls, limit = map(int, dice.split("d"))
        except ValueError:
            await interaction.followup.send("Format should be `XdY` where X is number of rolls and Y is sides (e.g., `1d6`).", ephemeral=True)
            return

        results = [random.randint(1, limit) for _ in range(rolls)]
        total = sum(results)
        embed = discord.Embed(title="🎲 Dice Roll", color=discord.Color.purple())
        embed.add_field(name=f"Rolled {dice}", value=f"Results: **{', '.join(str(r) for r in results)}**\nTotal: **{total}**", inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="roll", aliases=["dice"])
    async def roll_prefix(self, ctx, dice: str = "1d6"):
        try:
            rolls, limit = map(int, dice.split("d"))
        except ValueError:
            await ctx.send("Format should be `XdY` where X is number of rolls and Y is sides (e.g., `1d6`).")
            return

        results = [random.randint(1, limit) for _ in range(rolls)]
        total = sum(results)
        embed = discord.Embed(title="🎲 Dice Roll", color=discord.Color.purple())
        embed.add_field(name=f"Rolled {dice}", value=f"Results: **{', '.join(str(r) for r in results)}**\nTotal: **{total}**", inline=False)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Fun(bot))