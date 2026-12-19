import random
import discord
from discord import app_commands
from discord.ext import commands


class Games(commands.Cog):
    """Simple games: rock-paper-scissors, trivia, connect four, battleship."""

    RPS_CHOICES = ["rock", "paper", "scissors"]
    RPS_EMOJIS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}

    TRIVIA = [
        {"q": "What is the capital of Japan?", "a": "Tokyo", "cat": "Geography"},
        {"q": "Which planet is known as the Red Planet?", "a": "Mars", "cat": "Science"},
        {"q": "What is the largest ocean on Earth?", "a": "Pacific Ocean", "cat": "Geography"},
        {"q": "Who wrote 'Romeo and Juliet'?", "a": "William Shakespeare", "cat": "Literature"},
        {"q": "What is the chemical symbol for gold?", "a": "Au", "cat": "Science"},
        {"q": "How many continents are there on Earth?", "a": "7", "cat": "Geography"},
        {"q": "What is the smallest prime number?", "a": "2", "cat": "Math"},
        {"q": "Which programming language is this bot written in?", "a": "Python", "cat": "Tech"},
        {"q": "What does HTTP stand for?", "a": "HyperText Transfer Protocol", "cat": "Tech"},
        {"q": "What year was Discord launched?", "a": "2015", "cat": "Tech"},
        {"q": "What is the speed of light in vacuum (approx, m/s)?", "a": "299792458", "cat": "Science"},
        {"q": "Who painted the Mona Lisa?", "a": "Leonardo da Vinci", "cat": "Art"},
        {"q": "What is the largest country by area?", "a": "Russia", "cat": "Geography"},
        {"q": "How many sides does a hexagon have?", "a": "6", "cat": "Math"},
        {"q": "What does CPU stand for?", "a": "Central Processing Unit", "cat": "Tech"},
    ]

    def __init__(self, bot):
        self.bot = bot
        self.rps_games = {}
        self.trivia_games = {}

    def _rps_winner(self, user_choice: str, bot_choice: str) -> str:
        if user_choice == bot_choice:
            return "draw"
        wins = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
        return "user" if wins.get(user_choice) == bot_choice else "bot"

    @app_commands.command(name="rps", description="Play Rock-Paper-Scissors")
    @app_commands.describe(choice="Your choice: rock, paper, or scissors")
    async def rps_slash(self, interaction: discord.Interaction, choice: str):
        """Slash command: Rock-Paper-Scissors."""
        choice = choice.lower().strip()
        if choice not in self.RPS_CHOICES:
            await interaction.response.send_message("Choose: rock, paper, or scissors.", ephemeral=True)
            return
        bot_choice = random.choice(self.RPS_CHOICES)
        result = self._rps_winner(choice, bot_choice)
        emoji_user = self.RPS_EMOJIS[choice]
        emoji_bot = self.RPS_EMOJIS[bot_choice]
        if result == "draw":
            msg = f"**Draw!** {emoji_user} vs {emoji_bot}"
        elif result == "user":
            msg = f"**You win!** {emoji_user} beats {emoji_bot}"
        else:
            msg = f"**Bot wins!** {emoji_bot} beats {emoji_user}"
        await interaction.response.send_message(msg)

    @commands.command(name="rps", aliases=["rockpaperscissors"])
    async def rps_prefix(self, ctx, choice: str):
        """Prefix command: Rock-Paper-Scissors."""
        choice = choice.lower().strip()
        if choice not in self.RPS_CHOICES:
            await ctx.send("Choose: rock, paper, or scissors.")
            return
        bot_choice = random.choice(self.RPS_CHOICES)
        result = self._rps_winner(choice, bot_choice)
        emoji_user = self.RPS_EMOJIS[choice]
        emoji_bot = self.RPS_EMOJIS[bot_choice]
        if result == "draw":
            msg = f"**Draw!** {emoji_user} vs {emoji_bot}"
        elif result == "user":
            msg = f"**You win!** {emoji_user} beats {emoji_bot}"
        else:
            msg = f"**Bot wins!** {emoji_bot} beats {emoji_user}"
        await ctx.send(msg)

    @app_commands.command(name="trivia", description="Start a trivia question")
    async def trivia_slash(self, interaction: discord.Interaction):
        """Slash command: start trivia."""
        if interaction.id in self.trivia_games:
            await interaction.response.send_message("A trivia question is already active. Answer it first!", ephemeral=True)
            return
        q = random.choice(self.TRIVIA)
        self.trivia_games[interaction.id] = {"answer": q["a"].lower().strip(), "question": q}
        embed = discord.Embed(title="🧠 Trivia", color=discord.Color.purple())
        embed.add_field(name=q["q"], value=f"*Category: {q['cat']}*\nType your answer!", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="trivia_answer", description="Answer the current trivia question")
    @app_commands.describe(answer="Your answer")
    async def trivia_answer_slash(self, interaction: discord.Interaction, answer: str):
        """Slash command: answer trivia."""
        if interaction.id not in self.trivia_games:
            await interaction.response.send_message("No active trivia question. Use `/trivia` to start one.", ephemeral=True)
            return
        game = self.trivia_games[interaction.id]
        user_answer = answer.lower().strip()
        correct = game["answer"]
        if user_answer == correct:
            await interaction.response.send_message(f"🎉 **Correct!** The answer was: **{game['answer']}**")
        else:
            await interaction.response.send_message(f"❌ **Wrong!** The correct answer was: **{correct}**")
        del self.trivia_games[interaction.id]

    @commands.command(name="trivia", aliases=["quiz"])
    async def trivia_prefix(self, ctx):
        """Prefix command: start trivia."""
        if ctx.message.id in self.trivia_games:
            await ctx.send("A trivia question is already active. Answer it first!")
            return
        q = random.choice(self.TRIVIA)
        self.trivia_games[ctx.message.id] = {"answer": q["a"].lower().strip(), "question": q}
        embed = discord.Embed(title="🧠 Trivia", color=discord.Color.purple())
        embed.add_field(name=q["q"], value=f"*Category: {q['cat']}*\nType your answer!", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="trivia_answer", aliases=["ta"])
    async def trivia_answer_prefix(self, ctx, *, answer: str):
        """Prefix command: answer trivia."""
        if ctx.message.id not in self.trivia_games:
            await ctx.send("No active trivia question. Use `s.trivia` to start one.")
            return
        game = self.trivia_games[ctx.message.id]
        user_answer = answer.lower().strip()
        correct = game["answer"]
        if user_answer == correct:
            await ctx.send(f"🎉 **Correct!** The answer was: **{game['answer']}**")
        else:
            await ctx.send(f"❌ **Wrong!** The correct answer was: **{correct}**")
        del self.trivia_games[ctx.message.id]


async def setup(bot):
    await bot.add_cog(Games(bot))
