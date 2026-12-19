import random
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands


class Fun(commands.Cog):
    """Fun commands: coinflip, magic 8-ball, polls, and dice rolls."""

    EIGHT_BALL_ANSWERS = (
        "It is certain.", "It is decidedly so.", "Without a doubt.",
        "Yes definitely.", "You may rely on it.", "As I see it, yes.",
        "Most likely.", "Outlook good.", "Signs point to yes.",
        "Yes.", "Reply hazy, try again.", "Ask again later.",
        "Better not tell you now.", "Cannot predict now.",
        "Concentrate and ask again.", "Don't count on it.",
        "My reply is no.", "My sources say no.",
        "Outlook not so good.", "Very doubtful.",
    )
    POLL_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="coinflip", aliases=["cf"], description="Flip a coin and optionally guess heads or tails")
    @app_commands.describe(guess="Your guess")
    async def coinflip(self, ctx: commands.Context, guess: Literal["heads", "tails"] = "heads"):
        result = random.choice(("heads", "tails"))
        if result == guess:
            await ctx.send(f"🪙 It's **{result.title()}**! You won! 🎉")
        else:
            await ctx.send(f"🪙 It's **{result.title()}**! You lost. 😢")

    @commands.hybrid_command(name="8ball", aliases=["magic", "eightball"], description="Ask the magic 8-ball a question")
    @app_commands.describe(question="Your yes/no question")
    async def eight_ball(self, ctx: commands.Context, *, question: str):
        answer = random.choice(self.EIGHT_BALL_ANSWERS)
        embed = discord.Embed(title="🎱 Magic 8-Ball", color=discord.Color.dark_purple())
        embed.add_field(name="Question", value=question[:1024], inline=False)
        embed.add_field(name="Answer", value=f"**{answer}**", inline=False)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="poll", aliases=["vote"], description="Create a reaction poll (separate options with commas or |)")
    @app_commands.describe(question="Poll question", options="Comma-separated options (2-10)")
    async def poll(self, ctx: commands.Context, question: str, *, options: str):
        sep = "|" if "|" in options else ","
        opts = [o.strip() for o in options.split(sep) if o.strip()]
        if len(opts) < 2:
            await ctx.send("Provide at least 2 options (separated by commas or `|`).")
            return
        opts = opts[:10]
        description = "\n".join(f"{self.POLL_EMOJIS[i]} {opt}" for i, opt in enumerate(opts))
        embed = discord.Embed(title=f"📊 {question[:250]}", description=description, color=discord.Color.blue())
        embed.set_footer(text=f"Poll by {ctx.author.display_name}")
        msg = await ctx.send(embed=embed)
        for i in range(len(opts)):
            try:
                await msg.add_reaction(self.POLL_EMOJIS[i])
            except discord.HTTPException:
                break

    @commands.hybrid_command(name="roll", aliases=["dice"], description="Roll dice (e.g. 1d6, 2d20)")
    @app_commands.describe(dice="Dice format XdY (max 20d1000)")
    async def roll(self, ctx: commands.Context, dice: str = "1d6"):
        try:
            rolls_s, sides_s = dice.lower().split("d", 1)
            rolls, sides = int(rolls_s or 1), int(sides_s)
        except ValueError:
            await ctx.send("Format should be `XdY` (e.g. `1d6`, `2d20`).")
            return
        if not (1 <= rolls <= 20) or not (2 <= sides <= 1000):
            await ctx.send("Dice must be `1-20` rolls and `2-1000` sides.")
            return
        results = [random.randint(1, sides) for _ in range(rolls)]
        embed = discord.Embed(title="🎲 Dice Roll", color=discord.Color.purple())
        embed.add_field(
            name=f"Rolled {rolls}d{sides}",
            value=f"Results: **{', '.join(map(str, results))}**\nTotal: **{sum(results)}**",
            inline=False,
        )
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Fun(bot))
