import datetime
import random
import re
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import OWNER_IDS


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

    @commands.hybrid_command(name="userinfo", aliases=["ui", "user", "مستخدم"], description="Get user information")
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

    @commands.hybrid_command(name="serverinfo", aliases=["server", "سرفر"], description="Get server information")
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

    @commands.hybrid_command(name="avatar", aliases=["av", "pfp", "بروفايل", "صورة"], description="Display a user's avatar")
    @app_commands.describe(user="User to get avatar for")
    async def avatar(self, ctx: commands.Context, user: Optional[discord.User] = None):
        target = user or ctx.author
        embed = discord.Embed(title=f"{target.display_name}'s Avatar", color=discord.Color.blue())
        embed.set_image(url=target.display_avatar.url)
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="clock", aliases=["الساعة", "ساعة", "الوقت"], description="Show the current UTC/GMT clock")
    async def clock(self, ctx: commands.Context):
        now = datetime.datetime.now(datetime.timezone.utc)
        mood = await self.bot.get_mood(ctx.guild.id) if ctx.guild and hasattr(self.bot, "get_mood") else ""
        embed = discord.Embed(
            title="🕒 Right Now",
            description=f"**UTC/GMT:** `{now.strftime('%Y-%m-%d %H:%M:%S')}`\n**Local to you:** {discord.utils.format_dt(now, 'F')}{mood}",
            color=discord.Color.green(),
            timestamp=now,
        )
        await ctx.send(embed=embed)

    @commands.command(name="roles", aliases=["دور", "ادوار"], help="List roles in this server")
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

    @commands.hybrid_command(name="invite", aliases=["b_inv", "لینک"], description="Generate a bot invite link")
    @app_commands.describe(admin="Include Administrator permission?")
    async def invite(self, ctx: commands.Context, admin: bool = False):
        perms = discord.Permissions(administrator=True) if admin else discord.Permissions.none()
        url = discord.utils.oauth_url(self.bot.user.id, permissions=perms, scopes=("bot", "applications.commands"))
        embed = discord.Embed(
            title="Invite Catherine to a server~",
            description=f"[Click here to invite me]({url})",
            url=url,
            color=discord.Color.gold(),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="choose", aliases=["اختر", "اختیار"], description="Pick randomly from comma-separated options")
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


async def setup(bot):
    await bot.add_cog(Utility(bot))
