import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Admin(commands.Cog):
    """Administration and moderation commands."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="clear", description="Clear messages from the channel")
    @app_commands.describe(amount="Number of messages to clear (1-100)")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def clear_slash(self, interaction: discord.Interaction, amount: int = 5):
        if amount > 100:
            amount = 100
        if amount < 1:
            amount = 1
        await interaction.response.defer(thinking=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"Cleared {len(deleted)} message(s).", ephemeral=True)

    @commands.command(name="clear", aliases=["purge"])
    @commands.has_permissions(manage_messages=True)
    async def clear_prefix(self, ctx, amount: int = 5):
        if amount > 100:
            amount = 100
        if amount < 1:
            amount = 1
        deleted = await ctx.channel.purge(limit=amount)
        await ctx.send(f"Cleared {len(deleted)} message(s).", delete_after=5)

    @app_commands.command(name="ban", description="Ban a user from the server")
    @app_commands.describe(user="User to ban", reason="Reason for ban")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban_slash(self, interaction: discord.Interaction, user: discord.User, reason: str = "No reason provided"):
        await interaction.response.defer(thinking=True)
        try:
            await interaction.guild.ban(user, reason=reason)
            await db.add_warning(user.id, interaction.guild.id, interaction.user.id, f"Banned: {reason}")
            await interaction.followup.send(f"Banned {user.mention} for: {reason}", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("I don't have permission to ban this user.", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.followup.send(f"Failed to ban: {e}", ephemeral=True)

    @commands.command(name="ban")
    @commands.has_permissions(ban_members=True)
    async def ban_prefix(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.ban(user, reason=reason)
            await db.add_warning(user.id, ctx.guild.id, ctx.author.id, f"Banned: {reason}")
            await ctx.send(f"Banned {user.mention} for: {reason}")
        except discord.Forbidden:
            await ctx.send("I don't have permission to ban this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to ban: {e}")

    @app_commands.command(name="kick", description="Kick a user from the server")
    @app_commands.describe(user="User to kick", reason="Reason for kick")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick_slash(self, interaction: discord.Interaction, user: discord.User, reason: str = "No reason provided"):
        await interaction.response.defer(thinking=True)
        try:
            await interaction.guild.kick(user, reason=reason)
            await interaction.followup.send(f"Kicked {user.mention} for: {reason}", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("I don't have permission to kick this user.", ephemeral=True)
        except discord.HTTPException as e:
            await interaction.followup.send(f"Failed to kick: {e}", ephemeral=True)

    @commands.command(name="kick")
    @commands.has_permissions(kick_members=True)
    async def kick_prefix(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        try:
            await ctx.guild.kick(user, reason=reason)
            await ctx.send(f"Kicked {user.mention} for: {reason}")
        except discord.Forbidden:
            await ctx.send("I don't have permission to kick this user.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to kick: {e}")

    @app_commands.command(name="warn", description="Warn a user")
    @app_commands.describe(user="User to warn", reason="Reason for warning")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def warn_slash(self, interaction: discord.Interaction, user: discord.User, reason: str = "No reason provided"):
        await interaction.response.defer(thinking=True)
        await db.add_warning(user.id, interaction.guild.id, interaction.user.id, reason)
        await interaction.followup.send(f"Warned {user.mention} for: {reason}", ephemeral=True)

    @app_commands.command(name="warnings", description="View user warnings")
    @app_commands.describe(user="User to check warnings for")
    async def warnings_slash(self, interaction: discord.Interaction, user: discord.User):
        await interaction.response.defer(thinking=True)
        warnings = await db.get_warnings(user.id)
        if not warnings:
            await interaction.followup.send(f"{user.mention} has no warnings.", ephemeral=True)
        else:
            embed = discord.Embed(title=f"Warnings for {user}", color=discord.Color.orange())
            for i, w in enumerate(warnings, 1):
                embed.add_field(name=f"Warning {i}", value=f"By: {w['moderator_id']}\nReason: {w['reason']}", inline=False)
            await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="setprefix", description="Set command prefix for the server")
    @app_commands.describe(prefix="New command prefix")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setprefix_slash(self, interaction: discord.Interaction, prefix: str):
        await db.set_guild_setting(interaction.guild.id, "prefix", prefix)
        await interaction.response.send_message(f"Prefix set to `{prefix}`", ephemeral=True)

    @commands.command(name="setprefix")
    @commands.has_permissions(manage_guild=True)
    async def setprefix_prefix(self, ctx, prefix: str):
        await db.set_guild_setting(ctx.guild.id, "prefix", prefix)
        await ctx.send(f"Prefix set to `{prefix}`")


async def setup(bot):
    await bot.add_cog(Admin(bot))