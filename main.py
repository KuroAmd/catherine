import difflib
import io
import logging
import os
import pathlib
import re
import subprocess
import sys
import threading
from collections import deque
from itertools import cycle
from typing import Deque, List, Optional, Set, Tuple

import discord
from discord import app_commands
from discord.ext import commands, tasks
from config import (
    DEFAULT_PREFIXES,
    GUILD_ID,
    OWNER_IDS,
    SPECIAL_USER_ID,
    TERMINAL_AUTOPOST_SECONDS,
    TERMINAL_CHANNEL_ID,
    TOKEN,
)
from database.database import db

PROJECT_DIR = pathlib.Path(__file__).resolve().parent
COGS_DIR = PROJECT_DIR / "cogs"

(PROJECT_DIR / "logs").mkdir(exist_ok=True)
(PROJECT_DIR / "data").mkdir(exist_ok=True)

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class TerminalBuffer:
    """Thread-safe rolling buffer capturing stdout/stderr terminal lines."""

    def __init__(self, maxlen: int = 500):
        self._lines: Deque[Tuple[int, str]] = deque(maxlen=maxlen)
        self._seq: int = 0
        self._lock = threading.Lock()

    def append_line(self, line: str) -> None:
        cleaned = _ANSI_RE.sub("", line).rstrip("\r\n")
        if not cleaned.strip():
            return
        with self._lock:
            self._seq += 1
            self._lines.append((self._seq, cleaned))

    def get_latest(self, amount: int = 10) -> List[str]:
        with self._lock:
            if amount <= 0:
                return []
            return [text for _, text in list(self._lines)[-amount:]]

    def get_since(self, last_seq: int) -> Tuple[List[str], int]:
        with self._lock:
            new_lines = [text for seq, text in self._lines if seq > last_seq]
            return new_lines, self._seq


class _TeeStream(io.TextIOBase):
    """Mirrors writes to the real stream while recording complete lines into TerminalBuffer."""

    def __init__(self, stream, buffer: TerminalBuffer):
        self._stream = stream
        self._buffer = buffer
        self._partial = ""
        self._lock = threading.Lock()

    @property
    def encoding(self):
        return getattr(self._stream, "encoding", "utf-8")

    def isatty(self):
        return getattr(self._stream, "isatty", lambda: False)()

    def writable(self):
        return True

    def write(self, data: str) -> int:
        if not isinstance(data, str):
            data = str(data)
        try:
            self._stream.write(data)
        except Exception:
            pass
        normalized = data.replace("\r\n", "\n").replace("\r", "\n")
        with self._lock:
            self._partial += normalized
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                self._buffer.append_line(line)
        return len(data)

    def flush(self) -> None:
        try:
            self._stream.flush()
        except Exception:
            pass


terminal_buffer = TerminalBuffer(maxlen=500)
if not isinstance(sys.stdout, _TeeStream):
    sys.stdout = _TeeStream(sys.stdout, terminal_buffer)
if not isinstance(sys.stderr, _TeeStream):
    sys.stderr = _TeeStream(sys.stderr, terminal_buffer)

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
        self._terminal_last_seq: int = 0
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
        if not self.terminal_autopost.is_running():
            self.terminal_autopost.start()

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

    async def _resolve_terminal_channel_id(self) -> int:
        if db._conn is not None:
            enabled = await db.get_guild_setting(0, "terminal_autopost")
            if enabled == "0":
                return 0
            override = await db.get_guild_setting(0, "terminal_channel_id")
            if override and override.isdigit():
                return int(override)
        return TERMINAL_CHANNEL_ID

    @tasks.loop(seconds=TERMINAL_AUTOPOST_SECONDS)
    async def terminal_autopost(self):
        channel_id = await self._resolve_terminal_channel_id()
        if not channel_id:
            # Keep cursor current so toggling on later doesn't dump stale backlog
            _, self._terminal_last_seq = terminal_buffer.get_since(self._terminal_last_seq)
            return

        new_lines, new_seq = terminal_buffer.get_since(self._terminal_last_seq)
        self._terminal_last_seq = new_seq
        if not new_lines:
            return

        channel = self.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(channel_id)
            except Exception:
                return

        for chunk in _chunk_terminal_lines(new_lines):
            try:
                await channel.send(f"```log\n{chunk}\n```")
            except Exception:
                break

    @terminal_autopost.before_loop
    async def _before_terminal_autopost(self):
        await self.wait_until_ready()

    async def close(self):
        if self.terminal_autopost.is_running():
            self.terminal_autopost.cancel()
        if self.status_monitor.is_running():
            self.status_monitor.cancel()
        await db.close()
        await super().close()

    async def _suggest_commands(self, ctx: commands.Context, invoked: str) -> List[str]:
        """Return up to 3 canonical command names matching a mistyped prefix command."""
        is_owner = ctx.author.id in OWNER_IDS
        alias_to_canonical: dict[str, str] = {}
        for cmd in self.commands:
            if cmd.hidden and not is_owner:
                continue
            alias_to_canonical[cmd.name.lower()] = cmd.name
            for alias in cmd.aliases:
                alias_to_canonical.setdefault(alias.lower(), cmd.name)

        if ctx.guild and db._conn is not None:
            async with db._conn.execute(
                "SELECT key FROM guild_settings WHERE guild_id=? AND key LIKE 'custom_cmd:%'",
                (ctx.guild.id,),
            ) as cursor:
                for row in await cursor.fetchall():
                    trig = row["key"].split(":", 1)[1].lower()
                    alias_to_canonical.setdefault(trig, trig)

        candidates = list(alias_to_canonical.keys())
        raw_matches = difflib.get_close_matches(invoked, candidates, n=5, cutoff=0.65)
        if not raw_matches:
            raw_matches = [c for c in candidates if c.startswith(invoked) or invoked in c][:5]

        suggestions: List[str] = []
        for match in raw_matches:
            canon = alias_to_canonical[match]
            if canon not in suggestions:
                suggestions.append(canon)
            if len(suggestions) == 3:
                break
        return suggestions

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound):
            invoked = (ctx.invoked_with or "").strip().lower()
            if not invoked or not any(ch.isalnum() for ch in invoked) or invoked.startswith("."):
                return
            if ctx.guild and db._conn is not None:
                if await db.get_guild_setting(ctx.guild.id, f"custom_cmd:{invoked}"):
                    return
            used_prefix = ctx.prefix if ctx.prefix and not ctx.prefix.startswith("<@") else DEFAULT_PREFIXES[0]
            suggestions = await self._suggest_commands(ctx, invoked)
            if suggestions:
                formatted = ", ".join(f"`{used_prefix}{name}`" for name in suggestions)
                await ctx.send(
                    f"Unknown command `{used_prefix}{invoked}`. Did you mean {formatted}?\n"
                    f"Use `{used_prefix}help` to list all commands."
                )
            else:
                await ctx.send(
                    f"Unknown command `{used_prefix}{invoked}`. Use `{used_prefix}help` to see available commands."
                )
            return
        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send("This command can only be used inside a server.")
        elif isinstance(error, commands.MissingPermissions):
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


def _chunk_terminal_lines(lines: List[str], limit: int = 1900) -> List[str]:
    """Split terminal lines into Discord-safe chunks with triple-backticks escaped."""
    if not lines:
        return []
    chunks: List[str] = []
    current = ""
    for raw in lines:
        line = raw.replace("```", "`\u200b``")
        if len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(line), limit):
                chunks.append(line[i : i + limit])
        elif len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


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


@bot.tree.command(name="terminal", description="Show latest bot terminal output lines (owner only)")
@app_commands.describe(amount="Number of latest terminal lines to show (1-100, default: 10)")
async def terminal_slash(interaction: discord.Interaction, amount: int = 10):
    if interaction.user.id not in OWNER_IDS:
        await interaction.response.send_message("Owner-only command.", ephemeral=True)
        return
    count = max(1, min(100, amount))
    lines = terminal_buffer.get_latest(count)
    if not lines:
        await interaction.response.send_message("No terminal output captured yet.", ephemeral=True)
        return
    chunks = _chunk_terminal_lines(lines)
    await interaction.response.send_message(f"```log\n{chunks[0]}\n```", ephemeral=True)
    for chunk in chunks[1:]:
        await interaction.followup.send(f"```log\n{chunk}\n```", ephemeral=True)


@bot.command(name="terminal", aliases=["term", "console"], hidden=True)
@commands.is_owner()
async def terminal_prefix(ctx: commands.Context, amount: int = 10):
    """Show latest bot terminal output lines (owner only)."""
    count = max(1, min(100, amount))
    lines = terminal_buffer.get_latest(count)
    if not lines:
        await ctx.send("No terminal output captured yet.", delete_after=10)
        return
    for chunk in _chunk_terminal_lines(lines):
        await ctx.send(f"```log\n{chunk}\n```")


@bot.command(name="terminal_autopost", aliases=["termpost"], hidden=True)
@commands.is_owner()
async def terminal_autopost_cmd(ctx: commands.Context, target: Optional[str] = None):
    """Configure or inspect terminal auto-posting (on/off/#channel/status)."""
    if target is None or target.lower() == "status":
        ch_id = await bot._resolve_terminal_channel_id()
        state = f"Enabled → <#{ch_id}> (`{ch_id}`)" if ch_id else "Disabled (set `TERMINAL_CHANNEL_ID` or pass a channel)"
        await ctx.send(f"Terminal auto-post: {state} • Interval: `{TERMINAL_AUTOPOST_SECONDS}s`")
        return
    arg = target.strip().lower()
    if arg in ("off", "disable", "0"):
        await db.set_guild_setting(0, "terminal_autopost", "0")
        await ctx.send("Terminal auto-post **disabled**.")
        return
    if arg in ("on", "enable", "1"):
        await db.set_guild_setting(0, "terminal_autopost", "1")
        ch_id = await bot._resolve_terminal_channel_id()
        await ctx.send(f"Terminal auto-post **enabled** (channel: {f'<#{ch_id}>' if ch_id else 'not set — set TERMINAL_CHANNEL_ID'})." )
        return
    digits = re.sub(r"\D", "", target)
    if not digits:
        await ctx.send("Usage: `s.terminal_autopost [on|off|#channel|status]`")
        return
    await db.set_guild_setting(0, "terminal_channel_id", digits)
    await db.set_guild_setting(0, "terminal_autopost", "1")
    await ctx.send(f"Terminal auto-post channel set to <#{digits}> (`{digits}`).")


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
