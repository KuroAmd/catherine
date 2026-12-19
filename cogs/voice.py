import asyncio
import discord
from discord import app_commands
from discord.ext import commands
import yt_dlp


class Voice(commands.Cog):
    """Voice channel management with music playback and queueing."""

    def __init__(self, bot):
        self.bot = bot
        # Per-guild music state
        self._queues: dict[int, list[dict]] = {}
        self._players: dict[int, discord.VoiceClient] = {}
        self._now_playing: dict[int, dict] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    def _get_lock(self, guild_id: int) -> asyncio.Lock:
        if guild_id not in self._locks:
            self._locks[guild_id] = asyncio.Lock()
        return self._locks[guild_id]

    def _get_queue(self, guild_id: int) -> list:
        if guild_id not in self._queues:
            self._queues[guild_id] = []
        return self._queues[guild_id]

    def _get_now_playing(self, guild_id: int) -> dict | None:
        return self._now_playing.get(guild_id)

    def _set_now_playing(self, guild_id: int, track: dict | None):
        if track is None:
            self._now_playing.pop(guild_id, None)
        else:
            self._now_playing[guild_id] = track

    # ------------------------------------------------------------------
    # yt-dlp helpers
    # ------------------------------------------------------------------

    YTDL_OPTS = {
        "format": "bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch",
        "source_address": "0.0.0.0",
        "noplaylist": True,
    }

    FFMPEG_OPTS = {
        "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        "options": "-vn",
    }

    async def _extract_info(self, query: str) -> dict | None:
        """Use yt-dlp to resolve a query/URL into an audio source dict."""
        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(
                None,
                lambda: yt_dlp.YoutubeDL(self.YTDL_OPTS).extract_info(query, download=False),
            )
        except Exception:
            return None
        if not data:
            return None
        # yt-dlp may return a list of entries for searches
        entries = data.get("entries")
        if entries:
            data = entries[0]
        return {
            "title": data.get("title", "Unknown title"),
            "url": data.get("url"),
            "webpage_url": data.get("webpage_url") or query,
            "duration": data.get("duration"),
            "uploader": data.get("uploader", "Unknown"),
            "thumbnail": data.get("thumbnail"),
        }

    # ------------------------------------------------------------------
    # Player loop
    # ------------------------------------------------------------------

    async def _play_next(self, guild_id: int, interaction_or_ctx):
        """Play the next track in the queue, if any."""
        queue = self._get_queue(guild_id)
        if not queue:
            self._set_now_playing(guild_id, None)
            vc = self._players.get(guild_id)
            if vc and vc.is_connected():
                await vc.disconnect()
            return

        track = queue.pop(0)
        self._set_now_playing(guild_id, track)

        vc = self._players.get(guild_id)
        if not vc or not vc.is_connected():
            return

        source = discord.FFmpegPCMAudio(track["url"], **self.FFMPEG_OPTS)

        def after_play(error):
            if error:
                print(f"[Voice] Playback error for guild {guild_id}: {error}")
            # Schedule next track
            fut = asyncio.run_coroutine_threadsafe(
                self._play_next(guild_id, interaction_or_ctx), self.bot.loop
            )
            try:
                fut.result()
            except Exception:
                pass

        vc.play(source, after=after_play)

        # Send now-playing message
        embed = discord.Embed(
            title="Now Playing",
            description=f"[{track['title']}]({track['webpage_url']})",
            color=discord.Color.blue(),
        )
        if track.get("thumbnail"):
            embed.set_thumbnail(url=track["thumbnail"])
        embed.add_field(name="Duration", value=self._fmt_duration(track.get("duration")), inline=True)
        embed.add_field(name="Uploader", value=track.get("uploader", "Unknown"), inline=True)
        embed.add_field(name="Remaining in Queue", value=str(len(queue)), inline=True)

        try:
            if hasattr(interaction_or_ctx, "response"):
                await interaction_or_ctx.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction_or_ctx.send(embed=embed)
        except Exception:
            pass

    @staticmethod
    def _fmt_duration(seconds) -> str:
        if not seconds:
            return "Unknown"
        seconds = int(seconds)
        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}:{m:02d}:{s:02d}"
        return f"{m}:{s:02d}"

    # ------------------------------------------------------------------
    # Slash commands
    # ------------------------------------------------------------------

    @app_commands.command(name="joinvc", description="Join your voice channel")
    async def joinvc_slash(self, interaction: discord.Interaction):
        if not interaction.user.voice:
            await interaction.response.send_message("You're not in a voice channel.", ephemeral=True)
            return
        vc = await interaction.user.voice.channel.connect()
        self._players[interaction.guild_id] = vc
        await interaction.response.send_message(f"Joined **{vc.channel.name}**", ephemeral=True)

    @app_commands.command(name="leavevc", description="Leave voice channel and clear queue")
    async def leavevc_slash(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        guild_id = interaction.guild_id
        if vc:
            self._get_queue(guild_id).clear()
            self._set_now_playing(guild_id, None)
            self._players.pop(guild_id, None)
            await vc.disconnect()
            await interaction.response.send_message("Left voice channel. Queue cleared.", ephemeral=True)
        else:
            await interaction.response.send_message("I'm not in a voice channel.", ephemeral=True)

    @app_commands.command(name="play", description="Search and play a song from YouTube")
    @app_commands.describe(query="Song name, artist, or YouTube URL")
    async def play_slash(self, interaction: discord.Interaction, query: str):
        await interaction.response.defer(thinking=True)
        guild_id = interaction.guild_id

        if not interaction.user.voice:
            await interaction.followup.send("You're not in a voice channel.", ephemeral=True)
            return

        # Connect if not already in VC
        vc = interaction.guild.voice_client
        if not vc or not vc.is_connected():
            vc = await interaction.user.voice.channel.connect()
            self._players[guild_id] = vc

        # Resolve the track
        track = await self._extract_info(query)
        if not track:
            await interaction.followup.send("Couldn't find anything for that query.", ephemeral=True)
            return

        # If something is already playing, queue it
        if vc.is_playing() or self._get_now_playing(guild_id):
            self._get_queue(guild_id).append(track)
            embed = discord.Embed(
                title="Added to Queue",
                description=f"[{track['title']}]({track['webpage_url']})",
                color=discord.Color.green(),
            )
            embed.add_field(name="Position", value=str(len(self._get_queue(guild_id))), inline=True)
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        # Otherwise play immediately
        self._get_queue(guild_id).append(track)
        await self._play_next(guild_id, interaction)

    @app_commands.command(name="pause", description="Pause the current track")
    async def pause_slash(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if vc and vc.is_playing():
            vc.pause()
            await interaction.response.send_message("Paused ⏸️", ephemeral=True)
        else:
            await interaction.response.send_message("Nothing is playing.", ephemeral=True)

    @app_commands.command(name="resume", description="Resume the current track")
    async def resume_slash(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if vc and vc.is_paused():
            vc.resume()
            await interaction.response.send_message("Resumed ▶️", ephemeral=True)
        else:
            await interaction.response.send_message("Nothing is paused.", ephemeral=True)

    @app_commands.command(name="skip", description="Skip the current track")
    async def skip_slash(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
            await interaction.response.send_message("Skipped ⏭️", ephemeral=True)
        else:
            await interaction.response.send_message("Nothing is playing.", ephemeral=True)

    @app_commands.command(name="stop", description="Stop playback and clear the queue")
    async def stop_slash(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        guild_id = interaction.guild_id
        if vc:
            self._get_queue(guild_id).clear()
            self._set_now_playing(guild_id, None)
            vc.stop()
            await vc.disconnect()
            self._players.pop(guild_id, None)
            await interaction.response.send_message("Stopped and disconnected. Queue cleared.", ephemeral=True)
        else:
            await interaction.response.send_message("I'm not in a voice channel.", ephemeral=True)

    @app_commands.command(name="queue", description="View the current music queue")
    async def queue_slash(self, interaction: discord.Interaction):
        guild_id = interaction.guild_id
        now_playing = self._get_now_playing(guild_id)
        queue = self._get_queue(guild_id)

        embed = discord.Embed(title="Music Queue", color=discord.Color.purple())
        if now_playing:
            embed.add_field(
                name="Now Playing",
                value=f"[{now_playing['title']}]({now_playing['webpage_url']})",
                inline=False,
            )
        if queue:
            lines = []
            for i, track in enumerate(queue[:10], 1):
                lines.append(f"{i}. [{track['title']}]({track['webpage_url']})")
            if len(queue) > 10:
                lines.append(f"... and {len(queue) - 10} more")
            embed.add_field(name="Up Next", value="\n".join(lines), inline=False)
        else:
            embed.add_field(name="Up Next", value="Queue is empty.", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="nowplaying", description="Show the currently playing track")
    async def nowplaying_slash(self, interaction: discord.Interaction):
        guild_id = interaction.guild_id
        track = self._get_now_playing(guild_id)
        if not track:
            await interaction.response.send_message("Nothing is playing right now.", ephemeral=True)
            return
        embed = discord.Embed(
            title="Now Playing",
            description=f"[{track['title']}]({track['webpage_url']})",
            color=discord.Color.blue(),
        )
        if track.get("thumbnail"):
            embed.set_thumbnail(url=track["thumbnail"])
        embed.add_field(name="Duration", value=self._fmt_duration(track.get("duration")), inline=True)
        embed.add_field(name="Uploader", value=track.get("uploader", "Unknown"), inline=True)
        embed.add_field(name="Queued", value=str(len(self._get_queue(guild_id))), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ------------------------------------------------------------------
    # Prefix commands
    # ------------------------------------------------------------------

    @commands.command(name="joinvc")
    async def joinvc_prefix(self, ctx):
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect()
            self._players[ctx.guild.id] = vc
            await ctx.send(f"Joined **{vc.channel.name}**")
        else:
            await ctx.send("You're not in a voice channel.")

    @commands.command(name="leavevc")
    async def leavevc_prefix(self, ctx):
        vc = ctx.guild.voice_client
        guild_id = ctx.guild.id
        if vc:
            self._get_queue(guild_id).clear()
            self._set_now_playing(guild_id, None)
            self._players.pop(guild_id, None)
            await vc.disconnect()
            await ctx.send("Left voice channel. Queue cleared.")
        else:
            await ctx.send("I'm not in a voice channel.")

    @commands.command(name="play")
    async def play_prefix(self, ctx, *, query: str):
        if not ctx.author.voice:
            await ctx.send("You're not in a voice channel.")
            return
        guild_id = ctx.guild.id
        vc = ctx.guild.voice_client
        if not vc or not vc.is_connected():
            vc = await ctx.author.voice.channel.connect()
            self._players[guild_id] = vc

        track = await self._extract_info(query)
        if not track:
            await ctx.send("Couldn't find anything for that query.")
            return

        if vc.is_playing() or self._get_now_playing(guild_id):
            self._get_queue(guild_id).append(track)
            await ctx.send(f"Added to queue (position {len(self._get_queue(guild_id))}): **{track['title']}**")
            return

        self._get_queue(guild_id).append(track)
        await self._play_next(guild_id, ctx)

    @commands.command(name="pause")
    async def pause_prefix(self, ctx):
        vc = ctx.guild.voice_client
        if vc and vc.is_playing():
            vc.pause()
            await ctx.send("Paused ⏸️")
        else:
            await ctx.send("Nothing is playing.")

    @commands.command(name="resume")
    async def resume_prefix(self, ctx):
        vc = ctx.guild.voice_client
        if vc and vc.is_paused():
            vc.resume()
            await ctx.send("Resumed ▶️")
        else:
            await ctx.send("Nothing is paused.")

    @commands.command(name="skip")
    async def skip_prefix(self, ctx):
        vc = ctx.guild.voice_client
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
            await ctx.send("Skipped ⏭️")
        else:
            await ctx.send("Nothing is playing.")

    @commands.command(name="stop")
    async def stop_prefix(self, ctx):
        vc = ctx.guild.voice_client
        guild_id = ctx.guild.id
        if vc:
            self._get_queue(guild_id).clear()
            self._set_now_playing(guild_id, None)
            vc.stop()
            await vc.disconnect()
            self._players.pop(guild_id, None)
            await ctx.send("Stopped and disconnected. Queue cleared.")
        else:
            await ctx.send("I'm not in a voice channel.")

    @commands.command(name="queue")
    async def queue_prefix(self, ctx):
        guild_id = ctx.guild.id
        now_playing = self._get_now_playing(guild_id)
        queue = self._get_queue(guild_id)

        lines = []
        if now_playing:
            lines.append(f"**Now Playing:** [{now_playing['title']}]({now_playing['webpage_url']})")
        if queue:
            lines.append("\n**Up Next:**")
            for i, track in enumerate(queue[:10], 1):
                lines.append(f"{i}. {track['title']}")
            if len(queue) > 10:
                lines.append(f"... and {len(queue) - 10} more")
        if not lines:
            lines.append("Queue is empty.")
        await ctx.send("\n".join(lines))

    @commands.command(name="nowplaying")
    async def nowplaying_prefix(self, ctx):
        guild_id = ctx.guild.id
        track = self._get_now_playing(guild_id)
        if not track:
            await ctx.send("Nothing is playing right now.")
            return
        await ctx.send(f"Now playing: **{track['title']}** ({track['webpage_url']})")


async def setup(bot):
    await bot.add_cog(Voice(bot))
