import discord
from discord import app_commands
from discord.ext import commands
from config import OWNER_IDS


class Utility(commands.Cog):
    """Utility and miscellaneous commands."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="userinfo", description="Get user information")
    @app_commands.describe(user="User to get info for")
    async def userinfo_slash(self, interaction: discord.Interaction, user: discord.User = None):
        await interaction.response.defer(thinking=True)
        target = user or interaction.user
        embed = discord.Embed(color=target.color or discord.Color.default())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=f"{target} (ID: {target.id})", inline=False)
        embed.add_field(name="Created At", value=f"{target.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Roles", value=" ".join([r.mention for r in target.roles[1:][:15]]) or "None", inline=False)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="userinfo", aliases=["ui"])
    async def userinfo_prefix(self, ctx, user: discord.User = None):
        target = user or ctx.author
        embed = discord.Embed(color=target.color or discord.Color.default())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=f"{target} (ID: {target.id})", inline=False)
        embed.add_field(name="Created At", value=f"{target.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Roles", value=" ".join([r.mention for r in target.roles[1:][:15]]) or "None", inline=False)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @app_commands.command(name="serverinfo", description="Get server information")
    async def serverinfo_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        guild = interaction.guild
        embed = discord.Embed(color=discord.Color.blue())
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        embed.add_field(name="Server Name", value=f"{guild.name} (ID: {guild.id})", inline=False)
        embed.add_field(name="Owner", value=f"{guild.owner} (ID: {guild.owner_id})", inline=True)
        embed.add_field(name="Members", value=f"{guild.member_count:,}", inline=True)
        embed.add_field(name="Created At", value=f"{guild.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Channels", value=f"{len(guild.channels)} total", inline=True)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="serverinfo")
    async def serverinfo_prefix(self, ctx):
        guild = ctx.guild
        embed = discord.Embed(color=discord.Color.blue())
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        embed.add_field(name="Server Name", value=f"{guild.name} (ID: {guild.id})", inline=False)
        embed.add_field(name="Owner", value=f"{guild.owner} (ID: {guild.owner_id})", inline=True)
        embed.add_field(name="Members", value=f"{guild.member_count:,}", inline=True)
        embed.add_field(name="Created At", value=f"{guild.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Channels", value=f"{len(guild.channels)} total", inline=True)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @app_commands.command(name="avatar", description="Display user avatar")
    @app_commands.describe(user="User to get avatar for")
    async def avatar_slash(self, interaction: discord.Interaction, user: discord.User = None):
        await interaction.response.defer(thinking=True)
        target = user or interaction.user
        embed = discord.Embed(color=discord.Color.default())
        embed.set_image(url=target.display_avatar.url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="avatar", aliases=["av"])
    async def avatar_prefix(self, ctx, user: discord.User = None):
        target = user or ctx.author
        embed = discord.Embed(color=discord.Color.default())
        embed.set_image(url=target.display_avatar.url)
        await ctx.send(embed=embed)

    @app_commands.command(name="whois", description="Extended user info")
    @app_commands.describe(user="User to get info for")
    async def whois_slash(self, interaction: discord.Interaction, user: discord.User = None):
        await interaction.response.defer(thinking=True)
        target = user or interaction.user
        roles = [r.mention for r in target.roles[1:]]
        embed = discord.Embed(color=target.color or discord.Color.default())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=f"{target} (ID: {target.id})", inline=False)
        embed.add_field(name="Created At", value=f"{target.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Roles", value=" ".join(roles[:20]) or "No roles", inline=False)
        embed.add_field(name="Top Role", value=f"{target.top_role.mention}", inline=True)
        embed.add_field(name="Account Status", value="Verified" if target.status != discord.Status.offline else "Offline", inline=True)
        embed.set_footer(text=f"Requested by {interaction.user}", icon_url=interaction.user.display_avatar.url)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @commands.command(name="whois", aliases=["who"])
    async def whois_prefix(self, ctx, user: discord.User = None):
        target = user or ctx.author
        roles = [r.mention for r in target.roles[1:]]
        embed = discord.Embed(color=target.color or discord.Color.default())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=f"{target} (ID: {target.id})", inline=False)
        embed.add_field(name="Created At", value=f"{target.created_at.strftime('%B %d, %Y %H:%M')}", inline=True)
        embed.add_field(name="Roles", value=" ".join(roles[:20]) or "No roles", inline=False)
        embed.add_field(name="Top Role", value=f"{target.top_role.mention}", inline=True)
        embed.add_field(name="Account Status", value="Verified" if target.status != discord.Status.offline else "Offline", inline=True)
        embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed)

    @app_commands.command(name="sync", description="Sync application commands (owner only)")
    async def sync_slash(self, interaction: discord.Interaction):
        if interaction.user.id not in OWNER_IDS:
            await interaction.response.send_message("You are not the bot owner.", ephemeral=True)
            return
        synced = await self.bot.tree.sync()
        await interaction.response.send_message(f"Synced {len(synced)} command(s).", ephemeral=True)

    @commands.command(name="sync", hidden=True)
    @commands.is_owner()
    async def sync_prefix(self, ctx):
        """Sync app commands (owner only)."""
        synced = await self.bot.tree.sync()
        await ctx.send(f"Synced {len(synced)} command(s).")


async def setup(bot):
    await bot.add_cog(Utility(bot))
