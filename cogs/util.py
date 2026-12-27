import random
import re
import urllib.parse
from typing import Optional

from datetime import datetime, timedelta, timezone

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import OWNER_IDS
from database.database import db

import contextlib
import inspect
import io
import textwrap
import traceback


def parse_time_duration(duration_str: str) -> int | None:
    """Parse a time duration string like '5m', '2h', '1d', '30s' into seconds."""
    match = re.fullmatch(r"(\d+)(s|m|h|d)", duration_str.strip())
    if not match:
        return None
    value, unit = int(match.group(1)), match.group(2)
    multiplier = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return value * multiplier[unit]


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


class TeamSelect(discord.ui.Select):
    """Interactive dropdown for picking a color/team role."""

    TEAMS = [
        ("Blue Team", "🔵", "The Blue Team", discord.Color.blue()),
        ("Red Team", "🔴", "The Red Team", discord.Color.red()),
        ("Green Team", "🟢", "The Green Team", discord.Color.green()),
    ]

    def __init__(self):
        options = [
            discord.SelectOption(label=label, emoji=emoji, description=desc)
            for label, emoji, desc, _ in self.TEAMS
        ]
        super().__init__(placeholder="Choose your team role...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        if not guild or not isinstance(member, discord.Member):
            await interaction.response.send_message("Run this inside a server.", ephemeral=True)
            return
        chosen = self.values[0]
        team_map = {t[0]: t[3] for t in self.TEAMS}
        color = team_map.get(chosen, discord.Color.default())
        try:
            # Remove other team roles
            to_remove = [r for r in member.roles if r.name in team_map and r.name != chosen]
            if to_remove:
                await member.remove_roles(*to_remove, reason="Team role change")
            role = discord.utils.get(guild.roles, name=chosen)
            if not role:
                role = await guild.create_role(name=chosen, color=color, reason="Created by /menu")
            await member.add_roles(role, reason="Selected via /menu")
            await interaction.response.send_message(f"You joined **{chosen}**!", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("I need the **Manage Roles** permission to assign team roles.", ephemeral=True)


class TeamSelectView(discord.ui.View):
    def __init__(self, timeout: int = 60):
        super().__init__(timeout=timeout)
        self.add_item(TeamSelect())


class Utility(commands.Cog):
    """Utility, server info, role picker, emoji zoom, invite link, clock, and owner sync commands."""

    def __init__(self, bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None

    @commands.hybrid_command(name="userinfo", aliases=["ui", "user"], description="Get user information")
    @app_commands.describe(user="Member to inspect")
    async def userinfo(self, ctx: commands.Context, user: Optional[discord.Member] = None):
        target = user or ctx.author
        embed = discord.Embed(title=f"User Info: {target}", color=target.color or discord.Color.blue())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="ID", value=f"`{target.id}`", inline=True)
        embed.add_field(name="Created", value=discord.utils.format_dt(target.created_at, "R"), inline=True)
        if isinstance(target, discord.Member) and target.joined_at:
            embed.add_field(name="Joined", value=discord.utils.format_dt(target.joined_at, "R"), inline=True)
            roles = [r.mention for r in target.roles[1:][:15]]
            embed.add_field(name=f"Roles ({len(target.roles) - 1})", value=" ".join(roles) or "None", inline=False)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.command(name="whois", aliases=["who"], help="Extended member info")
    async def whois(self, ctx: commands.Context, user: Optional[discord.Member] = None):
        target = user or ctx.author
        embed = discord.Embed(title=f"Whois: {target}", color=target.color or discord.Color.blue())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=f"{target} (`{target.id}`)", inline=False)
        embed.add_field(name="Created", value=discord.utils.format_dt(target.created_at, "F"), inline=True)
        if isinstance(target, discord.Member):
            if target.joined_at:
                embed.add_field(name="Joined", value=discord.utils.format_dt(target.joined_at, "F"), inline=True)
            embed.add_field(name="Top Role", value=target.top_role.mention, inline=True)
            embed.add_field(name="Status", value=str(target.status).title(), inline=True)
            roles = [r.mention for r in target.roles[1:][:20]]
            embed.add_field(name="Roles", value=" ".join(roles) or "No roles", inline=False)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="serverinfo", aliases=["server"], description="Get server information")
    async def serverinfo(self, ctx: commands.Context):
        guild = ctx.guild
        if not guild:
            await ctx.send("Run this command in a server.")
            return
        embed = discord.Embed(title=guild.name, color=discord.Color.blue())
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.add_field(name="ID", value=f"`{guild.id}`", inline=True)
        embed.add_field(name="Owner", value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(name="Members", value=f"{guild.member_count:,}", inline=True)
        embed.add_field(name="Channels", value=f"{len(guild.channels)} total", inline=True)
        embed.add_field(name="Roles", value=str(len(guild.roles)), inline=True)
        embed.add_field(name="Created", value=discord.utils.format_dt(guild.created_at, "R"), inline=True)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="avatar", aliases=["av", "pfp"], description="Display a user's avatar")
    @app_commands.describe(user="User to get avatar for")
    async def avatar(self, ctx: commands.Context, user: Optional[discord.User] = None):
        target = user or ctx.author
        embed = discord.Embed(title=f"{target.display_name}'s Avatar", color=discord.Color.blue())
        embed.set_image(url=target.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="clock", description="Show the current UTC/GMT clock")
    async def clock(self, ctx: commands.Context):
        now = datetime.now(timezone.utc)
        mood = await self.bot.get_mood(ctx.guild.id) if ctx.guild and hasattr(self.bot, "get_mood") else ""
        embed = discord.Embed(
            title="🕒 Right Now",
            description=f"**UTC/GMT:** `{now.strftime('%Y-%m-%d %H:%M:%S')}`\n**Local to you:** {discord.utils.format_dt(now, 'F')}{mood}",
            color=discord.Color.green(),
            timestamp=now,
        )
        await ctx.send(embed=embed)

    @commands.command(name="roles", help="List roles in this server")
    async def roles(self, ctx: commands.Context):
        if not ctx.guild:
            await ctx.send("Run this command in a server.")
            return
        roles = [r.mention for r in reversed(ctx.guild.roles[1:])]
        text = " ".join(roles) if roles else "No custom roles."
        embed = discord.Embed(
            title=f"Roles ({len(roles)})",
            description=text[:4000],
            color=discord.Color.purple(),
        )
        await ctx.send(embed=embed)

    @commands.command(name="emote", aliases=["emoji"], help="Enlarge and inspect a custom Discord emoji")
    async def emote(self, ctx: commands.Context, emoji: str):
        match = re.match(r"<(a?):([A-Za-z0-9_]+):(\d+)>", emoji.strip())
        if not match:
            await ctx.send("Please pass a custom Discord emoji (e.g. `:my_emoji:`).")
            return
        animated, name, eid = match.groups()
        ext = "gif" if animated else "png"
        url = f"https://cdn.discordapp.com/emojis/{eid}.{ext}?size=256"
        embed = discord.Embed(title=f":{name}:", description=f"ID: `{eid}` • Animated: `{bool(animated)}`", color=discord.Color.gold())
        embed.set_image(url=url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="invite", aliases=["b_inv"], description="Generate a bot invite link")
    @app_commands.describe(admin="Include Administrator permission?")
    async def invite(self, ctx: commands.Context, admin: bool = False):
        perms = discord.Permissions(administrator=True) if admin else discord.Permissions.none()
        url = discord.utils.oauth_url(self.bot.user.id, permissions=perms, scopes=("bot", "applications.commands"))
        embed = discord.Embed(
            title=f"Invite {self.bot.user.name} to a server~",
            description=f"[Click here to invite me]({url})",
            url=url,
            color=discord.Color.gold(),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="choose", description="Pick randomly from comma-separated options")
    @app_commands.describe(options="Comma-separated options (e.g. pizza, sushi, ramen)")
    async def choose(self, ctx: commands.Context, *, options: str):
        choices = [o.strip() for o in options.split(",") if o.strip()]
        if len(choices) < 2:
            await ctx.send("Give me at least 2 options separated by commas!")
            return
        await ctx.send(f"I choose: **{random.choice(choices)}**!")

    @commands.command(name="findmsg", help="Search recent messages in this channel")
    async def findmsg(self, ctx: commands.Context, query: str, limit: int = 50):
        limit = max(1, min(100, limit))
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        matches = []
        async for msg in ctx.channel.history(limit=limit):
            if query.lower() in msg.content.lower() and msg.id != (ctx.message.id if ctx.message else 0):
                matches.append(f"• [{msg.author.display_name}]({msg.jump_url}): {msg.content[:80]}")
                if len(matches) >= 5:
                    break
        if not matches:
            await ctx.send(f"No matches for `{query}` in the last {limit} messages.")
            return
        embed = discord.Embed(title=f"Search: {query}", description="\n".join(matches), color=discord.Color.blue())
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="menu", description="Open an interactive team color-role picker")
    async def menu(self, ctx: commands.Context):
        await ctx.send("Pick your team role below!", view=TeamSelectView())

    @commands.hybrid_command(name="sync", description="Sync application commands (owner only)", hidden=True)
    async def sync(self, ctx: commands.Context):
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Owner-only command.")
            return
        synced = await self.bot.tree.sync()
        await ctx.send(f"Synced **{len(synced)}** command(s).")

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

    async def cog_load(self):
        self.session = aiohttp.ClientSession(
            headers={"Accept-Encoding": "gzip, deflate", "User-Agent": "DiscordBot/2.0 (discord.py)"},
            timeout=aiohttp.ClientTimeout(total=10),
        )

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def _fetch_weather(self, location: str = "cairo") -> Optional[dict]:
        url = f"https://wttr.in/{urllib.parse.quote(location)}?format=j1"
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "current_condition" in data and data["current_condition"]:
                        curr = data["current_condition"][0]
                        return {
                            "temp_C": curr.get("temp_C"),
                            "temp_F": curr.get("temp_F"),
                            "weatherDesc": curr.get("weatherDesc", [{}])[0].get("value", ""),
                            "humidity": curr.get("humidity"),
                            "wind": curr.get("windSpeed", ""),
                        }
        except Exception:
            pass
        return None

    @commands.hybrid_command(
        name="weather", aliases=["w"], description="Check the weather for a location"
    )
    @app_commands.describe(location="City name or location (default: Cairo)")
    async def weather(self, ctx: commands.Context, *, location: str = "Cairo"):
        if ctx.interaction:
            await ctx.defer()
        data = await self._fetch_weather(location)
        if not data:
            await ctx.send(f"❌ Could not fetch weather for `{location}`. Please try again later.")
            return

        embed = discord.Embed(
            title=f"🌤️ Weather for {location}",
            color=discord.Color.blue(),
        )
        embed.add_field(name="Temperature", value=f"{data['temp_C']}°C ({data['temp_F']}°F)")
        embed.add_field(name="Condition", value=data["weatherDesc"])
        embed.add_field(name="Humidity", value=f"{data['humidity']}%")
        embed.add_field(
            name="Wind",
            value=data["wind"] if data["wind"] else "N/A",
        )
        embed.set_footer(text="Data provided by wttr.in")
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="ip", description="Look up information about an IP address"
    )
    @app_commands.describe(ip="IP address to look up (default: your public IP)")
    async def ip_lookup(self, ctx: commands.Context, *, ip: str = "auto"):
        if ctx.interaction:
            await ctx.defer()
        url = "http://ip-api.com/json/"
        if ip.lower() != "auto":
            url = f"http://ip-api.com/json/{ip}"

        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send("❌ Could not reach the IP lookup service.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("❌ Error connecting to IP lookup service.")
            return

        if data.get("status") == "fail":
            await ctx.send(f"❌ Could not look up IP: `{ip or 'your IP'}`.")
            return

        embed = discord.Embed(title="📡 IP Information", color=discord.Color.green())
        embed.add_field(name="IP", value=data.get("query", ip or "unknown"))
        embed.add_field(name="Country", value=data.get("country", "N/A"))
        embed.add_field(name="Region", value=data.get("regionName", "N/A"))
        embed.add_field(name="City", value=data.get("city", "N/A"))
        embed.add_field(name="ISP", value=data.get("isp", "N/A"))
        embed.add_field(
            name="Coordinates",
            value=f"{data.get('lat', 'N/A')}, {data.get('lon', 'N/A')}",
        )
        embed.add_field(
            name="Timezone",
            value=data.get("timezone", "N/A"),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="qr", description="Generate a QR code for the given text or URL"
    )
    @app_commands.describe(data="Text or URL to encode in QR code")
    async def qr_code(self, ctx: commands.Context, *, data: str):
        if ctx.interaction:
            await ctx.defer()
        if not data:
            await ctx.send("❌ Please provide text or a URL to encode.")
            return
        # Use a free QR code API
        url = f"https://api.qrserver.com/v1/create-qr-code/?data={urllib.parse.quote(data)}&size=200x200"
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    qr_data = await resp.read()
                    embed = discord.Embed(title="📱 QR Code", color=discord.Color.purple())
                    embed.set_image(url="attachment://qr.png")
                    await ctx.send(embed=embed, file=discord.File(io.BytesIO(qr_data), "qr.png"))
                else:
                    await ctx.send("❌ Could not generate QR code. Please try again.")
        except Exception:
            await ctx.send("❌ Error generating QR code. Please try again.")

    @commands.hybrid_command(
        name="define", description="Look up definition of a word"
    )
    @app_commands.describe(word="Word to define")
    async def define(self, ctx: commands.Context, *, word: str):
        if ctx.interaction:
            await ctx.defer()
        if not word:
            await ctx.send("❌ Please provide a word to define.")
            return
        # Use free dictionary API
        url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send(f"❌ Could not find definition for `{word}`.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("❌ Error connecting to dictionary service.")
            return

        if not data or not isinstance(data, list):
            await ctx.send(f"❌ Could not find definition for `{word}`.")
            return

        entry = data[0]
        meanings = entry.get("meanings", [])
        if not meanings:
            await ctx.send(f"❌ No definitions found for `{word}`.")
            return

        embed = discord.Embed(title=f"📖 Definition of {word}", color=discord.Color.gold())
        for meaning in meanings[:3]:
            part_of_speech = meaning.get("partOfSpeech", "")
            definitions = meaning.get("definitions", [])
            if definitions:
                defi = definitions[0]
                definition = defi.get("definition", "")
                embed.add_field(
                    name=part_of_speech,
                    value=f"*{definition}*",
                    inline=False,
                )
        footer_text = f"Found {len(meanings)} meanings for {word}" if len(meanings) > 1 else None
        for meaning in meanings[:3]:
            for defi in meaning.get("definitions", [])[:1]:
                example = defi.get("example")
                if example:
                    footer_text = f"Example: {example}"
                    break
            if footer_text and "Example:" in footer_text:
                break
        if footer_text:
            embed.set_footer(text=footer_text)
        await ctx.send(embed=embed)


class ReminderCog(commands.Cog):
    """Persistent reminder system with aiosqlite backend."""

    def __init__(self, bot):
        self.bot = bot

    def cog_load(self):
        self._reminder_check.start()

    def cog_unload(self):
        self._reminder_check.stop()

    @tasks.loop(minutes=1)
    async def _reminder_check(self):
        now = datetime.now(timezone.utc).isoformat()
        async with db._conn.execute(
            "SELECT id, user_id, channel_id, message FROM reminders WHERE run_at <= ?", (now,)
        ) as rows:
            due = await rows.fetchall()
        for reminder_id, user_id, channel_id, message in due:
            try:
                channel = self.bot.get_channel(channel_id)
                if channel is not None:
                    await channel.send(f"<@!{user_id}> {message}")
                else:
                    user = await self.bot.fetch_user(user_id)
                    await user.send(message)
            except Exception:
                pass
            await db._conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
        await db._conn.commit()

    @_reminder_check.before_loop
    async def before_reminder_check(self):
        await self.bot.wait_until_ready()

    @commands.hybrid_command(
        name="remind",
        aliases=["reminder"],
        description="Set a reminder (e.g. /remind 10m Buy milk)",
    )
    @app_commands.describe(
        duration="How long from now (e.g. 5m, 2h, 1d)",
        text="What to remind you about",
    )
    async def set_reminder(self, ctx: commands.Context, duration: str, *, text: str):
        seconds = parse_time_duration(duration)
        if seconds is None:
            await ctx.send(
                "Invalid duration format. Use `s`, `m`, `h`, or `d` (e.g. `5m`, `2h`, `1d`, `30s`)."
            )
            return

        run_at = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
        await db._conn.execute(
            "INSERT INTO reminders (user_id, channel_id, message, run_at) VALUES (?, ?, ?, ?)",
            (ctx.author.id, ctx.channel.id, text, run_at),
        )
        await db._conn.commit()

        await ctx.send(
            f"✅ Reminder set! I'll remind you in `{duration}`: \"{text}\""
        )

    @commands.hybrid_command(name="reminders", description="List all your active reminders")
    async def list_reminders(self, ctx: commands.Context):
        async with db._conn.execute(
            "SELECT id, message, run_at FROM reminders WHERE user_id=?", (ctx.author.id,)
        ) as rows:
            rows_data = await rows.fetchall()

        if not rows_data:
            await ctx.send("You have no active reminders.")
            return

        lines = []
        now = datetime.now(timezone.utc)
        for reminder_id, message, run_at in rows_data:
            try:
                run_dt = datetime.fromisoformat(run_at)
                delta = run_dt - now
                total_seconds = int(delta.total_seconds())
                if total_seconds > 0:
                    hours = total_seconds // 3600
                    minutes = (total_seconds % 3600) // 60
                    time_str = f"{hours}h {minutes}m" if hours else f"{minutes}m"
                else:
                    time_str = "Due now!"
            except Exception:
                time_str = "Unknown"

            lines.append(f"• ID {reminder_id}: {message} (due: {time_str})")

        await ctx.send("\n".join(lines))

    @commands.hybrid_command(
        name="reminder_remove", aliases=["remrem", "delreminder"], description="Remove a reminder by ID"
    )
    async def remove_reminder(self, ctx: commands.Context, reminder_id: int):
        await db._conn.execute(
            "DELETE FROM reminders WHERE id=? AND user_id=?", (reminder_id, ctx.author.id)
        )
        await db._conn.commit()
        cursor = await db._conn.execute("SELECT changes()")
        changes = (await cursor.fetchone())[0]

        if changes == 0:
            await ctx.send(f"❌ No reminder found with ID `{reminder_id}`. Use `{DEFAULT_PREFIX}reminders` to list your IDs.")
        else:
            await ctx.send(f"✅ Reminder ID `{reminder_id}` removed.")


async def setup(bot):
    await bot.add_cog(Utility(bot))
    await bot.add_cog(ReminderCog(bot))
