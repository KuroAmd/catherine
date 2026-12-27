import asyncio
import re
from datetime import datetime
from typing import Any, Optional, Tuple

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import GITHUB_CHANNEL_ID, GITHUB_POLL_SECONDS, GITHUB_TOKEN, GITHUB_USERNAME, OWNER_IDS
from database.database import db

_GH_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
_API_BASE = "https://api.github.com"


def validate_github_username(username: str) -> bool:
    """Return True if username matches GitHub's username format rules."""
    return bool(_GH_USER_RE.fullmatch(username.strip()))


def build_github_headers(etag: Optional[str] = None) -> dict[str, str]:
    """Build GitHub REST API v3 request headers using env-configured token if present."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "DiscordBot/2.0 (discord.py)",
        "Accept-Encoding": "gzip, deflate",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    if etag:
        headers["If-None-Match"] = etag
    return headers


def truncate_text(text: str, limit: int = 200) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 3)].rstrip() + "..."


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def format_event_embed(event: dict[str, Any]) -> discord.Embed:
    """Format a GitHub API event dictionary into a Discord Embed."""
    etype = event.get("type", "Event")
    actor = event.get("actor") or {}
    actor_login = actor.get("display_login") or actor.get("login") or "GitHub"
    actor_avatar = actor.get("avatar_url")
    repo_name = (event.get("repo") or {}).get("name", "unknown/repo")
    repo_url = f"https://github.com/{repo_name}"
    payload = event.get("payload") or {}
    created_at = _parse_iso(event.get("created_at"))

    color = discord.Color.blurple()
    title = f"{etype} in {repo_name}"
    url = repo_url
    description = ""

    if etype == "PushEvent":
        color = discord.Color.green()
        ref = (payload.get("ref") or "").removeprefix("refs/heads/")
        commits = payload.get("commits") or []
        size = payload.get("size") or len(commits)
        title = f"Pushed {size} commit(s) to {repo_name} ({ref or 'default'})"
        head = payload.get("head")
        before = payload.get("before")
        if head and before:
            url = f"{repo_url}/compare/{before[:7]}...{head[:7]}"
        lines = []
        for c in commits[:5]:
            sha = (c.get("sha") or "")[:7]
            msg = truncate_text((c.get("message") or "").splitlines()[0], 80)
            lines.append(f"• [`{sha}`]({repo_url}/commit/{c.get('sha', '')}) {msg}")
        if len(commits) > 5:
            lines.append(f"…and {len(commits) - 5} more commit(s)")
        description = "\n".join(lines) or f"Branch `{ref}` updated."

    elif etype == "PullRequestEvent":
        pr = payload.get("pull_request") or {}
        action = payload.get("action", "updated")
        merged = action == "closed" and pr.get("merged")
        verb = "Merged" if merged else action.capitalize()
        color = discord.Color.purple() if merged else discord.Color.blue()
        num = pr.get("number") or payload.get("number", "")
        title = f"{verb} PR #{num} in {repo_name}"
        url = pr.get("html_url") or repo_url
        description = truncate_text(pr.get("title") or "", 300)

    elif etype == "IssuesEvent":
        issue = payload.get("issue") or {}
        action = (payload.get("action") or "updated").capitalize()
        color = discord.Color.orange()
        title = f"{action} Issue #{issue.get('number', '')} in {repo_name}"
        url = issue.get("html_url") or repo_url
        description = truncate_text(issue.get("title") or "", 300)

    elif etype in ("IssueCommentEvent", "PullRequestReviewCommentEvent"):
        comment = payload.get("comment") or {}
        issue = payload.get("issue") or payload.get("pull_request") or {}
        color = discord.Color.teal()
        title = f"Commented on #{issue.get('number', '')} in {repo_name}"
        url = comment.get("html_url") or repo_url
        description = truncate_text(comment.get("body") or "", 300)

    elif etype == "CreateEvent":
        ref_type = payload.get("ref_type", "resource")
        ref = payload.get("ref") or repo_name
        color = discord.Color.blue()
        title = f"Created {ref_type} `{ref}` in {repo_name}"

    elif etype == "DeleteEvent":
        ref_type = payload.get("ref_type", "branch")
        ref = payload.get("ref") or ""
        color = discord.Color.dark_grey()
        title = f"Deleted {ref_type} `{ref}` in {repo_name}"

    elif etype == "ReleaseEvent":
        rel = payload.get("release") or {}
        action = (payload.get("action") or "published").capitalize()
        color = discord.Color.gold()
        tag = rel.get("tag_name") or rel.get("name") or ""
        title = f"{action} release `{tag}` in {repo_name}"
        url = rel.get("html_url") or repo_url
        description = truncate_text(rel.get("body") or rel.get("name") or "", 300)

    elif etype == "WatchEvent":
        color = discord.Color.gold()
        title = f"Starred {repo_name}"

    elif etype == "ForkEvent":
        forkee = (payload.get("forkee") or {}).get("full_name", "")
        color = discord.Color.teal()
        title = f"Forked {repo_name}" + (f" → {forkee}" if forkee else "")
        if forkee:
            url = f"https://github.com/{forkee}"

    embed = discord.Embed(
        title=truncate_text(title, 250),
        url=url,
        description=description or None,
        color=color,
        timestamp=created_at,
    )
    embed.set_author(
        name=actor_login,
        url=f"https://github.com/{actor_login}",
        icon_url=actor_avatar,
    )
    embed.set_footer(text=f"GitHub • {etype}")
    return embed


class GitHubCog(commands.Cog):
    """Connect a GitHub account and auto-post GitHub activity to a configured channel."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None
        self._etag: Optional[str] = None
        self._etag_user: Optional[str] = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12))
        self.github_poll.start()

    async def cog_unload(self):
        if self.github_poll.is_running():
            self.github_poll.cancel()
        if self.session and not self.session.closed:
            await self.session.close()

    # ------------------------------------------------------------------
    # Config & API helpers
    # ------------------------------------------------------------------

    async def _get_feed_username(self) -> str:
        if db._conn is not None:
            saved = await db.get_guild_setting(0, "github_feed_username")
            if saved:
                return saved.strip()
        return GITHUB_USERNAME

    async def _get_feed_channel_id(self) -> int:
        if db._conn is not None:
            saved = await db.get_guild_setting(0, "github_feed_channel_id")
            if saved and saved.isdigit():
                return int(saved)
        return GITHUB_CHANNEL_ID

    async def _resolve_username(self, discord_user_id: int, explicit: Optional[str]) -> Optional[str]:
        if explicit:
            return explicit.strip()
        linked = await db.get_github_link(discord_user_id)
        if linked:
            return linked
        feed_user = await self._get_feed_username()
        return feed_user or None

    async def _api_get(
        self, path: str, etag: Optional[str] = None
    ) -> Tuple[int, Any, Optional[str]]:
        if self.session is None or self.session.closed:
            return 0, None, etag
        url = f"{_API_BASE}{path}"
        try:
            async with self.session.get(url, headers=build_github_headers(etag)) as resp:
                new_etag = resp.headers.get("ETag") or etag
                if resp.status == 304:
                    return 304, None, new_etag
                if resp.status != 200:
                    return resp.status, None, new_etag
                data = await resp.json()
                return resp.status, data, new_etag
        except Exception:
            return 0, None, etag

    async def _fetch_profile(self, username: str) -> Tuple[int, Optional[dict]]:
        status, data, _ = await self._api_get(f"/users/{username}")
        return status, data if isinstance(data, dict) else None

    async def _fetch_events(
        self, username: str, etag: Optional[str] = None
    ) -> Tuple[int, Optional[list], Optional[str]]:
        # /events includes private repo events when authenticated with GITHUB_TOKEN
        endpoint = f"/users/{username}/events" if GITHUB_TOKEN else f"/users/{username}/events/public"
        status, data, new_etag = await self._api_get(endpoint, etag=etag)
        return status, data if isinstance(data, list) else None, new_etag

    # ------------------------------------------------------------------
    # Background GitHub activity auto-poster
    # ------------------------------------------------------------------

    @tasks.loop(seconds=GITHUB_POLL_SECONDS)
    async def github_poll(self):
        username = await self._get_feed_username()
        channel_id = await self._get_feed_channel_id()
        if not username or not channel_id or db._conn is None:
            return

        if self._etag_user != username.lower():
            self._etag = None
            self._etag_user = username.lower()

        status, events, new_etag = await self._fetch_events(username, etag=self._etag)
        self._etag = new_etag
        if status == 304 or status != 200 or not events:
            return

        state_key = f"github_last_event_id:{username.lower()}"
        last_id = await db.get_guild_setting(0, state_key)

        # First poll: record baseline newest event ID without dumping old history
        if not last_id:
            newest_id = str(events[0].get("id", ""))
            if newest_id:
                await db.set_guild_setting(0, state_key, newest_id)
            return

        new_events = []
        for ev in events:
            if str(ev.get("id", "")) == last_id:
                break
            new_events.append(ev)

        if not new_events:
            return

        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except Exception:
                return

        # Post chronologically (oldest unseen -> newest unseen), max 5 per cycle
        to_post = list(reversed(new_events[:5]))
        for ev in to_post:
            try:
                await channel.send(embed=format_event_embed(ev))
                await asyncio.sleep(0.5)
            except Exception:
                break

        newest_id = str(events[0].get("id", ""))
        if newest_id:
            await db.set_guild_setting(0, state_key, newest_id)

    @github_poll.before_loop
    async def _before_github_poll(self):
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------------
    # Commands (/github hybrid group)
    # ------------------------------------------------------------------

    @commands.hybrid_group(
        name="github",
        aliases=["gh"],
        fallback="profile",
        description="GitHub profile, account connection, and activity feed",
    )
    @app_commands.describe(username="GitHub username (defaults to your linked or bot feed account)")
    async def github(self, ctx: commands.Context, username: Optional[str] = None):
        if ctx.interaction:
            await ctx.defer()
        target = await self._resolve_username(ctx.author.id, username)
        if not target:
            await ctx.send("No GitHub account linked yet. Run `/github connect <username>` or set `GITHUB_USERNAME`.")
            return
        if not validate_github_username(target):
            await ctx.send(f"Invalid GitHub username `{target}`.")
            return

        status, profile = await self._fetch_profile(target)
        if status == 404 or not profile:
            await ctx.send(f"GitHub user `{target}` was not found (status `{status}`).")
            return

        embed = discord.Embed(
            title=f"{profile.get('name') or target} (@{profile.get('login', target)})",
            url=profile.get("html_url", f"https://github.com/{target}"),
            description=truncate_text(profile.get("bio") or "No bio.", 400),
            color=discord.Color.dark_embed(),
        )
        if profile.get("avatar_url"):
            embed.set_thumbnail(url=profile["avatar_url"])
        embed.add_field(name="Public Repos", value=str(profile.get("public_repos", 0)), inline=True)
        embed.add_field(name="Followers", value=str(profile.get("followers", 0)), inline=True)
        embed.add_field(name="Following", value=str(profile.get("following", 0)), inline=True)
        if profile.get("company"):
            embed.add_field(name="Company", value=truncate_text(profile["company"], 100), inline=True)
        if profile.get("location"):
            embed.add_field(name="Location", value=truncate_text(profile["location"], 100), inline=True)
        embed.set_footer(text=f"GitHub Profile • Joined {(profile.get('created_at') or '')[:10]}")
        await ctx.send(embed=embed)

    @github.command(name="connect", description="Connect a GitHub account to your Discord profile (or bot feed)")
    @app_commands.describe(
        username="GitHub username to connect",
        set_feed="Owner only: also set this account as the auto-post feed account",
    )
    async def github_connect(self, ctx: commands.Context, username: str, set_feed: bool = False):
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
        cleaned = username.strip().lstrip("@")
        if not validate_github_username(cleaned):
            await ctx.send(f"Invalid GitHub username `{username}`.")
            return

        status, profile = await self._fetch_profile(cleaned)
        if status != 200 or not profile:
            await ctx.send(f"Could not find GitHub account `{cleaned}` (status `{status}`).")
            return

        login = profile.get("login", cleaned)
        await db.set_github_link(ctx.author.id, login)
        msg = f"✅ Connected your Discord account to GitHub **`{login}`**."

        if set_feed:
            if ctx.author.id not in OWNER_IDS:
                msg += "\n⚠️ Only bot owners can change the global auto-post feed account."
            else:
                await db.set_guild_setting(0, "github_feed_username", login)
                self._etag = None
                # Seed baseline ID so existing history isn't spammed
                ev_status, events, new_etag = await self._fetch_events(login)
                if ev_status == 200 and events:
                    self._etag = new_etag
                    self._etag_user = login.lower()
                    await db.set_guild_setting(0, f"github_last_event_id:{login.lower()}", str(events[0].get("id", "")))
                msg += f"\n📡 Auto-post feed account set to **`{login}`**."
        await ctx.send(msg)

    @github.command(name="disconnect", description="Unlink your connected GitHub account")
    async def github_disconnect(self, ctx: commands.Context):
        existing = await db.get_github_link(ctx.author.id)
        if not existing:
            await ctx.send("You don't have a GitHub account connected.")
            return
        await db.delete_github_link(ctx.author.id)
        await ctx.send(f"Unlinked GitHub account `{existing}` from your profile.")

    @github.command(name="activity", description="Show recent GitHub activity events")
    @app_commands.describe(username="GitHub username (optional)", limit="Number of events to show (1-5)")
    async def github_activity(self, ctx: commands.Context, username: Optional[str] = None, limit: int = 5):
        if ctx.interaction:
            await ctx.defer()
        target = await self._resolve_username(ctx.author.id, username)
        if not target:
            await ctx.send("No GitHub account linked. Run `/github connect <username>` or pass a username.")
            return
        if not validate_github_username(target):
            await ctx.send(f"Invalid GitHub username `{target}`.")
            return

        limit = max(1, min(5, limit))
        status, events, _ = await self._fetch_events(target)
        if status == 404:
            await ctx.send(f"GitHub user `{target}` not found.")
            return
        if status != 200 or not events:
            await ctx.send(f"No recent GitHub activity found for `{target}`.")
            return

        embeds = [format_event_embed(ev) for ev in events[:limit]]
        await ctx.send(content=f"Recent GitHub activity for **{target}**:", embeds=embeds)

    @github.command(name="channel", description="Owner only: set or view the GitHub auto-post channel")
    @app_commands.describe(channel="Text channel to auto-post GitHub activity into")
    async def github_channel(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("Owner-only command.")
            return
        if channel is None:
            ch_id = await self._get_feed_channel_id()
            if ch_id:
                await ctx.send(f"GitHub auto-post channel: <#{ch_id}> (`{ch_id}`).")
            else:
                await ctx.send("No GitHub auto-post channel set (pass a channel or set `GITHUB_CHANNEL_ID`).")
            return
        await db.set_guild_setting(0, "github_feed_channel_id", str(channel.id))
        await ctx.send(f"✅ GitHub activity will auto-post to {channel.mention}.")

    @github.command(name="status", description="Show GitHub integration & auto-post status")
    async def github_status(self, ctx: commands.Context):
        feed_user = await self._get_feed_username()
        feed_ch = await self._get_feed_channel_id()
        personal = await db.get_github_link(ctx.author.id)
        embed = discord.Embed(title="🐙 GitHub Integration Status", color=discord.Color.dark_embed())
        embed.add_field(name="Your Linked Account", value=f"`{personal}`" if personal else "Not linked", inline=True)
        embed.add_field(name="Auto-Post Account", value=f"`{feed_user}`" if feed_user else "Not set", inline=True)
        embed.add_field(name="Auto-Post Channel", value=f"<#{feed_ch}>" if feed_ch else "Not set", inline=True)
        embed.add_field(name="Auth Token (`GITHUB_TOKEN`)", value="Configured ✅" if GITHUB_TOKEN else "Not set (public API)", inline=True)
        embed.add_field(name="Poll Interval", value=f"`{GITHUB_POLL_SECONDS}s`", inline=True)
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(GitHubCog(bot))
