import datetime
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


# Action metadata: (verb_phrase, color, aliases, waifu_pics_cat, nekos_best_cat)
RP_ACTIONS: dict[str, tuple[str, discord.Color, tuple[str, ...], Optional[str], Optional[str]]] = {
    "hug": ("hugs", discord.Color.pink(), ("ضم",), "hug", "hug"),
    "kiss": ("kisses", discord.Color.purple(), ("بوس", "smooch"), "kiss", "kiss"),
    "bite": ("bites", discord.Color.dark_gold(), ("عض",), "bite", "bite"),
    "nom": ("noms", discord.Color.teal(), ("eat", "عم", "اكل"), "nom", "nom"),
    "sleep": ("is sleeping zzz...", discord.Color.dark_grey(), (), None, "sleep"),
    "yawn": ("yawns...", discord.Color.gold(), (), None, "yawn"),
    "pat": ("pats", discord.Color.light_grey(), ("تربيت", "pat2", "ششش"), "pat", "pat"),
    "slap": ("slaps", discord.Color.red(), ("صفع",), "slap", "slap"),
    "poke": ("pokes", discord.Color.yellow(), ("هز",), "poke", "poke"),
    "wink": ("winks at", discord.Color.blue(), ("غمز", "wink2", "غمزة"), "wink", "wink"),
    "blush": ("blushes at", discord.Color.pink(), ("sss",), "blush", "blush"),
    "cuddle": ("cuddles", discord.Color.magenta(), ("nuzzle", "شبق"), "cuddle", "cuddle"),
    "highfive": ("high-fives", discord.Color.orange(), ("hi5", "احسنت"), "highfive", "highfive"),
    "neko": ("nya~", discord.Color.pink(), ("nyan", "مياو"), "neko", "neko"),
    "happy": ("is happy with", discord.Color.gold(), ("سعيد", "سعید"), "happy", "happy"),
    "awoo": ("awoos at", discord.Color.blue(), ("احو",), "awoo", None),
    "smug": ("smugs at", discord.Color.purple(), ("grin", "تكشير"), "smug", "smug"),
    "smile": ("smiles at", discord.Color.green(), ("ابتسم", "يبتسم", "ابتسام"), "smile", "smile"),
    "dance": ("dances with", discord.Color.magenta(), ("رقص",), "dance", "dance"),
    "bully": ("bullies", discord.Color.dark_red(), ("تنمر",), "bully", None),
    "cry": ("cries because of", discord.Color.blue(), ("بكاء", "يبكي"), "cry", "cry"),
    "cringe": ("cringes at", discord.Color.dark_grey(), ("cringy", "كرينج"), "cringe", "cringe"),
    "holdhand": ("holds hands with", discord.Color.pink(), ("handhold", "hands", "امسك يدي"), "handhold", "handhold"),
    "kicking": ("kicks", discord.Color.red(), ("gtfo", "اطلع", "برا"), "kick", "kick"),
    "glomp": ("glomps", discord.Color.orange(), ("supersad", "حزن"), "glomp", None),
    "lick": ("licks", discord.Color.teal(), ("slurp", "لعق"), "lick", None),
    "yeet": ("yeets", discord.Color.orange(), ("reee", "رييي"), "yeet", "yeet"),
    "kill": ("eliminates", discord.Color.dark_red(), ("قتل",), "kill", None),
}


class Roleplay(commands.Cog):
    """Roleplay and social GIF commands using nekos.best, waifu.pics, otakugifs, and purrbot fallbacks."""

    def __init__(self, bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def _fetch_gif(self, action: str) -> Optional[str]:
        meta = RP_ACTIONS.get(action)
        waifu_cat = meta[3] if meta else action
        nekos_cat = meta[4] if meta else action

        # 1. nekos.best v2
        if nekos_cat:
            try:
                async with self.session.get(f"https://nekos.best/api/v2/{nekos_cat}") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        results = data.get("results", [])
                        if results and results[0].get("url"):
                            return results[0]["url"]
            except Exception:
                pass

        # 2. waifu.pics SFW
        if waifu_cat:
            try:
                async with self.session.get(f"https://api.waifu.pics/sfw/{waifu_cat}") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("url"):
                            return data["url"]
            except Exception:
                pass

        # 3. otakugifs.xyz
        try:
            async with self.session.get(f"https://api.otakugifs.xyz/gif?reaction={action}") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("url"):
                        return data["url"]
        except Exception:
            pass

        # 4. purrbot.site v2
        try:
            async with self.session.get(f"https://api.purrbot.site/v2/img/sfw/{action}/gif") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("link"):
                        return data["link"]
        except Exception:
            pass

        return None

    async def _send_action(self, ctx: commands.Context, action: str, user: Optional[discord.Member] = None):
        if ctx.interaction:
            await ctx.defer()
        verb, color, *_ = RP_ACTIONS[action]
        author = ctx.author
        target = user or author
        gif_url = await self._fetch_gif(action)

        embed = discord.Embed(color=color)
        if action in ("sleep", "yawn"):
            title = f"{target.display_name} {verb}"
        elif action == "neko":
            title = f"{author.display_name}: {verb}"
        elif user is None:
            title = f"{author.display_name} {verb} themself"
        else:
            title = f"{author.display_name} {verb} {target.display_name}"
        embed.set_author(name=title)
        if gif_url:
            embed.set_image(url=gif_url)
        else:
            embed.description = f"Couldn't fetch a GIF for `{action}` right now. Try again later."
        now = datetime.datetime.now(datetime.timezone.utc)
        embed.set_footer(
            text=f"Catherine RP • {now.strftime('%Y-%m-%d %H:%M UTC')}",
            icon_url=author.display_avatar.url,
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="say", aliases=["repeat", "قل"], description="Repeat a message")
    @app_commands.describe(message="Text for Catherine to say")
    async def say(self, ctx: commands.Context, *, message: str):
        await ctx.send(message)

    @commands.command(name="Sayd", hidden=True)
    @commands.has_permissions(manage_messages=True)
    async def sayd(self, ctx: commands.Context, *, message: str):
        """Send a message and delete the trigger command."""
        await ctx.send(message)
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass

    @commands.hybrid_command(name="scream", description="Scream text in UPPERCASE")
    async def scream(self, ctx: commands.Context, *, content: str):
        await ctx.send(content.upper())

    @commands.hybrid_command(name="rp_list", description="List all available roleplay GIF commands")
    async def rp_list(self, ctx: commands.Context):
        names = ", ".join(f"`{k}`" for k in sorted(RP_ACTIONS.keys()))
        embed = discord.Embed(title="🎭 Roleplay Actions", description=names, color=discord.Color.pink())
        await ctx.send(embed=embed)

    @app_commands.command(name="rp", description="Perform a roleplay action with an anime GIF")
    @app_commands.describe(action="Action name (e.g. hug, kiss, pat, dance)", user="Target user (optional)")
    async def rp_slash(self, interaction: discord.Interaction, action: str, user: Optional[discord.Member] = None):
        act = action.lower().strip()
        if act not in RP_ACTIONS:
            await interaction.response.send_message(
                f"Unknown action `{action}`. Use `/rp_list` to see all available actions.",
                ephemeral=True,
            )
            return
        ctx = await self.bot.get_context(interaction)
        await self._send_action(ctx, act, user)

    @rp_slash.autocomplete("action")
    async def rp_action_autocomplete(self, interaction: discord.Interaction, current: str):
        cur = current.lower().strip()
        matches = [k for k in sorted(RP_ACTIONS.keys()) if cur in k][:25]
        return [app_commands.Choice(name=k, value=k) for k in matches]

    @staticmethod
    def _make_rp_command(action: str, verb: str, aliases: tuple[str, ...]):
        async def _cmd(self, ctx: commands.Context, user: Optional[discord.Member] = None):
            await self._send_action(ctx, action, user)

        _cmd.__name__ = f"rp_{action}"
        _cmd.__qualname__ = f"Roleplay.rp_{action}"
        # Register as prefix commands to stay well under Discord's 100 global slash command limit
        return commands.command(
            name=action,
            aliases=list(aliases),
            help=f"Roleplay: {verb}"[:100],
        )(_cmd)


for _act, (_verb, _col, _aliases, *_rest) in RP_ACTIONS.items():
    _rp_cmd = Roleplay._make_rp_command(_act, _verb, _aliases)
    setattr(Roleplay, f"rp_{_act}", _rp_cmd)
    Roleplay.__cog_commands__ = (*Roleplay.__cog_commands__, _rp_cmd)


async def setup(bot):
    await bot.add_cog(Roleplay(bot))
