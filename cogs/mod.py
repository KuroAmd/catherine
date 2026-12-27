import datetime
import random
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import LOG_CHANNEL_ID
from database.database import db

DEFAULT_ENCOURAGEMENTS = [
    "Cheer up! You've got this.",
    "You are a great person, don't forget that!",
    "It's okay to take a breather — things will get better.",
    "Even the strongest SoulWorkers need rest sometimes.",
]
SAD_KEYWORDS = ("sad", "depressed", "unhappy", "miserable", "hopeless")


class Moderation(commands.Cog):
    """Merged administration, moderation, welcome/goodbye, AFK, audit logs, and encouragement."""

    def __init__(self, bot):
        self.bot = bot
        self.afk_users: dict[int, str] = {}

    async def cog_check(self, ctx: commands.Context) -> bool:
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _get_log_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        channel_id = await db.get_guild_setting(guild.id, "log_channel")
        cid = int(channel_id) if channel_id and channel_id.isdigit() else LOG_CHANNEL_ID
        if cid:
            ch = guild.get_channel(cid)
            if isinstance(ch, discord.TextChannel):
                return ch
        return None

    async def _send_log(self, guild: discord.Guild, title: str, description: str, color: discord.Color = discord.Color.orange()):
        ch = await self._get_log_channel(guild)
        if not ch:
            return
        embed = discord.Embed(
            title=title,
            description=description[:4000],
            color=color,
            timestamp=datetime.datetime.now(datetime.timezone.utc),
        )
        try:
            await ch.send(embed=embed)
        except discord.HTTPException:
            pass

    async def _welcome_channel(self, member: discord.Member) -> Optional[discord.TextChannel]:
        channel_id = await db.get_guild_setting(member.guild.id, "welcome_channel")
        if channel_id and channel_id.isdigit():
            ch = member.guild.get_channel(int(channel_id))
            if isinstance(ch, discord.TextChannel):
                return ch
        return member.guild.system_channel or discord.utils.get(member.guild.text_channels, name="general")

    # ------------------------------------------------------------------
    # Message cleanup & moderation
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="clear", aliases=["purge"], description="Clear messages from the channel (1-100)")
    @app_commands.describe(amount="Number of messages to clear (1-100)")
    @commands.has_permissions(manage_messages=True)
    async def clear(self, ctx: commands.Context, amount: int = 5):
        amount = max(1, min(100, amount))
        if ctx.interaction:
            await ctx.defer(ephemeral=True)
            deleted = await ctx.channel.purge(limit=amount)
            await ctx.send(f"Cleared {len(deleted)} message(s).", ephemeral=True)
        else:
            deleted = await ctx.channel.purge(limit=amount + 1)
            await ctx.send(f"Cleared {max(0, len(deleted) - 1)} message(s).", delete_after=5)
        await self._send_log(
            ctx.guild,
            "Messages Cleared",
            f"**Channel:** {ctx.channel.mention}\n**Moderator:** {ctx.author.mention}\n**Count:** {len(deleted)}",
            discord.Color.red(),
        )

    @commands.hybrid_command(name="ban", description="Ban a user from the server")
    @app_commands.describe(user="User to ban", reason="Reason for ban")
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx: commands.Context, user: discord.User, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.ban(user, reason=reason)
            await db.add_warning(user.id, ctx.guild.id, ctx.author.id, f"Banned: {reason}")
            await ctx.send(f"Banned {user.mention} for: {reason}")
            await self._send_log(
                ctx.guild,
                "Member Banned",
                f"**User:** {user} (`{user.id}`)\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
                discord.Color.dark_red(),
            )
        except discord.Forbidden:
            await ctx.send("I don't have permission to ban this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to ban: {e}")

    @commands.hybrid_command(name="unban", description="Unban a user by ID")
    @app_commands.describe(user_id="User ID to unban", reason="Reason for unban")
    @commands.has_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user_id: str, *, reason: str = "No reason provided"):
        try:
            target = await self.bot.fetch_user(int(user_id))
            await ctx.guild.unban(target, reason=reason)
            await ctx.send(f"Unbanned {target.mention}.")
            await self._send_log(
                ctx.guild,
                "Member Unbanned",
                f"**User:** {target} (`{target.id}`)\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
                discord.Color.green(),
            )
        except (ValueError, discord.NotFound):
            await ctx.send("Invalid or unbanned user ID.")
        except discord.Forbidden:
            await ctx.send("I don't have permission to unban this user.")

    @commands.hybrid_command(name="kick", description="Kick a member from the server")
    @app_commands.describe(user="Member to kick", reason="Reason for kick")
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx: commands.Context, user: discord.Member, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.kick(user, reason=reason)
            await ctx.send(f"Kicked {user.mention} for: {reason}")
            await self._send_log(
                ctx.guild,
                "Member Kicked",
                f"**User:** {user} (`{user.id}`)\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
                discord.Color.orange(),
            )
        except discord.Forbidden:
            await ctx.send("I don't have permission to kick this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to kick: {e}")

    @commands.hybrid_command(name="softban", description="Soft-ban a member (ban + delete recent messages + unban)")
    @app_commands.describe(user="Member to soft-ban", reason="Reason")
    @commands.has_permissions(ban_members=True)
    async def softban(self, ctx: commands.Context, user: discord.Member, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.ban(user, reason=f"Softban: {reason}", delete_message_seconds=86400)
            await ctx.guild.unban(user, reason=f"Softban unban: {reason}")
            await ctx.send(f"Soft-banned {user.mention}. Reason: {reason}")
            await self._send_log(
                ctx.guild,
                "Member Soft-banned",
                f"**User:** {user} (`{user.id}`)\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
                discord.Color.orange(),
            )
        except discord.Forbidden:
            await ctx.send("I don't have permission to soft-ban this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to soft-ban: {e}")

    @commands.hybrid_command(name="mute", aliases=["tempmute"], description="Timeout (mute) a member")
    @app_commands.describe(user="Member to mute", duration="Duration in minutes (1-40320)", reason="Reason")
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx: commands.Context, user: discord.Member, duration: int = 10, *, reason: str = "No reason provided"):
        duration = max(1, min(40320, duration))
        until = discord.utils.utcnow() + datetime.timedelta(minutes=duration)
        try:
            await user.timeout(until, reason=reason)
            await ctx.send(f"Muted {user.mention} for **{duration}** minute(s). Reason: {reason}")
            try:
                await user.send(f"You have been muted in **{ctx.guild.name}** for {duration} minute(s). Reason: {reason}")
            except discord.Forbidden:
                pass
            await self._send_log(
                ctx.guild,
                "Member Muted",
                f"**User:** {user.mention}\n**Moderator:** {ctx.author.mention}\n**Duration:** {duration}m\n**Reason:** {reason}",
                discord.Color.orange(),
            )
        except discord.Forbidden:
            await ctx.send("I don't have permission to timeout this member.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to mute: {e}")

    @commands.hybrid_command(name="unmute", description="Remove timeout/mute from a member")
    @app_commands.describe(user="Member to unmute")
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx: commands.Context, user: discord.Member):
        changed = False
        try:
            if user.is_timed_out():
                await user.timeout(None, reason=f"Unmuted by {ctx.author}")
                changed = True
            muted_role = discord.utils.get(ctx.guild.roles, name="Muted")
            if muted_role and muted_role in user.roles:
                await user.remove_roles(muted_role, reason=f"Unmuted by {ctx.author}")
                changed = True
        except discord.Forbidden:
            await ctx.send("I don't have permission to unmute this member.")
            return
        if changed:
            await ctx.send(f"Unmuted {user.mention}.")
        else:
            await ctx.send(f"{user.mention} is not muted.")

    @commands.hybrid_command(name="slowmode", description="Set slowmode delay for the current channel (0-21600s)")
    @app_commands.describe(delay="Slowmode delay in seconds (0-21600)")
    @commands.has_permissions(manage_channels=True)
    async def slowmode(self, ctx: commands.Context, delay: int):
        if delay < 0 or delay > 21600:
            await ctx.send("Delay must be between 0 and 21600 seconds.")
            return
        await ctx.channel.edit(slowmode_delay=delay)
        await ctx.send(f"Slowmode set to **{delay}s** for {ctx.channel.mention}.")

    # ------------------------------------------------------------------
    # Warnings
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="warn", description="Warn a user")
    @app_commands.describe(user="User to warn", reason="Reason for warning")
    @commands.has_permissions(manage_guild=True)
    async def warn(self, ctx: commands.Context, user: discord.User, *, reason: str = "No reason provided"):
        await db.add_warning(user.id, ctx.guild.id, ctx.author.id, reason)
        await ctx.send(f"Warned {user.mention} for: {reason}")
        await self._send_log(
            ctx.guild,
            "Member Warned",
            f"**User:** {user.mention}\n**Moderator:** {ctx.author.mention}\n**Reason:** {reason}",
            discord.Color.gold(),
        )

    @commands.hybrid_command(name="warnings", description="View warnings for a user")
    @app_commands.describe(user="User to check warnings for")
    async def warnings(self, ctx: commands.Context, user: discord.User):
        rows = await db.get_warnings(user.id, ctx.guild.id)
        if not rows:
            await ctx.send(f"{user.mention} has no warnings.")
            return
        embed = discord.Embed(title=f"Warnings for {user}", color=discord.Color.orange())
        for i, w in enumerate(rows[:10], 1):
            embed.add_field(
                name=f"#{i} • {w.get('created_at', '')}",
                value=f"By: <@{w['moderator_id']}>\nReason: {w['reason']}",
                inline=False,
            )
        await ctx.send(embed=embed)

    @commands.command(name="clearwarnings", help="Clear all warnings for a user in this server")
    @commands.has_permissions(manage_guild=True)
    async def clearwarnings(self, ctx: commands.Context, user: discord.User):
        await db.clear_warnings(user.id, ctx.guild.id)
        await ctx.send(f"Cleared warnings for {user.mention}.")

    # ------------------------------------------------------------------
    # Server settings (prefix, welcome/goodbye, autorole, audit log)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="setprefix", aliases=["setbotprefix"], description="Set command prefix for this server")
    @app_commands.describe(prefix="New command prefix")
    @commands.has_permissions(manage_guild=True)
    async def setprefix(self, ctx: commands.Context, prefix: str):
        await db.set_guild_setting(ctx.guild.id, "prefix", prefix)
        await ctx.send(f"Server prefix set to `{prefix}`")

    @commands.hybrid_command(name="settings", description="View all configured settings for this server")
    async def settings(self, ctx: commands.Context):
        gid = ctx.guild.id
        prefix = await db.get_guild_setting(gid, "prefix") or "s."
        welcome_ch = await db.get_guild_setting(gid, "welcome_channel")
        welcome_msg = await db.get_guild_setting(gid, "welcome_message")
        goodbye_ch = await db.get_guild_setting(gid, "goodbye_channel")
        suggest_ch = await db.get_guild_setting(gid, "suggestion_channel")
        log_ch = await db.get_guild_setting(gid, "log_channel")
        autorole = await db.get_guild_setting(gid, "autorole")
        mood = await db.get_guild_setting(gid, "mood") or "(none)"
        responding = "ON" if await db.get_guild_setting(gid, "responding") == "1" else "OFF"

        embed = discord.Embed(title=f"⚙️ Settings — {ctx.guild.name}", color=discord.Color.purple())
        embed.add_field(name="Prefix", value=f"`{prefix}`", inline=True)
        embed.add_field(name="Personality Mood", value=f"`{mood}`", inline=True)
        embed.add_field(name="Encouragements", value=responding, inline=True)
        embed.add_field(name="Welcome Channel", value=f"<#{welcome_ch}>" if welcome_ch else "Not set", inline=True)
        embed.add_field(name="Goodbye Channel", value=f"<#{goodbye_ch}>" if goodbye_ch else "Not set", inline=True)
        embed.add_field(name="Suggestion Channel", value=f"<#{suggest_ch}>" if suggest_ch else "Not set", inline=True)
        embed.add_field(name="Audit Log Channel", value=f"<#{log_ch}>" if log_ch else "Not set", inline=True)
        embed.add_field(name="Auto-Role", value=f"<@&{autorole}>" if autorole else "Not set", inline=True)
        if welcome_msg:
            embed.add_field(name="Welcome Message", value=welcome_msg[:1024], inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="setlogchannel", help="Set the server audit log channel")
    @commands.has_permissions(manage_guild=True)
    async def setlogchannel(self, ctx: commands.Context, channel: discord.TextChannel):
        await db.set_guild_setting(ctx.guild.id, "log_channel", str(channel.id))
        await ctx.send(f"Audit log channel set to {channel.mention}.")

    @commands.hybrid_command(name="setwelcome", description="Set welcome message channel and text ({user} for mention)")
    @app_commands.describe(channel="Welcome channel", message="Welcome text ({user} = mention)")
    @commands.has_permissions(manage_guild=True)
    async def setwelcome(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str):
        await db.set_guild_setting(ctx.guild.id, "welcome_channel", str(channel.id))
        await db.set_guild_setting(ctx.guild.id, "welcome_message", message)
        await ctx.send(f"Welcome messages set for {channel.mention}.")

    @commands.hybrid_command(name="setgoodbye", description="Set goodbye message channel and text ({user} for name)")
    @app_commands.describe(channel="Goodbye channel", message="Goodbye text ({user} = username)")
    @commands.has_permissions(manage_guild=True)
    async def setgoodbye(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str):
        await db.set_guild_setting(ctx.guild.id, "goodbye_channel", str(channel.id))
        await db.set_guild_setting(ctx.guild.id, "goodbye_message", message)
        await ctx.send(f"Goodbye messages set for {channel.mention}.")

    @commands.command(name="weltest", help="Test the configured welcome message")
    @commands.has_permissions(manage_guild=True)
    async def weltest(self, ctx: commands.Context, channel: Optional[discord.TextChannel] = None):
        target_ch = channel or await self._welcome_channel(ctx.author)
        if not target_ch:
            await ctx.send("No welcome channel found. Use `/setwelcome` first.")
            return
        mood = await self.bot.get_mood(ctx.guild.id) if hasattr(self.bot, "get_mood") else ""
        template = await db.get_guild_setting(ctx.guild.id, "welcome_message") or "Welcome {user}!"
        await target_ch.send(template.replace("{user}", ctx.author.mention) + mood)
        await ctx.send(f"Sent test welcome message to {target_ch.mention}.")

    @commands.hybrid_command(name="autorole", description="Set auto-role for new members")
    @app_commands.describe(role="Role to assign on join")
    @commands.has_permissions(manage_roles=True)
    async def autorole(self, ctx: commands.Context, role: discord.Role):
        await db.set_guild_setting(ctx.guild.id, "autorole", str(role.id))
        await ctx.send(f"Auto-role set to {role.mention}.")

    # ------------------------------------------------------------------
    # AFK
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="afk", description="Set yourself as AFK")
    @app_commands.describe(reason="Reason for being AFK")
    async def afk(self, ctx: commands.Context, *, reason: str = "AFK"):
        self.afk_users[ctx.author.id] = reason
        await ctx.send(f"{ctx.author.mention} is now AFK: {reason}", delete_after=10)

    @commands.command(name="unafk", help="Clear your AFK status")
    async def unafk(self, ctx: commands.Context):
        if self.afk_users.pop(ctx.author.id, None) is not None:
            await ctx.send(f"{ctx.author.mention} is no longer AFK.", delete_after=10)
        else:
            await ctx.send("You aren't currently AFK.", delete_after=10)

    @commands.command(name="afkcheck", help="Check if a user is AFK")
    async def afkcheck(self, ctx: commands.Context, user: discord.User):
        reason = self.afk_users.get(user.id)
        if reason is not None:
            await ctx.send(f"{user.mention} is AFK: {reason}")
        else:
            await ctx.send(f"{user.mention} is not AFK.")

    # ------------------------------------------------------------------
    # Encouragements (replaces old cog4 replit.db responder)
    # ------------------------------------------------------------------

    @commands.command(name="responding", help="Toggle sad-word encouragement auto-replies")
    @commands.has_permissions(manage_guild=True)
    async def responding(self, ctx: commands.Context, enabled: bool):
        await db.set_guild_setting(ctx.guild.id, "responding", "1" if enabled else "0")
        await ctx.send(f"Encouragement auto-replies are now **{'ON' if enabled else 'OFF'}**.")

    @commands.command(name="encourage_add", help="Add a custom encouragement message")
    @commands.has_permissions(manage_guild=True)
    async def encourage_add(self, ctx: commands.Context, *, message: str):
        items = await db.get_list_setting(ctx.guild.id, "encouragements")
        items.append(message)
        await db.set_list_setting(ctx.guild.id, "encouragements", items)
        await ctx.send(f"Added encouragement #{len(items)}.")

    @commands.command(name="encourage_del", help="Remove a custom encouragement by index")
    @commands.has_permissions(manage_guild=True)
    async def encourage_del(self, ctx: commands.Context, index: int):
        items = await db.get_list_setting(ctx.guild.id, "encouragements")
        if 1 <= index <= len(items):
            removed = items.pop(index - 1)
            await db.set_list_setting(ctx.guild.id, "encouragements", items)
            await ctx.send(f"Removed: `{removed}`")
        else:
            await ctx.send(f"Index must be between 1 and {len(items)}.")

    @commands.command(name="encouragements", help="List all custom encouragement messages")
    async def encourage_list(self, ctx: commands.Context):
        items = await db.get_list_setting(ctx.guild.id, "encouragements")
        if not items:
            await ctx.send("Using default encouragements (no custom messages added).")
            return
        lines = "\n".join(f"{i}. {msg}" for i, msg in enumerate(items, 1))
        await ctx.send(embed=discord.Embed(title="Custom Encouragements", description=lines[:4000], color=discord.Color.green()))

    # ------------------------------------------------------------------
    # Listeners (welcome, goodbye, autorole, AFK, encouragement, audit log)
    # ------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        # Welcome message
        channel = await self._welcome_channel(member)
        message = await db.get_guild_setting(member.guild.id, "welcome_message")
        if channel and message:
            mood = await self.bot.get_mood(member.guild.id) if hasattr(self.bot, "get_mood") else ""
            try:
                await channel.send(message.replace("{user}", member.mention) + mood)
            except discord.HTTPException:
                pass
        # Auto-role
        role_id = await db.get_guild_setting(member.guild.id, "autorole")
        if role_id and role_id.isdigit():
            role = member.guild.get_role(int(role_id))
            if role:
                try:
                    await member.add_roles(role, reason="Auto-role on join")
                except discord.Forbidden:
                    pass
        await self._send_log(
            member.guild,
            "Member Joined",
            f"{member.mention} (`{member.id}`)",
            discord.Color.green(),
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        channel_id = await db.get_guild_setting(member.guild.id, "goodbye_channel")
        message = await db.get_guild_setting(member.guild.id, "goodbye_message")
        if channel_id and channel_id.isdigit() and message:
            channel = member.guild.get_channel(int(channel_id))
            if isinstance(channel, discord.TextChannel):
                try:
                    await channel.send(message.replace("{user}", member.name))
                except discord.HTTPException:
                    pass
        await self._send_log(
            member.guild,
            "Member Left",
            f"{member} (`{member.id}`)",
            discord.Color.dark_grey(),
        )

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        # Auto-clear AFK when user speaks (ignore if invoking afk command)
        if message.author.id in self.afk_users and "afk" not in message.content.lower()[:10]:
            self.afk_users.pop(message.author.id, None)
            try:
                await message.channel.send(f"Welcome back, {message.author.mention}! AFK cleared.", delete_after=6)
            except discord.HTTPException:
                pass
        # Notify if mentioning AFK users
        for user in message.mentions:
            if user.id in self.afk_users:
                try:
                    await message.channel.send(
                        f"**{user.display_name}** is AFK: {self.afk_users[user.id]}",
                        delete_after=10,
                    )
                except discord.HTTPException:
                    pass
        # Sad-word encouragement auto-reply
        if await db.get_guild_setting(message.guild.id, "responding") == "1":
            lower = message.content.lower()
            if any(word in lower for word in SAD_KEYWORDS):
                custom = await db.get_list_setting(message.guild.id, "encouragements")
                pool = DEFAULT_ENCOURAGEMENTS + custom
                try:
                    await message.channel.send(random.choice(pool))
                except discord.HTTPException:
                    pass

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** {before.name} → {after.name}")
        if before.icon != after.icon:
            changes.append("**Icon** updated")
        if changes:
            await self._send_log(after, "Server Updated", "\n".join(changes), discord.Color.blue())

    @commands.Cog.listener()
    async def on_guild_emojis_update(self, guild: discord.Guild, before, after):
        added = set(after) - set(before)
        removed = set(before) - set(after)
        parts = []
        if added:
            parts.append("Added: " + ", ".join(str(e) for e in added))
        if removed:
            parts.append("Removed: " + ", ".join(e.name for e in removed))
        if parts:
            await self._send_log(guild, "Emojis Updated", "\n".join(parts), discord.Color.purple())

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        changes = []
        if before.nick != after.nick:
            changes.append(f"**Nickname:** {before.nick} → {after.nick}")
        added_roles = set(after.roles) - set(before.roles)
        removed_roles = set(before.roles) - set(after.roles)
        if added_roles:
            changes.append("**Roles Added:** " + ", ".join(r.mention for r in added_roles))
        if removed_roles:
            changes.append("**Roles Removed:** " + ", ".join(r.mention for r in removed_roles))
        if changes:
            await self._send_log(
                after.guild,
                f"Member Updated: {after}",
                "\n".join(changes),
                discord.Color.teal(),
            )

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite):
        if invite.guild:
            await self._send_log(
                invite.guild,
                "Invite Created",
                f"**Code:** `{invite.code}`\n**By:** {invite.inviter.mention if invite.inviter else 'Unknown'}\n**Channel:** {invite.channel.mention if invite.channel else 'Unknown'}",
                discord.Color.green(),
            )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.author.bot or not message.guild or not message.content:
            return
        await self._send_log(
            message.guild,
            "Message Deleted",
            f"**Author:** {message.author.mention}\n**Channel:** {message.channel.mention}\n**Content:** {message.content[:1500]}",
            discord.Color.dark_orange(),
        )


async def setup(bot):
    await bot.add_cog(Moderation(bot))
