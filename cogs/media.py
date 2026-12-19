import urllib.parse
from typing import Literal, Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


class Media(commands.Cog):
    """Media & fun APIs: cat/dog images, animal facts, memes, number facts, anime lookup, wasted overlay, and quotes."""

    CAT_API = "https://api.thecatapi.com/v1/images/search"
    DOG_API = "https://dog.ceo/api/breeds/image/random"
    ANIMALS = ("dog", "cat", "panda", "fox", "bird", "koala", "kangaroo", "red_panda", "raccoon")

    def __init__(self, bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def _fetch_cat_dog(self, is_cat: bool = True) -> str:
        url = self.CAT_API if is_cat else self.DOG_API
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if is_cat and isinstance(data, list) and data:
                        return data[0].get("url", "https://cataas.com/cat")
                    if not is_cat:
                        return data.get("message", "https://dog.ceo/img/dog-api-logo.svg")
        except Exception:
            pass
        return "https://cataas.com/cat" if is_cat else "https://dog.ceo/img/dog-api-logo.svg"

    @commands.hybrid_command(name="cat", aliases=["meow", "kitty"], description="Get a random cat picture")
    async def cat(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        img_url = await self._fetch_cat_dog(is_cat=True)
        embed = discord.Embed(title="🐱 Random Cat", color=discord.Color.orange())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by The Cat API")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="dog", aliases=["woof", "puppy"], description="Get a random dog picture")
    async def dog(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        img_url = await self._fetch_cat_dog(is_cat=False)
        embed = discord.Embed(title="🐶 Random Dog", color=discord.Color.dark_gold())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by Dog CEO API")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="animal", aliases=["animalfact", "afact", "حیوانات"], description="Get a fun animal fact and picture")
    @app_commands.describe(animal="Animal name (dog, cat, panda, fox, bird, koala, kangaroo, red_panda, raccoon)")
    async def animal(self, ctx: commands.Context, animal: str = "fox"):
        name = animal.lower().strip().replace(" ", "_")
        if name not in self.ANIMALS:
            await ctx.send(f"Choose one of: {', '.join(f'`{a}`' for a in self.ANIMALS)}")
            return
        if ctx.interaction:
            await ctx.defer()
        try:
            async with self.session.get(f"https://some-random-api.com/animal/{name}") as resp:
                if resp.status != 200:
                    await ctx.send("Couldn't reach the animal API right now.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("Animal API request failed.")
            return
        embed = discord.Embed(
            title=f"🐾 {name.replace('_', ' ').title()} Fact",
            description=data.get("fact", "No fact available."),
            color=discord.Color.teal(),
        )
        if data.get("image"):
            embed.set_image(url=data["image"])
        embed.set_footer(text="Powered by some-random-api.com")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="meme", aliases=["میم"], description="Get a random meme from Reddit")
    @app_commands.describe(subreddit="Optional subreddit name")
    async def meme(self, ctx: commands.Context, subreddit: Optional[str] = None):
        if ctx.interaction:
            await ctx.defer()
        url = f"https://meme-api.com/gimme/{urllib.parse.quote(subreddit)}" if subreddit else "https://meme-api.com/gimme"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send("Couldn't fetch a meme right now.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("Meme API request failed.")
            return
        if data.get("nsfw") and not getattr(ctx.channel, "is_nsfw", lambda: False)():
            await ctx.send("Skipped an NSFW meme in a non-NSFW channel. Try again!")
            return
        embed = discord.Embed(title=data.get("title", "Meme")[:256], url=data.get("postLink"), color=discord.Color.random())
        if data.get("url"):
            embed.set_image(url=data["url"])
        embed.set_footer(text=f"r/{data.get('subreddit', 'memes')} • 👍 {data.get('ups', 0)}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="facts", aliases=["numbersfact"], description="Get a trivia/math/date/year fact about a number")
    @app_commands.describe(number="Number or 'random'", category="Fact type")
    async def facts(
        self,
        ctx: commands.Context,
        number: str = "random",
        category: Literal["trivia", "math", "date", "year"] = "trivia",
    ):
        if ctx.interaction:
            await ctx.defer()
        url = f"http://numbersapi.com/{urllib.parse.quote(number)}/{category}"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send("Numbers API returned an error.")
                    return
                text = await resp.text()
        except Exception:
            await ctx.send("Numbers API request failed.")
            return
        embed = discord.Embed(
            title=f"🔢 {category.title()} Fact",
            description=text[:4000],
            color=discord.Color.blue(),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="anime", aliases=["انيمي", "انیمه"], description="Search anime info via Jikan (MyAnimeList)")
    @app_commands.describe(query="Anime title to search")
    async def anime(self, ctx: commands.Context, *, query: str):
        if ctx.interaction:
            await ctx.defer()
        try:
            async with self.session.get("https://api.jikan.moe/v4/anime", params={"q": query, "limit": 1}) as resp:
                if resp.status != 200:
                    await ctx.send("Jikan API returned an error.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("Anime search failed.")
            return
        items = data.get("data", [])
        if not items:
            await ctx.send(f"No anime found for `{query}`.")
            return
        a = items[0]
        synopsis = (a.get("synopsis") or "No synopsis available.")[:800]
        embed = discord.Embed(
            title=a.get("title", query)[:256],
            url=a.get("url"),
            description=synopsis,
            color=discord.Color.purple(),
        )
        img = ((a.get("images") or {}).get("jpg") or {}).get("image_url")
        if img:
            embed.set_thumbnail(url=img)
        embed.add_field(name="Score", value=str(a.get("score") or "N/A"), inline=True)
        embed.add_field(name="Episodes", value=str(a.get("episodes") or "N/A"), inline=True)
        embed.add_field(name="Status", value=str(a.get("status") or "N/A"), inline=True)
        embed.set_footer(text="Powered by Jikan / MyAnimeList API")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="wasted", aliases=["انتهی", "بوري"], description="Apply a GTA Wasted overlay to a user's avatar")
    @app_commands.describe(user="Target user (defaults to you)")
    async def wasted(self, ctx: commands.Context, user: Optional[discord.Member] = None):
        if ctx.interaction:
            await ctx.defer()
        target = user or ctx.author
        avatar_url = target.display_avatar.replace(format="png", size=512).url
        url = f"https://some-random-api.com/canvas/overlay/wasted?avatar={urllib.parse.quote(avatar_url, safe='')}"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send("Couldn't generate wasted image right now.")
                    return
                import io
                data = io.BytesIO(await resp.read())
                await ctx.send(file=discord.File(data, filename="wasted.png"))
        except Exception:
            await ctx.send("Image overlay API failed.")

    @commands.hybrid_command(name="inspire", aliases=["quote_api", "الهام"], description="Get an inspirational quote")
    async def inspire(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        try:
            async with self.session.get("https://zenquotes.io/api/random") as resp:
                if resp.status != 200:
                    await ctx.send("Couldn't fetch a quote right now.")
                    return
                data = await resp.json()
                q = f"*{data[0]['q']}*\n— **{data[0]['a']}**"
        except Exception:
            await ctx.send("Quote API request failed.")
            return
        await ctx.send(embed=discord.Embed(title="✨ Inspiration", description=q, color=discord.Color.teal()))


async def setup(bot):
    await bot.add_cog(Media(bot))
