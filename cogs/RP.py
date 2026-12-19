import random
import datetime
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


class Roleplay(commands.Cog):
    """Social and roleplay commands with fresh anime GIFs from gifukai, nekos.best, otakugifs + purrbot."""

    # gifukai actions map directly to command names (except nom → eat)
    _gifukai_map = {
        "hug": "hug",
        "kiss": "kiss",
        "bite": "bite",
        "nom": "eat",
        "sleep": "sleep",
        "yawn": "yawn",
        "pat": "pat",
        "slap": "slap",
        "poke": "poke",
        "wink": "wink",
        "blush": "blush",
        "cuddle": "cuddle",
        "highfive": "highfive",
    }

    # nekos.best categories (GIF-enabled ones only)
    _nekos_categories = {
        "hug", "kiss", "bite", "sleep", "pat", "slap", "poke",
        "wink", "blush", "cuddle", "highfive", "cry",
    }

    # otakugifs.xyz reaction names (matches command names directly; no highfive)
    _otakugifs_reactions = {
        "hug", "kiss", "bite", "nom", "sleep", "yawn", "pat",
        "slap", "poke", "wink", "blush", "cuddle",
    }

    # purrbot.site v2 SFW gif categories (matches command names directly)
    _purrbot_reactions = {
        "hug", "kiss", "bite", "pat", "poke", "slap",
        "blush", "cuddle", "cry",
    }

    def __init__(self, bot):
        self.bot = bot
        self.session = aiohttp.ClientSession()

    def cog_unload(self):
        self.bot.loop.create_task(self.session.close())

    async def _fetch_gif(self, action: str) -> str:
        """Fetch a fresh GIF URL for the given action.

        Tries gifukai-api first, then nekos.best v2, otakugifs.xyz,
        and purrbot.site v2 as fallbacks.
        Returns the direct GIF URL, or None if all sources fail.
        """
        # Primary: gifukai-api
        gifukai_action = self._gifukai_map.get(action, action)
        gifukai_url = f"https://api.gifukai.com/v1/{gifukai_action}"
        try:
            async with self.session.get(gifukai_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("url"):
                        return data["url"]
        except Exception:
            pass

        # Fallback 1: nekos.best v2
        if action in self._nekos_categories:
            nekos_url = f"https://nekos.best/api/v2/{action}"
            try:
                async with self.session.get(nekos_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        results = data.get("results", [])
                        if results and results[0].get("url"):
                            return results[0]["url"]
            except Exception:
                pass

        # Fallback 2: otakugifs.xyz
        if action in self._otakugifs_reactions:
            otaku_url = f"https://api.otakugifs.xyz/gif?reaction={action}"
            try:
                async with self.session.get(otaku_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("url"):
                            return data["url"]
            except Exception:
                pass

        # Fallback 3: purrbot.site v2
        if action in self._purrbot_reactions:
            purrbot_url = f"https://api.purrbot.site/v2/img/sfw/{action}/gif"
            try:
                async with self.session.get(purrbot_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("link"):
                            return data["link"]
            except Exception:
                pass

        return None

    def _color(self, action: str) -> discord.Color:
        colors = {
            "hug": discord.Color.pink(), "kiss": discord.Color.purple(),
            "bite": discord.Color.dark_gold(), "nom": discord.Color.teal(),
            "sleep": discord.Color.dark_grey(), "yawn": discord.Color.gold(),
            "pat": discord.Color.light_grey(), "slap": discord.Color.red(),
            "poke": discord.Color.yellow(), "wink": discord.Color.blue(),
            "blush": discord.Color.pink(), "cuddle": discord.Color.magenta(),
            "highfive": discord.Color.orange(),
        }
        return colors.get(action, discord.Color.default())

    async def _handle_action(self, source, action: str, user: discord.Member = None):
        if hasattr(source, 'user'):
            author = source.user
            ctx = None
            resp = source.response
            is_slash = True
        else:
            author = source.author
            ctx = source
            resp = None
            is_slash = False
        target = user or author
        gif_url = await self._fetch_gif(action)
        color = self._color(action)
        embed = discord.Embed(color=color)
        if gif_url:
            embed.set_image(url=gif_url)
        else:
            embed.description = f"Couldn't fetch a GIF for `{action}` right now. Try again later."
        if action == "sleep":
            embed.set_author(name=f"{target.display_name} is now sleeping zzz...")
        else:
            embed.set_author(name=f"{author.display_name} {action}s {target.display_name}")
        now = datetime.datetime.now(datetime.timezone.utc)
        embed.set_footer(
            text=f"SoulWorker Bot • {now.strftime('%Y-%m-%d  %H:%M UTC')}",
            icon_url=author.display_avatar.url,
        )
        if is_slash:
            await resp.send_message(embed=embed)
        else:
            await ctx.send(embed=embed)

    @commands.command(name="say")
    async def say_prefix(ctx, *, message: str):
        """I will repeat whatever you say~."""
        await ctx.send(message)

    @commands.command(name="Sayd", hidden=True)
    async def sayd_prefix(ctx, *, message: str):
        """Say whatever you want but hide this command from the public~"""
        await ctx.send(message)
        await ctx.message.delete()

    @app_commands.command(name="hug", description="Give a virtual hug")
    @app_commands.describe(user="User to hug")
    async def hug_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "hug", user)

    @app_commands.command(name="kiss", description="Send a virtual kiss")
    @app_commands.describe(user="User to kiss")
    async def kiss_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "kiss", user)

    @app_commands.command(name="bite", description="Playful bite")
    @app_commands.describe(user="User to bite")
    async def bite_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "bite", user)

    @app_commands.command(name="nom", description="Noms the user")
    @app_commands.describe(user="User to nom")
    async def nom_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "nom", user)

    @app_commands.command(name="sleep", description="Sleepy time")
    @app_commands.describe(user="User who is sleepy")
    async def sleep_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "sleep", user)

    @app_commands.command(name="yawn", description="Yawn animation")
    async def yawn_slash(self, interaction: discord.Interaction):
        await self._handle_action(interaction, "yawn", None)

    @app_commands.command(name="pat", description="Pat someone's head")
    @app_commands.describe(user="User to pat")
    async def pat_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "pat", user)

    @app_commands.command(name="slap", description="Slap someone")
    @app_commands.describe(user="User to slap")
    async def slap_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "slap", user)

    @app_commands.command(name="poke", description="Poke someone")
    @app_commands.describe(user="User to poke")
    async def poke_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "poke", user)

    @app_commands.command(name="wink", description="Wink at someone")
    @app_commands.describe(user="User to wink at")
    async def wink_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "wink", user)

    @app_commands.command(name="blush", description="Blush")
    @app_commands.describe(user="User to blush at")
    async def blush_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "blush", user)

    @app_commands.command(name="cuddle", description="Cuddle with someone")
    @app_commands.describe(user="User to cuddle")
    async def cuddle_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "cuddle", user)

    @app_commands.command(name="highfive", description="High five someone")
    @app_commands.describe(user="User to high five")
    async def highfive_slash(self, interaction: discord.Interaction, user: discord.Member = None):
        await self._handle_action(interaction, "highfive", user)

    @commands.command(name="hug")
    async def hug_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "hug", user)

    @commands.command(name="kiss")
    async def kiss_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "kiss", user)

    @commands.command(name="bite")
    async def bite_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "bite", user)

    @commands.command(name="nom")
    async def nom_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "nom", user)

    @commands.command(name="sleep")
    async def sleep_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "sleep", user)

    @commands.command(name="yawn")
    async def yawn_prefix(self, ctx):
        await self._handle_action(ctx, "yawn", None)

    @commands.command(name="pat")
    async def pat_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "pat", user)

    @commands.command(name="slap")
    async def slap_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "slap", user)

    @commands.command(name="poke")
    async def poke_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "poke", user)

    @commands.command(name="wink")
    async def wink_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "wink", user)

    @commands.command(name="blush")
    async def blush_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "blush", user)

    @commands.command(name="cuddle")
    async def cuddle_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "cuddle", user)

    @commands.command(name="highfive")
    async def highfive_prefix(self, ctx, user: discord.Member = None):
        await self._handle_action(ctx, "highfive", user)


async def setup(bot):
    await bot.add_cog(Roleplay(bot))
