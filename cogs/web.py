import os
import urllib.parse

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


class Web(commands.Cog):
    """Web scraping helpers: Wikipedia search, Worldometer stats, Google Translate."""

    WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
    WORLDOMETER_URL = "https://worldometers.info/statistics/"

    def __init__(self, bot):
        self.bot = bot

    async def _session(self):
        async with aiohttp.ClientSession() as session:
            yield session

    # ------------------------------------------------------------------
    # API helpers
    # ------------------------------------------------------------------

    async def _fetch_wikipedia(self, query: str) -> dict | None:
        async with self._session() as session:
            params = {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "format": "json",
            }
            url = f"{self.WIKIPEDIA_API}?{urllib.parse.urlencode(params)}"
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                results = data.get("query", {}).get("search", [])
                if not results:
                    return None
                item = results[0]
                title = item.get("title", "")
                return {
                    "title": title,
                    "url": f"https://en.wikipedia.org/wiki/{title.lower().strip().replace(' ', '_')}",
                    "snippet": item.get("snippet", ""),
                    "pageid": item.get("pageid", ""),
                }

    async def _fetch_wikipedia_full(self, title: str) -> dict | None:
        async with self._session() as session:
            params = {
                "action": "query",
                "prop": "extracts",
                "exintro": True,
                "explaintext": True,
                "titles": title,
                "format": "json",
            }
            url = f"{self.WIKIPEDIA_API}?{urllib.parse.urlencode(params)}"
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                pages = data.get("query", {}).get("pages", {})
                if not pages:
                    return None
                page = next(iter(pages.values()))
                if not page:
                    return None
                extract = page.get("extract", "")
                return {
                    "title": title,
                    "url": f"https://en.wikipedia.org/wiki/{title.lower().strip().replace(' ', '_')}",
                    "snippet": extract[:500],
                    "pageid": page.get("pageid"),
                }

    async def _fetch_worldometer(self, country: str = "US") -> dict | None:
        import re

        async with self._session() as session:
            async with session.get(self.WORLDOMETER_URL + country) as resp:
                if resp.status != 200:
                    return None
                text = await resp.text()
                m = re.search(r"Population:\s*\d+(?:,\d+)*", text)
                if m:
                    return {"country": country, "population": int(m.group(0).replace(",", ""))}
                return {"country": country, "population": "N/A"}

    async def _fetch_translate(
        self, query: str, target: str = "en", source: str = "en"
    ) -> dict | None:
        api_key = os.environ.get("TRANSLATE_API_KEY", "")
        if not api_key:
            return None
        url = (
            f"https://translation.googleapis.com/language/translate/v2?"
            f"q={urllib.parse.quote(query)}&targetlang={target}&sourcelang={source}&key={api_key}"
        )
        async with self._session() as session:
            async with session.post(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                results = data.get("results", [])
                if results:
                    return {
                        "original": query,
                        "translated": results[0].get("translatedText", ""),
                        "target_lang": target,
                    }
                return {"original": query, "translated": "", "target_lang": target}

    # ------------------------------------------------------------------
    # Slash commands
    # ------------------------------------------------------------------

    @app_commands.command(name="wiki", description="Search Wikipedia")
    @app_commands.describe(query="Topic to search on Wikipedia")
    async def wiki_slash(self, interaction: discord.Interaction, query: str = ""):
        await interaction.response.defer(thinking=True)
        result = await self._fetch_wikipedia(query)
        if not result:
            await interaction.followup.send("No Wikipedia result found.", ephemeral=True)
            return
        embed = discord.Embed(title="🔍 Wikipedia Search", color=discord.Color.blue())
        embed.add_field(name="Query", value=query or "(empty)", inline=False)
        embed.add_field(name="Title", value=result["title"], inline=True)
        embed.add_field(name="URL", value=result["url"], inline=True)
        embed.add_field(name="Snippet", value=result["snippet"][:300], inline=True)
        embed.add_field(name="Page ID", value=str(result["pageid"]), inline=True)
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="wiki-info", description="Get full article content for a Wikipedia topic"
    )
    @app_commands.describe(title="Wikipedia article title")
    async def wiki_info_slash(self, interaction: discord.Interaction, title: str = ""):
        await interaction.response.defer(thinking=True)
        result = await self._fetch_wikipedia_full(title)
        if not result:
            await interaction.followup.send("Article not found.", ephemeral=True)
            return
        embed = discord.Embed(title=f"📖 {result['title']}", color=discord.Color.green())
        embed.set_image(url=result["url"])
        embed.add_field(name="Extract", value=result["snippet"], inline=True)
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="worldometer", description="Show current worldometer statistics"
    )
    @app_commands.describe(country="Country code (e.g. US, IN, BR)")
    async def worldometer_slash(
        self, interaction: discord.Interaction, country: str = "US"
    ):
        await interaction.response.defer(thinking=True)
        result = await self._fetch_worldometer(country)
        if not result:
            await interaction.followup.send(
                "Couldn't find data for that country.", ephemeral=True
            )
            return
        embed = discord.Embed(
            title=f"🌍 Worldometer: {result.get('country', country)}",
            color=discord.Color.orange(),
        )
        embed.add_field(name="Population", value=str(result.get("population", "N/A")), inline=True)
        if result.get("population") != "N/A":
            embed.add_field(
                name="Population (est.)", value=f"{result['population']:,}", inline=True
            )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="translate", description="Translate text using Google Translate"
    )
    @app_commands.describe(
        query="Text to translate",
        target="Target language code (e.g. en, es, fr)",
        source="Source language code (e.g. en, es, fr)",
    )
    async def translate_slash(
        self,
        interaction: discord.Interaction,
        query: str = "",
        target: str = "en",
        source: str = "en",
    ):
        await interaction.response.defer(thinking=True)
        result = await self._fetch_translate(query, target, source)
        if not result:
            await interaction.response.send_message(
                "Google Translate API key not configured. Set TRANSLATE_API_KEY in .env.",
                ephemeral=True,
            )
            return
        embed = discord.Embed(title="🔤 Translate", color=discord.Color.purple())
        embed.add_field(name="Original", value=result["original"], inline=False)
        embed.add_field(name="Target Language", value=result["target_lang"], inline=True)
        embed.add_field(name="Translation", value=result["translated"], inline=True)
        await interaction.followup.send(embed=embed)

    # ------------------------------------------------------------------
    # Prefix commands
    # ------------------------------------------------------------------

    @commands.command(name="wiki-search", aliases=["wiki"])
    async def wiki_prefix(self, ctx, *, query: str = ""):
        async with ctx.typing():
            result = await self._fetch_wikipedia(query)
        if not result:
            await ctx.send("No Wikipedia result found.")
            return
        embed = discord.Embed(title="🔍 Wikipedia Search", color=discord.Color.blue())
        embed.add_field(name="Query", value=query or "(empty)", inline=False)
        embed.add_field(name="Title", value=result["title"], inline=True)
        embed.add_field(name="URL", value=result["url"], inline=True)
        embed.add_field(name="Snippet", value=result["snippet"][:300], inline=True)
        embed.add_field(name="Page ID", value=str(result["pageid"]), inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="wiki-info")
    async def wiki_info_prefix(self, ctx, *, title: str = ""):
        async with ctx.typing():
            result = await self._fetch_wikipedia_full(title)
        if not result:
            await ctx.send("Article not found.")
            return
        embed = discord.Embed(title=f"📖 {result['title']}", color=discord.Color.green())
        embed.set_image(url=result["url"])
        embed.add_field(name="Extract", value=result["snippet"], inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="worldometer")
    async def worldometer_prefix(self, ctx, country: str = "US"):
        async with ctx.typing():
            result = await self._fetch_worldometer(country)
        if not result:
            await ctx.send("Couldn't find data for that country.")
            return
        embed = discord.Embed(
            title=f"🌍 Worldometer: {result.get('country', country)}",
            color=discord.Color.orange(),
        )
        embed.add_field(
            name="Population", value=str(result.get("population", "N/A")), inline=True
        )
        if result.get("population") != "N/A":
            embed.add_field(
                name="Population (est.)", value=f"{result['population']:,}", inline=True
            )
        await ctx.send(embed=embed)

    @commands.command(name="translate", aliases=["tr"])
    async def translate_prefix(
        self, ctx, query: str = "", target: str = "en", source: str = "en"
    ):
        async with ctx.typing():
            result = await self._fetch_translate(query, target, source)
        if not result:
            await ctx.send(
                "Google Translate API key not configured. Set TRANSLATE_API_KEY in .env."
            )
            return
        embed = discord.Embed(title="🔤 Translate", color=discord.Color.purple())
        embed.add_field(name="Original", value=result["original"], inline=False)
        embed.add_field(name="Target Language", value=result["target_lang"], inline=True)
        embed.add_field(name="Translation", value=result["translated"], inline=True)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Web(bot))
