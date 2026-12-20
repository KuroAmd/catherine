import time
import discord
from discord import app_commands
from discord.ext import commands
from database.database import db


class Stats(commands.Cog):
    """Message counter, command usage stats, and voice activity tracking."""

    def __init__(self, bot):
        self.bot = bot
        self.message_counts = {}  # user_id -> count (in-memory cache)
        self.command_counts = {}  # command_name -> count
        self.voice_time = {}  # user_id -> seconds in voice (in-memory)
        self._voice_start_times = {}  # user_id -> timestamp when they joined voice

    # ---------------- MESSAGE STATS ----------------
    @app_commands.command(name="messagestats", description="Show your message count")
    async def messagestats_slash(self, interaction: discord.Interaction):
        count = self.message_counts.get(interaction.user.id, 0)
        await interaction.response.send_message(f"{interaction.user.mention} has sent **{count}** messages this session.", ephemeral=True)

    @commands.command(name="messagestats", help="Show your message count this session")
    async def messagestats_prefix(self, ctx):
        count = self.message_counts.get(ctx.author.id, 0)
        await ctx.send(f"{ctx.author.mention} has sent **{count}** messages this session.")

    # ---------------- COMMAND STATS ----------------
    @app_commands.command(name="cmdstats", description="Show command usage stats")
    async def cmdstats_slash(self, interaction: discord.Interaction):
        if not self.command_counts:
            await interaction.response.send_message("No command usage data yet.", ephemeral=True)
            return
        embed = discord.Embed(title="Command Usage Stats", color=discord.Color.blue())
        for cmd, count in sorted(self.command_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
            embed.add_field(name=f"/{cmd}", value=f"{count} uses", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(name="cmdstats", help="Show command usage stats this session")
    async def cmdstats_prefix(self, ctx):
        if not self.command_counts:
            await ctx.send("No command usage data yet.")
            return
        lines = [f"{cmd}: {count}" for cmd, count in sorted(self.command_counts.items(), key=lambda x: x[1], reverse=True)[:10]]
        await ctx.send("\n".join(lines))

    # ---------------- VOICE STATS ----------------
    @app_commands.command(name="voicestats", description="Show your voice channel time")
    async def voicestats_slash(self, interaction: discord.Interaction):
        total = self.voice_time.get(interaction.user.id, 0)
        minutes = total // 60
        seconds = total % 60
        await interaction.response.send_message(f"{interaction.user.mention} has spent **{minutes}m {seconds}s** in voice this session.", ephemeral=True)

    @commands.command(name="voicestats", help="Show your voice channel time this session")
    async def voicestats_prefix(self, ctx):
        total = self.voice_time.get(ctx.author.id, 0)
        minutes = total // 60
        seconds = total % 60
        await ctx.send(f"{ctx.author.mention} has spent **{minutes}m {seconds}s** in voice this session.")

    # ---------------- LISTENERS ----------------
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        if not message.guild:
            return
        self.message_counts[message.author.id] = self.message_counts.get(message.author.id, 0) + 1

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        now = time.time()
        # User left voice channel
        if before.channel and not after.channel:
            key = f"{member.id}_voice_start"
            if key in self._voice_start_times:
                start = self._voice_start_times.pop(key)
                elapsed = now - start
                self.voice_time[member.id] = self.voice_time.get(member.id, 0) + int(elapsed)
        # User joined voice channel
        if after.channel and not before.channel:
            self._voice_start_times[f"{member.id}_voice_start"] = now

    @commands.Cog.listener()
    async def on_command(self, ctx):
        name = ctx.command.name if ctx.command else "unknown"
        self.command_counts[name] = self.command_counts.get(name, 0) + 1


async def setup(bot):
    await bot.add_cog(Stats(bot))
