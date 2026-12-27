import contextlib
import inspect
import io
import textwrap
import traceback

import discord
from discord import app_commands
from discord.ext import commands

from config import OWNER_IDS


def strip_code_fences(code: str) -> str:
    code = code.strip()
    for prefix in ("```python", "```py", "```"):
        if code.startswith(prefix):
            code = code[len(prefix):]
            break
    if code.endswith("```"):
        code = code[:-3]
    code = code.strip()
    if len(code) >= 2 and code[0] == code[-1] and code[0] in ('"', "'"):
        code = code[1:-1]
    return code.strip()


def _run_code(code: str) -> str:
    stdout = io.StringIO()
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(strip_code_fences(code), {})
        return stdout.getvalue() or stderr.getvalue() or "(no output)"
    except Exception as e:
        return f"Error: {e}\n{traceback.format_exc()}"


def split_output(content: str, limit: int = 1900) -> list[str]:
    content = content or "(empty)"
    chunks: list[str] = []
    current = ""
    for line in content.splitlines():
        # Wrap long lines at word boundaries so they don't break mid-line
        if len(line) > limit - 4:
            pieces = textwrap.wrap(line, width=limit - 4, break_long_words=True)
            for piece in pieces:
                if len(current) + len(piece) + 1 > limit:
                    chunks.append(current)
                    current = piece
                else:
                    current = f"{current}\n{piece}" if current else piece
        elif len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return [chunk.replace("```", "`\u200b``") for chunk in chunks]


class Tools(commands.Cog):
    """Owner-only developer tools: evaluate Python code and inspect command source."""

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="evaluate", aliases=["eval"], description="Run Python code (owner only)")
    @app_commands.describe(code="Python code to evaluate")
    async def evaluate(self, ctx: commands.Context, *, code: str):
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Only the bot owner can use this command.")
            return
        output = _run_code(code)
        for chunk in split_output(output):
            await ctx.send(f"```py\n{chunk}\n```")

    @commands.hybrid_command(name="source", description="View source code of a command (owner only)")
    @app_commands.describe(command="Command name")
    async def source(self, ctx: commands.Context, command: str):
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Owner-only command.")
            return
        cmd = self.bot.get_command(command) or self.bot.tree.get_command(command)
        if not cmd:
            await ctx.send(f"Command `{command}` not found.")
            return
        try:
            src = inspect.getsource(cmd.callback)
        except (OSError, TypeError):
            await ctx.send(f"Could not retrieve source for `{command}`.")
            return
        numbered = "\n".join(f"{i:3d} | {line}" for i, line in enumerate(src.splitlines(), 1))
        for chunk in split_output(numbered):
            await ctx.send(f"```py\n{chunk}\n```")


async def setup(bot):
    await bot.add_cog(Tools(bot))
