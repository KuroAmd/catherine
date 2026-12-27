import logging
import os
import pathlib
import subprocess
import sys
from collections import deque
from itertools import cycle
from typing import Deque, List, Optional, Set

import discord
from discord import app_commands
from discord.ext import commands, tasks
from config import TOKEN, GUILD_ID, OWNER_IDS, DEFAULT_PREFIXES, SPECIAL_USER_ID
from database.database import db

PROJECT_DIR = pathlib.Path(__file__).resolve().parent
COGS_DIR = PROJECT_DIR / "cogs"

(PROJECT_DIR / "logs").mkdir(exist_ok=True)
(PROJECT_DIR / "data").mkdir(exist_ok=True)

logger = logging.getLogger("catherine")


class LastNFileHandler(logging.Handler):
    """Custom handler that keeps only the latest N log lines in the file."""

    def __init__(self, filename: str, n: int = 10, encoding: str = "utf-8"):
        super().__init__()
        self.filename = filename
        self.n = n
        self.encoding = encoding

    def emit(self, record: logging.LogRecord) -> None:
        line = self.format(record) + "\n"
        try:
            with open(self.filename, "r", encoding=self.encoding) as f:
                existing: List[str] = f.readlines()
        except FileNotFoundError:
            existing = []

        existing.append(line)
        existing = existing[-self.n:]

        with open(self.filename, "w", encoding=self.encoding) as f:
            f.writelines(existing)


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


async def get_prefix(bot: commands.Bot, message: discord.Message):
    prefixes = list(DEFAULT_PREFIXES)
    if message.guild and db._conn is not None:
        custom = await db.get_guild_setting(message.guild.id, "prefix")
        if custom and custom not in prefixes:
            prefixes.insert(0, custom)
    return commands.when_mentioned_or(*prefixes)(bot, message)


class SoulWorkerBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix=get_prefix,
            help_command=None,
            intents=intents,
            activity=discord.Activity(type=discord.ActivityType.playing, name="SoulWorker | s.help"),
            status=discord.Status.online,
            owner_ids=set(OWNER_IDS),
        )
        self.cogs_dir = COGS_DIR
        self._log_history: Deque[str] = deque(maxlen=10)
        self._status_cycle = cycle([
            discord.Game("Working the soul"),
            discord.Game("SoulWorker | s.help"),
            discord.Activity(type=discord.ActivityType.watching, name="Candus City"),
            discord.Game("Defeating SoulDregs"),
            discord.Activity(type=discord.ActivityType.listening, name="/help | /story"),
        ])

    async def get_mood(self, guild_id: Optional[int]) -> str:
        if guild_id is None or db._conn is None:
            return ""
        mood = await db.get_guild_setting(guild_id, "mood")
        return mood or ""

    @property
    def initial_extensions(self) -> Set[str]:
        """Dynamically discover all cog modules in the cogs directory."""
        return {
            f"cogs.{p.stem}"
            for p in self.cogs_dir.glob("*.py")
            if p.stem != "__init__"
        }

    async def load_extension_safe(self, ext: str) -> bool:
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
        logger.info(f"Bot is online as {self.user} (ID: {self.user.id})")
        logger.info(f"Connected to {len(self.guilds)} guild(s)")
        if not self.status_monitor.is_running():
            self.status_monitor.start()

    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        # Respond with prefix when solely mentioned
        if self.user and message.content.strip() in (f"<@{self.user.id}>", f"<@!{self.user.id}>"):
            mood = await self.get_mood(message.guild.id if message.guild else None)
            custom = (
                await db.get_guild_setting(message.guild.id, "prefix")
                if message.guild and db._conn is not None
                else None
            )
            prefix_display = custom or DEFAULT_PREFIXES[0]
            await message.channel.send(
                f"Hi {message.author.mention}! My prefix is **`{prefix_display}`** (or use `/` slash commands){mood}",
                delete_after=15,
            )
        await self.process_commands(message)

    @tasks.loop(minutes=20)
    async def status_monitor(self):
        await self.change_presence(activity=next(self._status_cycle))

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
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"Missing argument: `{error.param.name}`. Use `s.help {ctx.command}`.")
        elif isinstance(error, commands.NotOwner):
            await ctx.send("Owner-only command.")
        else:
            logger.error(f"Command error in {ctx.command}: {error}")
            await ctx.send(f"An error occurred while executing this command.\n> {error}")

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        msg = None
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = f"This command is on cooldown. Try again in {error.retry_after:.1f}s."
        elif isinstance(error, app_commands.MissingPermissions):
            msg = "You don't have permission to use this command."
        else:
            logger.error(f"App command error: {error}")
            msg = f"An error occurred.\n> {error}"

        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException:
            pass


bot = SoulWorkerBot()


def _read_log_lines(count: str) -> tuple[Optional[List[str]], Optional[str]]:
    if count.lower() != "all":
        try:
            n = int(count)
            if n < 1 or n > 10:
                return None, "Count must be between 1 and 10, or 'all'."
        except ValueError:
            return None, "Invalid count. Use a number 1-10 or 'all'."
    else:
        n = 10

    if bot._log_history:
        lines = list(bot._log_history)
    else:
        try:
            with open(PROJECT_DIR / "logs" / "bot.log", "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f.readlines()[-10:]]
        except FileNotFoundError:
            lines = ["No logs found."]
    return lines[-n:], None


@bot.tree.command(name="logs", description="View the latest bot log entries (owner only)")
@app_commands.describe(count="Number of latest entries to show (1-10), or 'all' for all 10")
async def logs_slash(interaction: discord.Interaction, count: str = "1"):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    lines, err = _read_log_lines(count)
    if err:
        await interaction.response.send_message(err, ephemeral=True)
        return
    embed = discord.Embed(title=f"{bot.user.name} Logs", color=discord.Color.dark_embed())
    for i, line in enumerate(lines[:10], 1):
        embed.add_field(name=f"Log {i}", value=(line or "(empty)")[:1024], inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="ping", description="Check bot latency")
async def ping_slash(interaction: discord.Interaction):
    latency = round(bot.latency * 1000)
    mood = await bot.get_mood(interaction.guild.id if interaction.guild else None)
    await interaction.response.send_message(f"Pong! 🏓 Latency: **{latency}ms**{mood}", ephemeral=True)


@bot.command(name="ping", aliases=["pong"])
async def ping_prefix(ctx):
    latency = round(bot.latency * 1000)
    mood = await bot.get_mood(ctx.guild.id if ctx.guild else None)
    await ctx.send(f"Pong! 🏓 Latency: **{latency}ms**{mood}")


@bot.command(name="mode", hidden=True)
@commands.is_owner()
async def mode_prefix(ctx, value: int):
    """Set the bot's personality suffix mode (0: none, 1: '~', 2: ' nya')."""
    if not ctx.guild:
        await ctx.send("Run this command in a server.")
        return
    mood_map = {0: "", 1: "~", 2: " nya"}
    if value not in mood_map:
        await ctx.send("Valid modes: `0` (none), `1` (`~`), `2` (` nya`).")
        return
    mood = mood_map[value]
    await db.set_guild_setting(ctx.guild.id, "mood", mood)
    await ctx.send(f"Okay{mood}")


@bot.command(name="flamegorl")
async def flamegorl_prefix(ctx):
    """Special SoulWorker community easter egg."""
    mood = await bot.get_mood(ctx.guild.id if ctx.guild else None)
    if ctx.author.id in OWNER_IDS:
        await ctx.send(f"That's Aurumiel-sama{mood}!")
    elif SPECIAL_USER_ID and ctx.author.id == SPECIAL_USER_ID:
        await ctx.send(f"Yes, you{mood}!")
    else:
        await ctx.send(f"Don't bully Aurumiel-sama{mood}!")


@bot.tree.command(name="load", description="Load a cog extension (owner only)")
@app_commands.describe(extension="Extension name to load, 'all' for all, or leave empty to list loaded extensions")
async def load_slash(interaction: discord.Interaction, extension: Optional[str] = None):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    if extension is None:
        loaded = sorted(name.removeprefix("cogs.") for name in bot.extensions.keys())
        text = "Loaded extensions:\n" + "\n".join(f"• {n}" for n in loaded) if loaded else "No extensions loaded."
        await interaction.response.send_message(text[:1950], ephemeral=True)
        return

    await interaction.response.defer(thinking=True, ephemeral=True)
    if extension.lower() == "all":
        results = [
            f"{'✓' if await bot.load_extension_safe(ext) else '✗'} {ext.removeprefix('cogs.')}"
            for ext in sorted(bot.initial_extensions)
        ]
        await interaction.followup.send("Load all results:\n" + "\n".join(results), ephemeral=True)
        return
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    ok = await bot.load_extension_safe(ext)
    await interaction.followup.send(f"{'Loaded' if ok else 'Failed to load'} extension: `{ext}`", ephemeral=True)


@bot.tree.command(name="unload", description="Unload a cog extension (owner only)")
@app_commands.describe(extension="Extension name to unload (e.g. mod)")
async def unload_slash(interaction: discord.Interaction, extension: str):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    await interaction.response.defer(thinking=True, ephemeral=True)
    ok = await bot.unload_extension_safe(ext)
    await interaction.followup.send(f"{'Unloaded' if ok else 'Failed to unload'} extension: `{ext}`", ephemeral=True)


@bot.tree.command(name="reload", description="Reload a cog extension (owner only)")
@app_commands.describe(extension="Extension name to reload (e.g. mod)")
async def reload_slash(interaction: discord.Interaction, extension: str):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    await interaction.response.defer(thinking=True, ephemeral=True)
    ok = await bot.reload_extension_safe(ext)
    await interaction.followup.send(f"{'Reloaded' if ok else 'Failed to reload'} extension: `{ext}`", ephemeral=True)


@bot.command(name="Logs", aliases=["logs"], hidden=True)
@commands.is_owner()
async def logs_prefix(ctx, count: str = "1"):
    lines, err = _read_log_lines(count)
    if err:
        await ctx.send(err, delete_after=5)
        return
    embed = discord.Embed(title=f"{bot.user.name} Logs", color=discord.Color.dark_embed())
    for i, line in enumerate(lines[:10], 1):
        embed.add_field(name=f"Log {i}", value=(line or "(empty)")[:1024], inline=False)
    await ctx.send(embed=embed, delete_after=120)


@bot.command(name="Load", hidden=True)
@commands.is_owner()
async def load_prefix(ctx, extension: Optional[str] = None):
    if extension is None:
        loaded = sorted(name.removeprefix("cogs.") for name in bot.extensions.keys())
        text = "Loaded extensions:\n" + "\n".join(f"• {n}" for n in loaded) if loaded else "No extensions loaded."
        await ctx.send(text[:1950], delete_after=120)
        return
    if extension.lower() == "all":
        results = [
            f"{'✓' if await bot.load_extension_safe(ext) else '✗'} {ext.removeprefix('cogs.')}"
            for ext in sorted(bot.initial_extensions)
        ]
        await ctx.send("Load all results:\n" + "\n".join(results), delete_after=120)
        return
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    ok = await bot.load_extension_safe(ext)
    await ctx.send(f"{'Loaded' if ok else 'Failed to load'} extension: `{ext}`", delete_after=10)


@bot.command(name="Unload", hidden=True)
@commands.is_owner()
async def unload_prefix(ctx, extension: str):
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    ok = await bot.unload_extension_safe(ext)
    await ctx.send(f"{'Unloaded' if ok else 'Failed to unload'} extension: `{ext}`", delete_after=10)


@bot.command(name="Reload", hidden=True)
@commands.is_owner()
async def reload_prefix(ctx, extension: str):
    ext = extension if extension.startswith("cogs.") else f"cogs.{extension}"
    ok = await bot.reload_extension_safe(ext)
    await ctx.send(f"{'Reloaded' if ok else 'Failed to reload'} extension: `{ext}`", delete_after=10)


@bot.command(name="Kill", aliases=["die", "Shutdown"], hidden=True)
@commands.is_owner()
async def Shutdown(ctx):
    """Gracefully shut down the bot (owner only)."""
    try:
        await ctx.send("Byebye~")
    except discord.HTTPException as e:
        logger.info(e)
    logger.info(f"Shutdown requested by {ctx.author} — closing bot.")
    await bot.close()


@bot.command(name="Restart", aliases=["Reboot"], hidden=True)
@commands.is_owner()
async def Restart(ctx):
    """Restart the bot process (owner only).

    In Docker the container has restart: unless-stopped, so a clean process
    exit is enough. Outside Docker (local dev), a fresh detached process is
    spawned before exiting, because os.execv is POSIX-only and cannot be
    relied on after the event loop has started tearing down.
    """
    try:
        await ctx.send("Restarting~")
    except discord.HTTPException as e:
        logger.info(e)
    logger.info(f"Restart requested by {ctx.author} — closing bot.")
    if os.name == "nt":
        # Windows: spawn the replacement process BEFORE closing so it is
        # guaranteed to exist even if loop teardown cancels this task.
        subprocess.Popen([sys.executable] + sys.argv, cwd=os.getcwd())
        await bot.close()
        os._exit(0)
    else:
        await bot.close()
        os.execv(sys.executable, [sys.executable] + sys.argv)


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN environment variable is not set.")
    bot.run(TOKEN)
