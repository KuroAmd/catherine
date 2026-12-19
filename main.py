import logging
import pathlib
import random
from collections import deque
from typing import Deque, List, Optional, Set

import discord
from discord import app_commands
from discord.ext import commands, tasks
from config import TOKEN, GUILD_ID, OWNER_IDS
from database.database import db

COGS_DIR = pathlib.Path(__file__).resolve().parent / "cogs"
PROJECT_DIR = pathlib.Path(__file__).resolve().parent

pathlib.Path(PROJECT_DIR / "logs").mkdir(exist_ok=True)
pathlib.Path(PROJECT_DIR / "data").mkdir(exist_ok=True)

logger = logging.getLogger("soulworker")


class LastNFileHandler(logging.Handler):
    """Custom handler that keeps only the latest N log lines in the file.

    On each emit, the file is rewritten with only the last N lines,
    ensuring the log file never grows beyond N entries.
    """

    def __init__(self, filename: str, n: int = 10, encoding: str = "utf-8"):
        super().__init__()
        self.filename = filename
        self.n = n
        self.encoding = encoding
        self._file_lock = False

    def emit(self, record: logging.LogRecord) -> None:
        line = self.format(record) + "\n"
        try:
            with open(self.filename, "r", encoding=self.encoding) as f:
                existing: List[str] = f.readlines()
        except FileNotFoundError:
            existing = []

        existing.append(line)
        # Keep only the last N lines
        existing = existing[-self.n:]

        with open(self.filename, "w", encoding=self.encoding) as f:
            f.writelines(existing)

    def flush(self) -> None:
        super().flush()


pathlib.Path("logs").mkdir(exist_ok=True)

handler = LastNFileHandler(str(PROJECT_DIR / "logs" / "bot.log"), n=10, encoding="utf-8")
handler.setLevel(logging.INFO)
handler.setFormatter(
    logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[handler, logging.StreamHandler()],
)


class SoulWorkerBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix="s.",
            intents=intents,
            activity=discord.Activity(type=discord.ActivityType.listening, name="s.help | /help"),
            status=discord.Status.online,
            owner_ids=set(OWNER_IDS),
        )
        self.cogs_dir = COGS_DIR
        self._log_history: Deque[str] = deque(maxlen=10)

    @property
    def initial_extensions(self) -> Set[str]:
        """Dynamically discover all cog modules in the cogs directory."""
        return {
            f"cogs.{p.stem}"
            for p in self.cogs_dir.glob("*.py")
            if p.stem != "__init__"
        }

    async def load_extension_safe(self, ext: str) -> bool:
        """Load a single extension with error isolation. Never raises."""
        try:
            await self.load_extension(ext)
            logger.info(f"Loaded extension: {ext}")
            self._log_history.append(f"Loaded extension: {ext}")
            return True
        except Exception as e:
            logger.error(f"Failed to load extension {ext}: {type(e).__name__}: {e}")
            self._log_history.append(f"Failed to load extension {ext}: {type(e).__name__}: {e}")
            return False

    async def unload_extension_safe(self, ext: str) -> bool:
        """Unload a single extension with error isolation. Never raises."""
        try:
            await self.unload_extension(ext)
            logger.info(f"Unloaded extension: {ext}")
            self._log_history.append(f"Unloaded extension: {ext}")
            return True
        except Exception as e:
            logger.error(f"Failed to unload extension {ext}: {type(e).__name__}: {e}")
            self._log_history.append(f"Failed to unload extension {ext}: {type(e).__name__}: {e}")
            return False

    async def reload_extension_safe(self, ext: str) -> bool:
        """Reload a single extension with error isolation. Never raises."""
        try:
            await self.reload_extension(ext)
            logger.info(f"Reloaded extension: {ext}")
            self._log_history.append(f"Reloaded extension: {ext}")
            return True
        except Exception as e:
            logger.error(f"Failed to reload extension {ext}: {type(e).__name__}: {e}")
            self._log_history.append(f"Failed to reload extension {ext}: {type(e).__name__}: {e}")
            return False

    async def setup_hook(self):
        await db.connect()

        extensions = sorted(self.initial_extensions)
        if not extensions:
            logger.warning("No cogs found in cogs/ directory.")

        loaded = 0
        failed = 0
        for ext in extensions:
            if await self.load_extension_safe(ext):
                loaded += 1
            else:
                failed += 1

        logger.info(f"Extensions loaded: {loaded} succeeded, {failed} failed.")

    async def on_ready(self):
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")
        logger.info(f"Connected to {len(self.guilds)} guild(s)")
        if not self.status_monitor.is_running():
            self.status_monitor.start()

    async def on_message(self, message: discord.Message):
        if message.author == self.user:
            return
        if self.user.mentioned_in(message):
            await message.channel.send(
                f"Hi {message.author.mention}!~ Try `s.help` or `/help`"
            )
        await self.process_commands(message)

    @tasks.loop(minutes=30)
    async def status_monitor(self):
        activities = [
            discord.Activity(type=discord.ActivityType.watching, name=f"{len(self.guilds)} servers"),
            discord.Activity(type=discord.ActivityType.listening, name="to /help"),
            discord.Activity(type=discord.ActivityType.playing, name="on discord.py 2.7"),
        ]
        await self.change_presence(activity=random.choice(activities))

    async def close(self):
        await db.close()
        await super().close()

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("You don't have permission to use this command.")
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"This command is on cooldown. Try again in {error.retry_after:.1f}s.")
        else:
            logger.error(f"Command error in {ctx.command}: {error}")
            await ctx.send(f"An error occurred while executing this command.\n> {error}")

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CommandOnCooldown):
            await interaction.response.send_message(f"This command is on cooldown. Try again in {error.retry_after:.1f}s.", ephemeral=True)
        elif isinstance(error, app_commands.MissingPermissions):
            await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        else:
            logger.error(f"App command error: {error}")
            if not interaction.response.is_done():
                await interaction.response.send_message(f"An error occurred.\n> {error}", ephemeral=True)


bot = SoulWorkerBot()


@bot.tree.command(name="logs", description="View the latest bot log entries (owner only)")
@app_commands.describe(count="Number of latest entries to show (1-10), or 'all' for all 10")
async def logs_slash(interaction: discord.Interaction, count: str = "1"):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return

    if count.lower() == "all":
        entries = list(bot._log_history)
    else:
        try:
            n = int(count)
            if n < 1 or n > 10:
                await interaction.response.send_message("Count must be between 1 and 10, or 'all'.", ephemeral=True)
                return
            entries = list(bot._log_history)[-n:]
        except ValueError:
            await interaction.response.send_message("Invalid count. Use a number 1-10 or 'all'.", ephemeral=True)
            return

    try:
        with open(PROJECT_DIR / "logs" / "bot.log", "r", encoding="utf-8") as f:
            file_lines = f.readlines()
    except FileNotFoundError:
        file_lines = []

    # Prefer memory history; fall back to file
    if bot._log_history:
        lines = list(bot._log_history)
    elif file_lines:
        lines = [l.strip() for l in file_lines[-10:]]
    else:
        lines = ["No logs found."]

    # Limit to requested count
    if count.lower() != "all":
        lines = lines[-n:]

    embed = discord.Embed(color=discord.Color.dark_embed())
    embed.set_footer(text="SoulWorker Bot Logs")
    for i, line in enumerate(lines[:10], 1):
        embed.add_field(name=f"Log {i}", value=line or "(empty)", inline=False)

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="ping", description="Check bot latency")
async def ping_slash(interaction: discord.Interaction):
    latency = round(bot.latency * 1000)
    await interaction.response.send_message(f"Pong! 🏓 Latency: {latency}ms", ephemeral=True)


@bot.command(name="ping", aliases=["pong"])
async def ping_prefix(ctx):
    latency = round(bot.latency * 1000)
    await ctx.send(f"Pong! 🏓 Latency: {latency}ms~")


@bot.tree.command(name="load", description="Load a cog extension (owner only)")
@app_commands.describe(extension="Extension name to load, 'all' for all, or leave empty to list loaded extensions")
async def load_slash(interaction: discord.Interaction, extension: Optional[str] = None):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return

    if extension is None:
        loaded = sorted(name.removeprefix("cogs.") for name in bot.extensions.keys())
        if not loaded:
            await interaction.response.send_message("No extensions are currently loaded.", ephemeral=True)
            return
        chunks: List[str] = []
        current = "Loaded extensions:\n"
        for name in loaded:
            piece = f"• {name}\n"
            if len(current) + len(piece) > 1900:
                chunks.append(current.rstrip())
                current = ""
            current += piece
        if current:
            chunks.append(current.rstrip())
        for i, chunk in enumerate(chunks):
            if i == 0:
                await interaction.response.send_message(chunk, ephemeral=True)
            else:
                await interaction.followup.send(chunk, ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    if extension.lower() == "all":
        results = []
        for ext in sorted(bot.initial_extensions):
            ok = await bot.load_extension_safe(ext)
            results.append(f"{'✓' if ok else '✗'} {ext.removeprefix('cogs.')}")
        await interaction.followup.send("Load all results:\n" + "\n".join(results), ephemeral=True)
        return
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    if await bot.load_extension_safe(ext):
        await interaction.followup.send(f"Loaded extension: {ext}", ephemeral=True)
    else:
        await interaction.followup.send(f"Failed to load extension: {ext}", ephemeral=True)


@bot.tree.command(name="unload", description="Unload a cog extension (owner only)")
@app_commands.describe(extension="Extension name to unload (e.g. admin)")
async def unload_slash(interaction: discord.Interaction, extension: str):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    await interaction.response.defer(thinking=True, ephemeral=True)
    if await bot.unload_extension_safe(ext):
        await interaction.followup.send(f"Unloaded extension: {ext}", ephemeral=True)
    else:
        await interaction.followup.send(f"Failed to unload extension: {ext}", ephemeral=True)


@bot.tree.command(name="reload", description="Reload a cog extension (owner only)",)
@app_commands.describe(extension="Extension name to reload (e.g. admin)")
async def reload_slash(interaction: discord.Interaction, extension: str):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    await interaction.response.defer(thinking=True, ephemeral=True)
    if await bot.reload_extension_safe(ext):
        await interaction.followup.send(f"Reloaded extension: {ext}", ephemeral=True)
    else:
        await interaction.followup.send(f"Failed to reload extension: {ext}", ephemeral=True)


@bot.command(name="Logs", hidden=True)
@commands.is_owner()
async def logs_prefix(ctx, count: str = "1"):
    """View the latest bot log entries (owner only)."""
    if count.lower() == "all":
        entries = list(bot._log_history)
    else:
        try:
            n = int(count)
            if n < 1 or n > 10:
                await ctx.send("Count must be between 1 and 10, or 'all'.", delete_after=5)
                return
            entries = list(bot._log_history)[-n:]
        except ValueError:
            await ctx.send("Invalid count. Use a number 1-10 or 'all'.", delete_after=5)
            return

    # Fall back to file
    try:
        with open(PROJECT_DIR / "logs" / "bot.log", "r", encoding="utf-8") as f:
            file_lines = f.readlines()
    except FileNotFoundError:
        file_lines = []

    if bot._log_history:
        lines = list(bot._log_history)
    elif file_lines:
        lines = [l.strip() for l in file_lines[-10:]]
    else:
        lines = ["No logs found."]

    if count.lower() != "all":
        lines = lines[-n:]

    if not lines:
        await ctx.send("No log entries to display.", delete_after=5)
        return

    lines = lines[-10:]  # cap at 10
    pages: List[str] = []
    page_size = 2000
    page: List[str] = []
    for line in lines:
        if len("\n".join(page + [line])) > page_size and page:
            pages.append("\n".join(page))
            page = [line]
        else:
            page.append(line)
    if page:
        pages.append("\n".join(page))

    for i, page_content in enumerate(pages):
        await ctx.send(f"--- Log page {i+1}/{len(pages)} ---\n{page_content}", delete_after=300)


@bot.command(name="Load", hidden=True)
@commands.is_owner()
async def load_prefix(ctx, extension: Optional[str] = None):
    """Load a cog extension (owner only). Leave blank to list loaded extensions."""
    if extension is None:
        loaded = sorted(name.removeprefix("cogs.") for name in bot.extensions.keys())
        if not loaded:
            await ctx.send("No extensions are currently loaded.", delete_after=5)
            return
        chunks: List[str] = []
        current = "Loaded extensions:\n"
        for name in loaded:
            piece = f"• {name}\n"
            if len(current) + len(piece) > 1900:
                chunks.append(current.rstrip())
                current = ""
            current += piece
        if current:
            chunks.append(current.rstrip())
        for chunk in chunks:
            await ctx.send(chunk, delete_after=300)
        return
    if extension.lower() == "all":
        results = []
        for ext in sorted(bot.initial_extensions):
            ok = await bot.load_extension_safe(ext)
            results.append(f"{'✓' if ok else '✗'} {ext.removeprefix('cogs.')}")
        await ctx.send("Load all results:\n" + "\n".join(results), delete_after=300)
        return
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    if await bot.load_extension_safe(ext):
        await ctx.send(f"Loaded extension: {ext}", delete_after=5)
    else:
        await ctx.send(f"Failed to load extension: {ext}", delete_after=5)


@bot.command(name="Unload", hidden=True)
@commands.is_owner()
async def unload_prefix(ctx, extension: str):
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    if await bot.unload_extension_safe(ext):
        await ctx.send(f"Unloaded extension: {ext}", delete_after=5)
    else:
        await ctx.send(f"Failed to unload extension: {ext}", delete_after=5)


@bot.command(name="Reload", hidden=True)
@commands.is_owner()
async def reload_prefix(ctx, extension: str):
    ext = f"cogs.{extension}" if not extension.startswith("cogs.") else extension
    if await bot.reload_extension_safe(ext):
        await ctx.send(f"Reloaded extension: {ext}", delete_after=5)
    else:
        await ctx.send(f"Failed to reload extension: {ext}", delete_after=5)

@bot.command(name="Kill", hidden=True)
@commands.is_owner()
async def Shutdown(ctx):
    """Gracefully shut down the bot (owner only)."""
    try:
        await ctx.send("Byebye~")
    except discord.HTTPException as e:
        logger.info(e)
    await bot.close()


if __name__ == "__main__":
    bot.run(TOKEN)
