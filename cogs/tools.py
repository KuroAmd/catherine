import io
import sys
import traceback
import contextlib
import inspect
import discord
from discord import app_commands
from discord.ext import commands
from config import OWNER_IDS


def strip_code_fences(code: str) -> str:
    """Remove markdown code block fences (```py, ```python, ```) from code."""
    code = code.strip()
    if code.startswith("```py"):
        code = code[5:]
    elif code.startswith("```python"):
        code = code[9:]
    elif code.startswith("```"):
        code = code[3:]
    if code.endswith("```"):
        code = code[:-3]
    # Strip surrounding matching quotes if the whole thing is quoted
    code = code.strip()
    if len(code) >= 2 and code[0] == code[-1] and code[0] in ('"', "'"):
        code = code[1:-1]
    return code.strip()


def _run_code(code: str) -> str:
    """Execute Python code and capture stdout/stderr."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(strip_code_fences(code), {})
        return stdout.getvalue()
    except Exception as e:
        return f"Error: {e}\n" + traceback.format_exc()


def split_output(content: str, limit: int = 2000) -> list:
    """Split output into chunks of at most `limit` characters, preferring line breaks."""
    lines = content.split("\n")
    messages = []
    current = ""
    for line in lines:
        if len(current) + (1 if current else 0) + len(line) <= limit:
            if current:
                current += "\n"
            current += line
        else:
            if current:
                messages.append(current)
            current = line
    if current:
        messages.append(current)
    final = []
    for m in messages:
        if len(m) <= limit:
            final.append(m)
        else:
            s = m
            while len(s) > limit:
                final.append(s[:limit])
                s = s[limit:]
            if s:
                final.append(s)
    return final


def parse_code_block(content: str):
    """Parse message content for ```py or ```python code blocks."""
    content = content.strip()
    if not (content.startswith("```py") or content.startswith("```python")):
        return None
    if not content.endswith("```"):
        return None
    lines = content.split("\n")
    code_lines = lines[1:-1]
    return "\n".join(code_lines)


def format_code_block(code: str, language: str = "py") -> str:
    """Format code with line numbers wrapped in a code block."""
    lines = code.splitlines()
    numbered = "\n".join(f"{i+1:3d} | {line}" for i, line in enumerate(lines))
    return f"```{language}\n{numbered}\n```"


def looks_like_code(text: str) -> bool:
    """Check if text looks like Python/source code."""
    if not text or len(text.strip()) < 5:
        return False
    code_indicators = ["def ", "class ", "import ", "async def ", "@", "return ", "if ", "for ", "while ", "try:", "except", "with ", "lambda ", "yield ", "print("]
    return any(ind in text for ind in code_indicators)


def format_output_for_discord(output: str) -> str:
    """Format eval output: wrap Python-like code in ```py blocks with line numbers."""
    if not output:
        return output
    output = output.strip()
    if looks_like_code(output):
        return format_code_block(output, "py")
    return output


class Tools(commands.Cog):
    """Tools cog: evaluate command and source command."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="evaluate", description="Run Python code (owner only)")
    @app_commands.describe(code="Python code to evaluate")
    async def evaluate_slash(self, interaction: discord.Interaction, code: str):
        if interaction.user.id not in OWNER_IDS:
            await interaction.response.send_message("Only the bot owner can use this command.", ephemeral=True)
            return
        output = _run_code(code)
        output = format_output_for_discord(output)
        chunks = split_output(output)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await interaction.response.send_message(chunk)
            else:
                await interaction.followup.send(chunk)

    @commands.command(name="evaluate", aliases=["eval"])
    async def evaluate_prefix(self, ctx, code: str):
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Only the bot owner can use this command.")
            return
        output = _run_code(code)
        output = format_output_for_discord(output)
        chunks = split_output(output)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await ctx.send(chunk)
            else:
                await ctx.send(chunk)

    @app_commands.command(name="source", description="View source code of any command (owner only)")
    @app_commands.describe(command="Command name to view source for")
    async def source_slash(self, interaction: discord.Interaction, command: str):
        if interaction.user.id not in OWNER_IDS:
            await interaction.response.send_message("Owner-only command.", ephemeral=True)
            return
        cmd = self.bot.tree.get_command(command) or self.bot.get_command(command)
        if not cmd:
            await interaction.response.send_message(f"Command `{command}` not found.", ephemeral=True)
            return
        try:
            source = inspect.getsource(cmd.callback)
        except (OSError, TypeError):
            await interaction.response.send_message(f"Could not retrieve source for `{command}`.", ephemeral=True)
            return
        output = format_code_block(source, "py")
        chunks = split_output(output)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await interaction.response.send_message(chunk)
            else:
                await interaction.followup.send(chunk)

    @commands.command(name="source")
    async def source_prefix(self, ctx, command: str):
        """View source code of any command (owner only)."""
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Owner-only command.")
            return
        cmd = self.bot.get_command(command)
        if not cmd:
            await ctx.send(f"Command `{command}` not found.")
            return
        try:
            source = inspect.getsource(cmd.callback)
        except (OSError, TypeError):
            await ctx.send(f"Could not retrieve source for `{command}`.")
            return
        output = format_code_block(source, "py")
        chunks = split_output(output)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await ctx.send(chunk)
            else:
                await ctx.send(chunk)


async def setup(bot):
    await bot.add_cog(Tools(bot))