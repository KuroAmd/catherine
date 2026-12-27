import asyncio
import html
import json
import random
from pathlib import Path
from typing import Literal, Optional
from config import DEFAULT_PREFIX

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

HANGMAN_STAGES = [
    "```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========```",
]

class TicTacToeButton(discord.ui.Button):
    def __init__(self, row: int, col: int):
        super().__init__(style=discord.ButtonStyle.secondary, label="\u200b", row=row)
        self.row_idx = row
        self.col_idx = col

    async def callback(self, interaction: discord.Interaction):
        view: TicTacToeView = self.view  # type: ignore
        if interaction.user.id != view.current_player.id:
            await interaction.response.send_message("It's not your turn!", ephemeral=True)
            return

        mark = view.marks[view.current_player.id]
        self.label = mark
        self.style = discord.ButtonStyle.danger if mark == "X" else discord.ButtonStyle.primary
        self.disabled = True
        view.board[self.row_idx * 3 + self.col_idx] = mark

        if view.check_winner(mark):
            view.disable_all()
            await interaction.response.edit_message(
                content=f"🎉 **{view.current_player.mention} ({mark}) wins!**",
                view=view,
            )
            view.stop()
            return

        if " " not in view.board:
            view.disable_all()
            await interaction.response.edit_message(
                content="🤝 **It's a draw!**",
                view=view,
            )
            view.stop()
            return

        view.current_player = view.player2 if view.current_player.id == view.player1.id else view.player1
        next_mark = view.marks[view.current_player.id]
        await interaction.response.edit_message(
            content=f"**Tic-Tac-Toe:** {view.player1.mention} (X) vs {view.player2.mention} (O)\nNext turn: {view.current_player.mention} ({next_mark})",
            view=view,
        )


class TicTacToeView(discord.ui.View):
    def __init__(self, player1: discord.Member, player2: discord.Member):
        super().__init__(timeout=180)
        self.player1 = player1
        self.player2 = player2
        self.current_player = player1
        self.marks = {player1.id: "X", player2.id: "O"}
        self.board = [" "] * 9
        for r in range(3):
            for c in range(3):
                self.add_item(TicTacToeButton(r, c))

    def check_winner(self, mark: str) -> bool:
        wins = (
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6),
        )
        return any(self.board[a] == self.board[b] == self.board[c] == mark for a, b, c in wins)

    def disable_all(self):
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True


class TriviaView(discord.ui.View):
    def __init__(self, owner_id: int, correct_answer: str, choices: list[str]):
        super().__init__(timeout=30)
        self.owner_id = owner_id
        self.correct_answer = correct_answer
        self.answered = False
        for choice in choices[:4]:
            btn = discord.ui.Button(label=choice[:80], style=discord.ButtonStyle.secondary)
            btn.callback = self._make_callback(choice)
            self.add_item(btn)

    def _make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
            if self.answered:
                await interaction.response.send_message("This question has already been answered.", ephemeral=True)
                return
            self.answered = True
            for item in self.children:
                if isinstance(item, discord.ui.Button):
                    item.disabled = True
                    if item.label == self.correct_answer[:80]:
                        item.style = discord.ButtonStyle.success
                    elif item.label == choice[:80]:
                        item.style = discord.ButtonStyle.danger
            if choice == self.correct_answer:
                msg = f"🎉 {interaction.user.mention} got it right! Answer: **{self.correct_answer}**"
            else:
                msg = f"❌ Wrong, {interaction.user.mention}! Correct answer: **{self.correct_answer}**"
            await interaction.response.edit_message(content=msg, view=self)
            self.stop()
        return callback


class Games(commands.Cog):
    """Merged games cog: RPS, live Trivia, Hangman, Number Guess, interactive Tic-Tac-Toe, and Words speed-typing."""

    RPS_CHOICES = ("rock", "paper", "scissors")
    RPS_EMOJIS = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}

    FALLBACK_TRIVIA = [
        {"q": "What is the capital of Japan?", "a": "Tokyo", "choices": ["Tokyo", "Kyoto", "Osaka", "Seoul"], "cat": "Geography"},
        {"q": "Which planet is known as the Red Planet?", "a": "Mars", "choices": ["Mars", "Venus", "Jupiter", "Saturn"], "cat": "Science"},
        {"q": "What is the chemical symbol for gold?", "a": "Au", "choices": ["Au", "Ag", "Gd", "Go"], "cat": "Science"},
        {"q": "What year was Discord launched?", "a": "2015", "choices": ["2014", "2015", "2016", "2017"], "cat": "Tech"},
        {"q": "What does HTTP stand for?", "a": "HyperText Transfer Protocol", "choices": ["HyperText Transfer Protocol", "High Transfer Text Protocol", "Hyperlink Tool Transport Process", "Host Transfer Type Protocol"], "cat": "Tech"},
    ]

    def __init__(self, bot):
        self.bot = bot
        self.hangman_games: dict[tuple[int, int], dict] = {}
        self.guess_games: dict[tuple[int, int], dict] = {}
        self.trivia_games: dict[tuple[int, int], dict] = {}
        self.session: Optional[aiohttp.ClientSession] = None

        word_file = Path(__file__).parent.parent / "data" / "words.json"
        with word_file.open("r", encoding="utf-8") as f:
            self.word_bank = json.load(f)

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    @staticmethod
    def _game_key(ctx: commands.Context) -> tuple[int, int]:
        return (ctx.channel.id, ctx.author.id)

    @staticmethod
    def _display_word(word: str, guessed: set[str]) -> str:
        return " ".join(ch if ch in guessed else "_" for ch in word)

    def _pick_word(self, difficulty: str = "medium") -> str:
        pool = self.word_bank.get(difficulty) or self.word_bank.get("medium") or ["catherine"]
        return random.choice(pool).lower()

    # ------------------------------------------------------------------
    # Rock-Paper-Scissors
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="rps", aliases=["rockpaperscissors"], description="Play Rock-Paper-Scissors")
    @app_commands.describe(choice="Your choice")
    async def rps(self, ctx: commands.Context, choice: Literal["rock", "paper", "scissors"]):
        bot_choice = random.choice(self.RPS_CHOICES)
        wins = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
        eu, eb = self.RPS_EMOJIS[choice], self.RPS_EMOJIS[bot_choice]
        if choice == bot_choice:
            msg = f"**Draw!** {eu} vs {eb}"
        elif wins[choice] == bot_choice:
            msg = f"**You win!** {eu} beats {eb}"
        else:
            msg = f"**I win!** {eb} beats {eu}"
        await ctx.send(msg)

    # ------------------------------------------------------------------
    # Trivia (Open Trivia DB API + fallback, interactive buttons)
    # ------------------------------------------------------------------

    async def _fetch_trivia(self) -> dict:
        if self.session:
            try:
                async with self.session.get("https://opentdb.com/api.php?amount=1&type=multiple") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        results = data.get("results", [])
                        if results:
                            item = results[0]
                            answer = html.unescape(item["correct_answer"])
                            choices = [html.unescape(c) for c in item["incorrect_answers"]] + [answer]
                            random.shuffle(choices)
                            return {
                                "q": html.unescape(item["question"]),
                                "a": answer,
                                "choices": choices,
                                "cat": html.unescape(item.get("category", "General")),
                            }
            except Exception:
                pass
        item = random.choice(self.FALLBACK_TRIVIA)
        choices = list(item["choices"])
        random.shuffle(choices)
        return {**item, "choices": choices}

    @commands.hybrid_command(name="trivia", aliases=["quiz"], description="Start a trivia question with buttons")
    async def trivia(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        q = await self._fetch_trivia()
        self.trivia_games[self._game_key(ctx)] = {"answer": q["a"].lower().strip(), "question": q}
        embed = discord.Embed(
            title="🧠 Trivia",
            description=q["q"],
            color=discord.Color.purple(),
        )
        embed.set_footer(text=f"Category: {q['cat']} • 30s to answer")
        view = TriviaView(ctx.author.id, q["a"], q["choices"])
        await ctx.send(embed=embed, view=view)

    @commands.command(name="trivia_answer", aliases=["ta"], help="Answer your active trivia question (text fallback)")
    async def trivia_answer(self, ctx: commands.Context, *, answer: str):
        key = self._game_key(ctx)
        game = self.trivia_games.pop(key, None)
        if not game:
            await ctx.send("No active trivia question. Use `/trivia` to start one.")
            return
        correct = game["answer"]
        if answer.lower().strip() == correct:
            await ctx.send(f"🎉 **Correct!** The answer was: **{game['question']['a']}**")
        else:
            await ctx.send(f"❌ **Wrong!** The correct answer was: **{game['question']['a']}**")

    # ------------------------------------------------------------------
    # Hangman
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="hangman", aliases=["h"], description="Start a hangman game")
    @app_commands.describe(difficulty="Difficulty: easy, medium, or hard")
    async def hangman(self, ctx: commands.Context, difficulty: Literal["easy", "medium", "hard"] = "medium"):
        key = self._game_key(ctx)
        if key in self.hangman_games:
            await ctx.send("You already have a hangman game running in this channel! Use `hangman_guess <letter>` or `hangman_stop`.")
            return
        target = self._pick_word(difficulty)
        self.hangman_games[key] = {"word": target, "guessed": set(), "wrong": 0, "difficulty": difficulty}
        embed = discord.Embed(
            title=f"🎯 Hangman ({difficulty.title()})",
            description=f"{HANGMAN_STAGES[0]}\n**Word:** `{self._display_word(target, set())}`\nWrong: `0/6`",
            color=discord.Color.blue(),
        )
        embed.set_footer(text=f"Guess with /hangman_guess <letter> or {DEFAULT_PREFIX}hg <letter>")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="hangman_guess", aliases=["hg", "hguess"], description="Guess a letter in your active hangman game")
    @app_commands.describe(letter="Single letter to guess")
    async def hangman_guess(self, ctx: commands.Context, letter: str):
        key = self._game_key(ctx)
        game = self.hangman_games.get(key)
        if not game:
            await ctx.send("No active hangman game. Start one with `/hangman`!")
            return
        letter = letter.strip().lower()
        if len(letter) != 1 or not letter.isalpha():
            await ctx.send("Please enter a single alphabetic letter.")
            return
        if letter in game["guessed"]:
            await ctx.send(f"You already guessed `{letter}`.")
            return

        game["guessed"].add(letter)
        word = game["word"]
        if letter in word:
            if all(ch in game["guessed"] for ch in word):
                del self.hangman_games[key]
                await ctx.send(f"🎉 **You win!** The word was **{word}**!")
                return
            status = f"✅ `{letter}` is in the word!"
        else:
            game["wrong"] += 1
            if game["wrong"] >= 6:
                del self.hangman_games[key]
                await ctx.send(f"{HANGMAN_STAGES[6]}\n💀 **Game Over!** The word was **{word}**.")
                return
            status = f"❌ `{letter}` is not in the word."

        stage = HANGMAN_STAGES[min(game["wrong"], 6)]
        guessed_str = ", ".join(sorted(game["guessed"]))
        embed = discord.Embed(
            title=f"🎯 Hangman ({game['difficulty'].title()})",
            description=(
                f"{status}\n{stage}\n**Word:** `{self._display_word(word, game['guessed'])}`\n"
                f"Wrong: `{game['wrong']}/6` • Guessed: `{guessed_str}`"
            ),
            color=discord.Color.blue(),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="hangman_hint", aliases=["hint"], description="Reveal one random letter in your hangman game")
    async def hangman_hint(self, ctx: commands.Context):
        key = self._game_key(ctx)
        game = self.hangman_games.get(key)
        if not game:
            await ctx.send("No active hangman game.")
            return
        remaining = [ch for ch in set(game["word"]) if ch not in game["guessed"]]
        if not remaining:
            await ctx.send("No letters left to reveal!")
            return
        hint_letter = random.choice(remaining)
        game["guessed"].add(hint_letter)
        await ctx.send(f"💡 Hint: `{hint_letter}`\n**Word:** `{self._display_word(game['word'], game['guessed'])}`")

    @commands.command(name="hangman_stop", help="End your active hangman game")
    async def hangman_stop(self, ctx: commands.Context):
        game = self.hangman_games.pop(self._game_key(ctx), None)
        if game:
            await ctx.send(f"Hangman stopped. The word was **{game['word']}**.")
        else:
            await ctx.send("No active hangman game to stop.")

    # ------------------------------------------------------------------
    # Number Guess
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="guess", aliases=["g"], description="Start a number guessing game (1-100)")
    async def guess(self, ctx: commands.Context):
        key = self._game_key(ctx)
        self.guess_games[key] = {"target": random.randint(1, 100), "guesses": 0}
        await ctx.send(f"🎲 I'm thinking of a number between **1 and 100**! Guess with `/guess_check <number>` or `{DEFAULT_PREFIX}gc <number>`.")

    @commands.hybrid_command(name="guess_check", aliases=["gc"], description="Submit a number guess (1-100)")
    async def guess_check(self, ctx: commands.Context, number: int):
        key = self._game_key(ctx)
        game = self.guess_games.get(key)
        if not game:
            await ctx.send("No active guessing game. Start one with `/guess`.")
            return
        game["guesses"] += 1
        target = game["target"]
        if number < target:
            await ctx.send(f"Too low! (Guess #{game['guesses']})")
        elif number > target:
            await ctx.send(f"Too high! (Guess #{game['guesses']})")
        else:
            del self.guess_games[key]
            await ctx.send(f"🎉 **Correct!** The number was **{target}**. Tries: **{game['guesses']}**.")

    # ------------------------------------------------------------------
    # Tic-Tac-Toe (interactive buttons)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="tictactoe", aliases=["ttt", "xno"], description="Play interactive button Tic-Tac-Toe")
    @app_commands.describe(opponent="Member to play against")
    async def tictactoe(self, ctx: commands.Context, opponent: discord.Member):
        if opponent.bot:
            await ctx.send("Can't play Tic-Tac-Toe against a bot.")
            return
        if opponent.id == ctx.author.id:
            await ctx.send("Pick someone else as your opponent!")
            return
        view = TicTacToeView(ctx.author, opponent)
        await ctx.send(
            content=f"**Tic-Tac-Toe:** {ctx.author.mention} (X) vs {opponent.mention} (O)\nFirst turn: {ctx.author.mention} (X)",
            view=view,
        )

    # ------------------------------------------------------------------
    # Words speed-typing game (EN / AR) — restored from old cog3.py
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="words", description="Speed-typing word challenge")
    @app_commands.describe(seconds="Time limit in seconds (3-30)")
    async def words(self, ctx: commands.Context, seconds: int = 7):
        seconds = max(3, min(30, seconds))
        word = self._pick_word("medium")
        prompt = f"Type this within {seconds} seconds!"
        embed = discord.Embed(title=word, description=prompt, color=discord.Color.gold())
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip().lower() == word.lower()

        try:
            msg = await self.bot.wait_for("message", check=check, timeout=seconds)
            win_text = f"Nice one, {msg.author.mention}! 🎉"
            await msg.reply(win_text)
        except asyncio.TimeoutError:
            timeout_text = f"Time's up! The word was: **{word}**"
            await ctx.send(timeout_text)

    # ------------------------------------------------------------------
    # Fun commands (from fun.py)
    # ------------------------------------------------------------------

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

    @commands.hybrid_command(name="poll", aliases=["vote"], description="Create a reaction poll (separate options with commas or |)")
    @app_commands.describe(question="Poll question", options="Comma-separated options (2-10)")
    async def poll(self, ctx: commands.Context, question: str, *, options: str):
        sep = "|" if "|" in options else ","
        opts = [o.strip() for o in options.split(sep) if o.strip()]
        if len(opts) < 2:
            await ctx.send("Provide at least 2 options (separated by commas or `|`).")
            return
        opts = opts[:10]
        POLL_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")
        description = "\n".join(f"{POLL_EMOJIS[i]} {opt}" for i, opt in enumerate(opts))
        embed = discord.Embed(title=f"📊 {question[:250]}", description=description, color=discord.Color.blue())
        embed.set_footer(text=f"Poll by {ctx.author.display_name}")
        msg = await ctx.send(embed=embed)
        for i in range(len(opts)):
            try:
                await msg.add_reaction(POLL_EMOJIS[i])
            except discord.HTTPException:
                break


async def setup(bot):
    await bot.add_cog(Games(bot))
