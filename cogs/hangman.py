import json
import random
import os
import discord
from discord import app_commands
from discord.ext import commands
from pathlib import Path


class Hangman(commands.Cog):
    """Hangman game with difficulty levels, score tracking, and hints."""

    def __init__(self, bot):
        self.bot = bot
        self.games = {}  # key -> {"word": str, "guessed": set(), "wrong": int, "difficulty": str, "score": int}
        self.word_data = Path(__file__).parent.parent / "data" / "words.json"
        with self.word_data.open("r", encoding="utf-8") as f:
            self.words = json.load(f)

    def _load_word(self, difficulty="medium"):
        pool = self.words.get(difficulty, self.words["medium"])
        return random.choice(pool)

    @staticmethod
    def _display(word, guessed):
        return " ".join([ch if ch in guessed else "_" for ch in word])

    def new_word(self, difficulty="medium"):
        return self._load_word(difficulty)

    @app_commands.command(name="hangman", description="Start a hangman game")
    @app_commands.describe(difficulty="Difficulty: easy, medium, or hard")
    async def hangman_slash(self, interaction: discord.Interaction, difficulty: str = "medium"):
        difficulty = difficulty.lower()
        if difficulty not in ("easy", "medium", "hard"):
            await interaction.followup.send("Invalid difficulty. Choose: easy, medium, or hard.", ephemeral=True)
            return
        if interaction.id in self.games:
            await interaction.followup.send("A hangman game is already in progress. Use `!hangman restart` to restart.", ephemeral=True)
            return
        target = self.new_word(difficulty)
        self.games[interaction.id] = {"word": target, "guessed": set(), "wrong": 0, "difficulty": difficulty, "score": 0}
        await interaction.followup.send(
            f"🎯 **Hangman game started!**\nDifficulty: **{difficulty.title()}**\nWord: **{self._display(target, set())}**\nGuessed letters: 0 / Max wrong: 6\nUse `!hangman_guess <letter>` to guess."
        )

    @commands.command(name="hangman", aliases=["h"])
    async def hangman_prefix(self, ctx, difficulty: str = "medium"):
        difficulty = difficulty.lower()
        if difficulty not in ("easy", "medium", "hard"):
            await ctx.send("Invalid difficulty. Choose: easy, medium, or hard.")
            return
        if ctx.message.id in self.games:
            await ctx.send("A hangman game is already in progress. Use `!hangman restart` to restart.")
            return
        target = self.new_word(difficulty)
        self.games[ctx.message.id] = {"word": target, "guessed": set(), "wrong": 0, "difficulty": difficulty, "score": 0}
        await ctx.send(
            f"🎯 **Hangman game started!**\nDifficulty: **{difficulty.title()}**\nWord: **{self._display(target, set())}**\nGuessed letters: 0 / Max wrong: 6\nUse `!hangman_guess <letter>` to guess."
        )

    @app_commands.command(name="hangman_guess", description="Guess a letter in hangman")
    @app_commands.describe(letter="Single alphabetic character to guess")
    async def hangman_guess_slash(self, interaction: discord.Interaction, letter: str):
        if interaction.id not in self.games:
            await interaction.followup.send("No hangman game in progress. Use `hangman` to start one.", ephemeral=True)
            return
        letter = letter.strip().lower()
        if not letter or len(letter) != 1 or not letter.isalpha():
            await interaction.followup.send("Please enter a single alphabetic character.", ephemeral=True)
            return

        game = self.games[interaction.id]
        if letter in game["guessed"]:
            await interaction.followup.send(f"You already guessed '{letter}'. Try a different letter.")
            return

        game["guessed"].add(letter)
        if letter in game["word"]:
            display = self._display(game["word"], game["guessed"])
            if all(ch in game["guessed"] for ch in game["word"]):
                game["score"] += 1
                await interaction.followup.send(f"🎉 **Congratulations!** You guessed the word: **{game['word']}**! Score: +1")
                del self.games[interaction.id]
                return
            await interaction.followup.send(f"✅ **Correct!** '{letter}' is in the word.\nCurrent: **{display}**")
        else:
            game["wrong"] += 1
            if game["wrong"] >= 6:
                await interaction.followup.send(f"💀 **Game Over!** The word was: **{game['word']}**")
                del self.games[interaction.id]
            else:
                display = self._display(game["word"], game["guessed"])
                await interaction.followup.send(
                    f"❌ **Wrong guess!** '{letter}' is not in the word.\nWrong: {game['wrong']}/6\nCurrent: **{display}**"
                )

    @commands.command(name="hangman_guess", aliases=["hg", "hguess"])
    async def hangman_guess_prefix(self, ctx, letter: str):
        if ctx.message.id not in self.games:
            await ctx.send("No hangman game in progress. Use `hangman` to start one.")
            return
        letter = letter.strip().lower()
        if not letter or len(letter) != 1 or not letter.isalpha():
            await ctx.send("Please enter a single alphabetic character.")
            return

        game = self.games[ctx.message.id]
        if letter in game["guessed"]:
            await ctx.send(f"You already guessed '{letter}'. Try a different letter.")
            return

        game["guessed"].add(letter)
        if letter in game["word"]:
            display = self._display(game["word"], game["guessed"])
            if all(ch in game["guessed"] for ch in game["word"]):
                game["score"] += 1
                await ctx.send(f"🎉 **Congratulations!** You guessed the word: **{game['word']}**! Score: +1")
                del self.games[ctx.message.id]
                return
            await ctx.send(f"✅ **Correct!** '{letter}' is in the word.\nCurrent: **{display}**")
        else:
            game["wrong"] += 1
            if game["wrong"] >= 6:
                await ctx.send(f"💀 **Game Over!** The word was: **{game['word']}**")
                del self.games[ctx.message.id]
            else:
                display = self._display(game["word"], game["guessed"])
                await ctx.send(
                    f"❌ **Wrong guess!** '{letter}' is not in the word.\nWrong: {game['wrong']}/6\nCurrent: **{display}**"
                )

    @app_commands.command(name="hangman_hint", description="Get a hint (reveal a random letter)")
    async def hangman_hint_slash(self, interaction: discord.Interaction):
        if interaction.id not in self.games:
            await interaction.followup.send("No hangman game in progress.", ephemeral=True)
            return
        game = self.games[interaction.id]
        import string
        possible = [ch for ch in set(game["word"]) if ch not in game["guessed"]]
        if not possible:
            await interaction.followup.send("No letters left to hint! The word is fully guessed.", ephemeral=True)
            return
        hint_letter = random.choice(possible)
        game["guessed"].add(hint_letter)
        display = self._display(game["word"], game["guessed"])
        await interaction.followup.send(f"💡 **Hint!** The letter '{hint_letter}' is in the word.\nCurrent: **{display}**")

    @commands.command(name="hangman_hint", aliases=["hint"])
    async def hangman_hint_prefix(self, ctx):
        if ctx.message.id not in self.games:
            await ctx.send("No hangman game in progress. Use `hangman` to start one.")
            return
        game = self.games[ctx.message.id]
        import string
        possible = [ch for ch in set(game["word"]) if ch not in game["guessed"]]
        if not possible:
            await ctx.send("No letters left to hint! The word is fully guessed.")
            return
        hint_letter = random.choice(possible)
        game["guessed"].add(hint_letter)
        display = self._display(game["word"], game["guessed"])
        await ctx.send(f"💡 **Hint!** The letter '{hint_letter}' is in the word.\nCurrent: **{display}**")


class NumberGuess(commands.Cog):
    """Number guessing game (1-100)."""

    def __init__(self, bot):
        self.bot = bot
        self.games = {}

    @app_commands.command(name="guess", description="Start a number guessing game (1-100)")
    async def guess_slash(self, interaction: discord.Interaction):
        if interaction.id in self.games:
            await interaction.followup.send("A number guessing game is already in progress.", ephemeral=True)
            return
        target = random.randint(1, 100)
        self.games[interaction.id] = {"target": target, "guesses": 0}
        await interaction.followup.send(
            "🎲 I'm thinking of a number between 1 and 100!\nUse `!guess_check <number>` to make a guess."
        )

    @commands.command(name="guess", aliases=["g"])
    async def guess_prefix(self, ctx):
        if ctx.message.id in self.games:
            await ctx.send("A number guessing game is already in progress.")
            return
        target = random.randint(1, 100)
        self.games[ctx.message.id] = {"target": target, "guesses": 0}
        await ctx.send("🎲 I'm thinking of a number between 1 and 100! Use `!guess_check <number>` to make a guess.")

    @app_commands.command(name="guess_check", description="Submit a guess (1-100)")
    @app_commands.describe(guess="Your guess (1-100)")
    async def guess_check_slash(self, interaction: discord.Interaction, guess: int):
        if interaction.id not in self.games:
            await interaction.response.send_message("No number guessing game in progress. Use `!guess` to start.", ephemeral=True)
            return

        game = self.games[interaction.id]
        game["guesses"] += 1
        target = game["target"]

        if guess < target:
            await interaction.response.send_message(f"Too low! Try again. This was guess #{game['guesses']}.", ephemeral=True)
        elif guess > target:
            await interaction.response.send_message(f"Too high! Try again. This was guess #{game['guesses']}.", ephemeral=True)
        else:
            await interaction.response.send_message(f"🎉 **Correct!** The number was {target}. You guessed it in {game['guesses']} tries!", ephemeral=True)
            del self.games[interaction.id]

    @commands.command(name="guess_check", aliases=["gc"])
    async def guess_check_prefix(self, ctx, guess: int):
        if ctx.message.id not in self.games:
            await ctx.send("No number guessing game in progress. Use `!guess` to start.")
            return

        game = self.games[ctx.message.id]
        game["guesses"] += 1
        target = game["target"]

        if guess < target:
            await ctx.send(f"Too low! Try again. This was guess #{game['guesses']}.")
        elif guess > target:
            await ctx.send(f"Too high! Try again. This was guess #{game['guesses']}.")
        else:
            await ctx.send(f"🎉 **Correct!** The number was {target}. You guessed it in {game['guesses']} tries!")
            del self.games[ctx.message.id]


class TicTacToe(commands.Cog):
    """Tic-Tac-Toe game."""

    def __init__(self, bot):
        self.bot = bot
        self.games = {}

    def _render_board(self, board):
        lines = []
        for i in range(3):
            row = " | ".join(board[i*3:(i+1)*3])
            lines.append(str(i*3+1) + ". " + row)
        return "\n".join(lines)

    def _check_winner(self, board, player):
        wins = [(0, 1, 2), (3, 4, 5), (6, 7, 8),
                 (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
        return any(board[a] == board[b] == board[c] == player for a, b, c in wins)

    @app_commands.command(name="tictactoe", description="Start a tic-tac-toe game with an opponent")
    @app_commands.describe(opponent="The opponent to play against")
    async def tictactoe_slash(self, interaction: discord.Interaction, opponent: discord.Member):
        if interaction.id in self.games:
            await interaction.response.send_message("A tic-tac-toe game is already in progress.", ephemeral=True)
            return
        self.games[interaction.id] = {"board": [" "] * 9, "turn": "X"}
        embed = discord.Embed(title="🎯 Tic-Tac-Toe", color=discord.Color.blue())
        embed.description = self._render_board(self.games[interaction.id]["board"])
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(name="tictactoe", aliases=["ttt"])
    async def tictactoe_prefix(self, ctx, opponent: discord.Member = None):
        if ctx.message.id in self.games:
            await ctx.send("A tic-tac-toe game is already in progress.")
            return
        if not opponent:
            await ctx.send("Please mention an opponent to play against. Usage: `!tictactoe @User`")
            return
        self.games[ctx.message.id] = {"board": [" "] * 9, "turn": "X"}
        embed = discord.Embed(title="🎯 Tic-Tac-Toe", color=discord.Color.blue())
        embed.description = self._render_board(self.games[ctx.message.id]["board"])
        await ctx.send(embed=embed)

    @app_commands.command(name="tictactoe_play", description="Make a move (1-9)")
    @app_commands.describe(position="Position 1-9 on the board")
    async def tictactoe_play_slash(self, interaction: discord.Interaction, position: int):
        if interaction.id not in self.games:
            await interaction.response.send_message("No tic-tac-toe game in progress. Use `tictactoe` to start.", ephemeral=True)
            return

        game = self.games[interaction.id]
        pos = position - 1
        if pos < 0 or pos > 8 or game["board"][pos] != " ":
            await interaction.response.send_message("Invalid position. Choose an empty spot 1-9.", ephemeral=True)
            return

        game["board"][pos] = game["turn"]
        winner = self._check_winner(game["board"], game["turn"])
        if winner:
            embed = discord.Embed(title="🎉 Winner!", color=discord.Color.green())
            embed.description = f"{game['turn']} wins!\n{self._render_board(game['board'])}"
            del self.games[interaction.id]
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if " " not in game["board"]:
            embed = discord.Embed(title="🤝 Draw!", color=discord.Color.orange())
            embed.description = "The game is a draw!\n" + self._render_board(game["board"])
            del self.games[interaction.id]
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        game["turn"] = "O" if game["turn"] == "X" else "X"
        embed = discord.Embed(title="🎯 Tic-Tac-Toe", color=discord.Color.blue())
        embed.description = f"**Next turn:** {game['turn']}\n{self._render_board(game['board'])}"
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(name="tictactoe_play", aliases=["tttplay"])
    async def tictactoe_play_prefix(self, ctx, position: int):
        if ctx.message.id not in self.games:
            await ctx.send("No tic-tac-toe game in progress. Use `!tictactoe @User` to start.")
            return

        game = self.games[ctx.message.id]
        pos = position - 1
        if pos < 0 or pos > 8 or game["board"][pos] != " ":
            await ctx.send("Invalid position. Choose an empty spot 1-9.")
            return

        game["board"][pos] = game["turn"]
        winner = self._check_winner(game["board"], game["turn"])
        if winner:
            await ctx.send(f"{game['turn']} wins!\n{self._render_board(game['board'])}")
            del self.games[ctx.message.id]
            return

        if " " not in game["board"]:
            await ctx.send("The game is a draw!\n" + self._render_board(game["board"]))
            del self.games[ctx.message.id]
            return

        game["turn"] = "O" if game["turn"] == "X" else "X"
        await ctx.send(f"**Next turn:** {game['turn']}\n{self._render_board(game['board'])}")


async def setup(bot):
    await bot.add_cog(Hangman(bot))
    await bot.add_cog(NumberGuess(bot))
    await bot.add_cog(TicTacToe(bot))