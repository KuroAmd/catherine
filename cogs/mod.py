import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Moderation(commands.Cog):
    """Moderation commands for server management: mute, unmute, warnings, AFK, welcome/goodbye, auto-role, soft-ban, slowmode."""

    def __init__(self, bot):
        self.bot = bot
        self.afk_users = {}  # user_id -> reason
        self.welcome_channels = {}  # guild_id -> channel_id
        self.welcome_messages = {}  # guild_id -> message text

    # ---------------- MUTE / UNMUTE ----------------
    @app_commands.command(name="mute", description="Mute a user")
    @app_commands.describe(user="User to mute", duration="Duration in minutes", reason="Reason")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def mute_slash(self, interaction: discord.Interaction, user: discord.User, duration: int, reason: str = "No reason provided"):
        await interaction.response.defer(thinking=True)
        muted_role = discord.utils.get(interaction.guild.roles, name="Muted")
        if not muted_role:
            muted_role = await interaction.guild.create_role(name="Muted")
            for channel in interaction.guild.channels:
                await channel.set_permissions(muted_role, send_messages=False, read_messages=True, read_history=True)
        await user.add_roles(muted_role, reason=reason)
        await interaction.followup.send(f"Muted {user.mention} for {duration} minutes. Reason: {reason}", ephemeral=True)
        try:
            await user.send(f"You have been muted in {interaction.guild.name} for {duration} minutes. Reason: {reason}")
        except discord.Forbidden:
            pass

    @commands.command(name="mute", aliases=["tempmute"])
    @commands.has_permissions(manage_roles=True)
    async def mute_prefix(self, ctx, user: discord.User, duration: int, *, reason: str = "No reason provided"):
        muted_role = discord.utils.get(ctx.guild.roles, name="Muted")
        if not muted_role:
            muted_role = await ctx.guild.create_role(name="Muted")
            for channel in ctx.guild.channels:
                await channel.set_permissions(muted_role, send_messages=False, read_messages=True, read_history=True)
        await user.add_roles(muted_role, reason=reason)
        await ctx.send(f"Muted {user.mention} for {duration} minutes. Reason: {reason}")
        try:
            await user.send(f"You have been muted in {ctx.guild.name} for {duration} minutes. Reason: {reason}")
        except discord.Forbidden:
            pass

    @app_commands.command(name="unmute", description="Unmute a user")
    @app_commands.describe(user="User to unmute")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def unmute_slash(self, interaction: discord.Interaction, user: discord.User):
        await interaction.response.defer(thinking=True)
        muted_role = discord.utils.get(interaction.guild.roles, name="Muted")
        if muted_role:
            await user.remove_roles(muted_role)
            await interaction.followup.send(f"Unmuted {user.mention}", ephemeral=True)
        else:
            await interaction.followup.send("No Muted role found.", ephemeral=True)

    @commands.command(name="unmute")
    @commands.has_permissions(manage_roles=True)
    async def unmute_prefix(self, ctx, user: discord.User):
        muted_role = discord.utils.get(ctx.guild.roles, name="Muted")
        if muted_role:
            await user.remove_roles(muted_role)
            await ctx.send(f"Unmuted {user.mention}")
        else:
            await ctx.send("No Muted role found.")

    # ---------------- BOT PREFIX ----------------
    @app_commands.command(name="setbotprefix", description="Set bot command prefix for the server")
    @app_commands.describe(prefix="New command prefix")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setprefix_slash(self, interaction: discord.Interaction, prefix: str):
        await db.set_guild_setting(interaction.guild.id, "prefix", prefix)
        await interaction.response.send_message(f"Bot prefix set to `{prefix}`", ephemeral=True)

    @commands.command(name="setbotprefix")
    @commands.has_permissions(manage_guild=True)
    async def setprefix_prefix(self, ctx, prefix: str):
        await db.set_guild_setting(ctx.guild.id, "prefix", prefix)
        await ctx.send(f"Bot prefix set to `{prefix}`")

    # ---------------- SOFT-BAN ----------------
    @app_commands.command(name="softban", description="Soft-ban a user (ban + delete messages + unban)")
    @app_commands.describe(user="User to soft-ban", reason="Reason")
    @app_commands.checks.has_permissions(ban_members=True)
    async def softban_slash(self, interaction: discord.Interaction, user: discord.User, reason: str = "No reason provided"):
        await interaction.response.defer(thinking=True)
        try:
            await interaction.guild.ban(user, reason=reason)
            await interaction.guild.unban(user, reason=reason)
            await interaction.followup.send(f"Soft-banned {user.mention}. Reason: {reason}", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("I don't have permission to soft-ban this user.", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.followup.send(f"Failed to soft-ban: {e}", ephemeral=True)

    @commands.command(name="softban")
    @commands.has_permissions(ban_members=True)
    async def softban_prefix(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.ban(user, reason=reason)
            await ctx.guild.unban(user, reason=reason)
            await ctx.send(f"Soft-banned {user.mention}. Reason: {reason}")
        except discord.Forbidden:
            await ctx.send("I don't have permission to soft-ban this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to soft-ban: {e}")

    # ---------------- SLOWMODE ----------------
    @app_commands.command(name="slowmode", description="Set slowmode delay for a channel")
    @app_commands.describe(delay="Slowmode delay in seconds (0-21600)")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode_slash(self, interaction: discord.Interaction, delay: int):
        await interaction.response.defer(thinking=True)
        if delay < 0 or delay > 21600:
            await interaction.followup.send("Delay must be between 0 and 21600 seconds.", ephemeral=True)
            return
        await interaction.channel.edit(slowmode_delay=delay)
        await interaction.followup.send(f"Slowmode set to {delay} seconds for {interaction.channel.mention}.", ephemeral=True)

    @commands.command(name="slowmode")
    @commands.has_permissions(manage_channels=True)
    async def slowmode_prefix(self, ctx, delay: int):
        if delay < 0 or delay > 21600:
            await ctx.send("Delay must be between 0 and 21600 seconds.")
            return
        await ctx.channel.edit(slowmode_delay=delay)
        await ctx.send(f"Slowmode set to {delay} seconds for {ctx.channel.mention}.")

    # ---------------- AFK ----------------
    @app_commands.command(name="afk", description="Set yourself as AFK")
    @app_commands.describe(reason="Reason for being AFK")
    async def afk_slash(self, interaction: discord.Interaction, reason: str = "AFK"):
        self.afk_users[interaction.user.id] = reason
        await interaction.response.send_message(f"{interaction.user.mention} is now AFK: {reason}", ephemeral=True)

    @commands.command(name="afk")
    async def afk_prefix(self, ctx, *, reason: str = "AFK"):
        self.afk_users[ctx.author.id] = reason
        await ctx.send(f"{ctx.author.mention} is now AFK: {reason}", delete_after=5)

    @commands.command(name="unafk")
    async def unafk_prefix(self, ctx):
        if ctx.author.id in self.afk_users:
            del self.afk_users[ctx.author.id]
            await ctx.send(f"{ctx.author.mention} is no longer AFK.", delete_after=5)

    @commands.command(name="afkcheck")
    async def afkcheck_prefix(self, ctx, user: discord.User):
        if user.id in self.afk_users:
            await ctx.send(f"{user.mention} is AFK: {self.afk_users[user.id]}")
        else:
            await ctx.send(f"{user.mention} is not AFK.")

    # ---------------- WELCOME / GOODBYE ----------------
    @app_commands.command(name="setwelcome", description="Set welcome message channel and text")
    @app_commands.describe(channel="Welcome channel", message="Welcome message text")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setwelcome_slash(self, interaction: discord.Interaction, channel: discord.TextChannel, message: str):
        self.welcome_channels[interaction.guild.id] = channel.id
        self.welcome_messages[interaction.guild.id] = message
        await db.set_guild_setting(interaction.guild.id, "welcome_channel", str(channel.id))
        await db.set_guild_setting(interaction.guild.id, "welcome_message", message)
        await interaction.response.send_message(f"Welcome messages set for {channel.mention}", ephemeral=True)

    @commands.command(name="setwelcome")
    @commands.has_permissions(manage_guild=True)
    async def setwelcome_prefix(self, ctx, channel: discord.TextChannel, *, message: str):
        self.welcome_channels[ctx.guild.id] = channel.id
        self.welcome_messages[ctx.guild.id] = message
        await db.set_guild_setting(ctx.guild.id, "welcome_channel", str(channel.id))
        await db.set_guild_setting(ctx.guild.id, "welcome_message", message)
        await ctx.send(f"Welcome messages set for {channel.mention}")

    @app_commands.command(name="setgoodbye", description="Set goodbye message channel and text")
    @app_commands.describe(channel="Goodbye channel", message="Goodbye message text")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setgoodbye_slash(self, interaction: discord.Interaction, channel: discord.TextChannel, message: str):
        await db.set_guild_setting(interaction.guild.id, "goodbye_channel", str(channel.id))
        await db.set_guild_setting(interaction.guild.id, "goodbye_message", message)
        await interaction.response.send_message(f"Goodbye messages set for {channel.mention}", ephemeral=True)

    @commands.command(name="setgoodbye")
    @commands.has_permissions(manage_guild=True)
    async def setgoodbye_prefix(self, ctx, channel: discord.TextChannel, *, message: str):
        await db.set_guild_setting(ctx.guild.id, "goodbye_channel", str(channel.id))
        await db.set_guild_setting(ctx.guild.id, "goodbye_message", message)
        await ctx.send(f"Goodbye messages set for {channel.mention}")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild_id = member.guild.id
        channel_id = await db.get_guild_setting(guild_id, "welcome_channel")
        message = await db.get_guild_setting(guild_id, "welcome_message")
        if channel_id and message:
            channel = member.guild.get_channel(int(channel_id))
            if channel:
                await channel.send(message.replace("{user}", member.mention))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        guild_id = member.guild.id
        channel_id = await db.get_guild_setting(guild_id, "goodbye_channel")
        message = await db.get_guild_setting(guild_id, "goodbye_message")
        if channel_id and message:
            channel = member.guild.get_channel(int(channel_id))
            if channel:
                await channel.send(message.replace("{user}", member.name))

    # ---------------- AUTO-ROLE ----------------
    @app_commands.command(name="autorole", description="Set auto-role for new members")
    @app_commands.describe(role="Role to assign to new members")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def autorole_slash(self, interaction: discord.Interaction, role: discord.Role):
        await db.set_guild_setting(interaction.guild.id, "autorole", str(role.id))
        await interaction.response.send_message(f"Auto-role set to {role.mention}", ephemeral=True)

    @commands.command(name="autorole")
    @commands.has_permissions(manage_roles=True)
    async def autorole_prefix(self, ctx, role: discord.Role):
        await db.set_guild_setting(ctx.guild.id, "autorole", str(role.id))
        await ctx.send(f"Auto-role set to {role.mention}")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        await self.on_member_join(member)
        role_id = await db.get_guild_setting(member.guild.id, "autorole")
        if role_id:
            role = member.guild.get_role(int(role_id))
            if role:
                try:
                    await member.add_roles(role)
                except discord.Forbidden:
                    pass


async def setup(bot):
    await bot.add_cog(Moderation(bot))
