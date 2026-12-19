import html
import re
import urllib.parse
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from config import EXCHANGERATE_API_KEY, TRANSLATE_API_KEY, WOLFRAM_APP_ID


class Web(commands.Cog):
    """Web & info APIs: Wikipedia, Worldometer/population, COVID-19 stats, Translate (+ flag reaction), Currency, Spelling, WolframAlpha, CERN News."""

    WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
    HEADERS = {"User-Agent": "CatherineDiscordBot/2.0 (discord.py)"}

    def __init__(self, bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(
            headers=self.HEADERS,
            timeout=aiohttp.ClientTimeout(total=12),
        )

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    @staticmethod
    def _strip_html(text: str) -> str:
        return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()

    # ------------------------------------------------------------------
    # API helpers
    # ------------------------------------------------------------------

    async def _wiki_search(self, query: str) -> Optional[dict]:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": 3,
            "format": "json",
        }
        try:
            async with self.session.get(self.WIKIPEDIA_API, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except Exception:
            return None

        results = data.get("query", {}).get("search", [])
        if not results:
            return None
        item = results[0]
        title = item.get("title", "")
        slug = urllib.parse.quote(title.replace(" ", "_"))
        return {
            "title": title,
            "url": f"https://en.wikipedia.org/wiki/{slug}",
            "snippet": self._strip_html(item.get("snippet", "")),
            "pageid": item.get("pageid", ""),
            "related": [r.get("title", "") for r in results[1:] if r.get("title")],
        }

    async def _wiki_info(self, title: str) -> Optional[dict]:
        params = {
            "action": "query",
            "prop": "extracts|pageimages",
            "exintro": "1",
            "explaintext": "1",
            "pithumbsize": "600",
            "redirects": "1",
            "titles": title,
            "format": "json",
        }
        try:
            async with self.session.get(self.WIKIPEDIA_API, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except Exception:
            return None

        pages = data.get("query", {}).get("pages", {})
        if not pages:
            return None
        page = next(iter(pages.values()))
        if not page or "missing" in page:
            return None
        resolved_title = page.get("title", title)
        slug = urllib.parse.quote(resolved_title.replace(" ", "_"))
        return {
            "title": resolved_title,
            "url": f"https://en.wikipedia.org/wiki/{slug}",
            "extract": (page.get("extract") or "No summary available.")[:1500],
            "thumbnail": (page.get("thumbnail") or {}).get("source"),
            "pageid": page.get("pageid"),
        }

    async def _translate_text(self, text: str, target: str = "en", source: str = "auto") -> Optional[dict]:
        # 1. Google Translate v2 API when TRANSLATE_API_KEY is configured
        if TRANSLATE_API_KEY:
            params = {"key": TRANSLATE_API_KEY, "q": text, "target": target}
            if source and source.lower() != "auto":
                params["source"] = source
            try:
                async with self.session.post(
                    "https://translation.googleapis.com/language/translate/v2",
                    params=params,
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        translations = data.get("data", {}).get("translations", [])
                        if translations:
                            tr = translations[0]
                            return {
                                "original": text,
                                "translated": html.unescape(tr.get("translatedText", "")),
                                "source": tr.get("detectedSourceLanguage", source),
                                "target": target,
                                "provider": "Google Translate API",
                            }
            except Exception:
                pass

        # 2. Free fallback: MyMemory API (works without API key)
        src_code = source if source and source.lower() != "auto" else "autodetect"
        params = {"q": text[:500], "langpair": f"{src_code}|{target}"}
        try:
            async with self.session.get("https://api.mymemory.translated.net/get", params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = data.get("responseData", {}).get("translatedText")
                    if translated:
                        return {
                            "original": text,
                            "translated": html.unescape(translated),
                            "source": src_code,
                            "target": target,
                            "provider": "MyMemory (free fallback)",
                        }
        except Exception:
            pass
        return None

    async def _fetch_country_stats(self, country: str) -> Optional[dict]:
        # Try ISO code first (2-3 letters), else search by name via RestCountries v3.1
        c = country.strip()
        if re.fullmatch(r"[A-Za-z]{2,3}", c):
            url = f"https://restcountries.com/v3.1/alpha/{urllib.parse.quote(c)}"
        else:
            url = f"https://restcountries.com/v3.1/name/{urllib.parse.quote(c)}"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                if isinstance(data, list) and data:
                    return data[0]
        except Exception:
            return None
        return None

    async def _fetch_covid(self, country: Optional[str] = None) -> Optional[dict]:
        url = (
            "https://disease.sh/v3/covid-19/all"
            if not country
            else f"https://disease.sh/v3/covid-19/countries/{urllib.parse.quote(country.strip())}"
        )
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    return None
                return await resp.json()
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Wikipedia commands
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="wiki", aliases=["wiki-search", "ويكي"], description="Search Wikipedia")
    @app_commands.describe(query="Topic to search on Wikipedia")
    async def wiki(self, ctx: commands.Context, *, query: str):
        if ctx.interaction:
            await ctx.defer()
        result = await self._wiki_search(query)
        if not result:
            await ctx.send("No Wikipedia results found.")
            return
        embed = discord.Embed(
            title=f"🔍 {result['title']}",
            url=result["url"],
            description=result["snippet"] or "No snippet available.",
            color=discord.Color.blue(),
        )
        if result["related"]:
            embed.add_field(name="Related", value=", ".join(result["related"]), inline=False)
        embed.set_footer(text=f"Wikipedia • Page ID: {result['pageid']}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="wiki-info", aliases=["wikiinfo"], description="Get summary and thumbnail for a Wikipedia article")
    @app_commands.describe(title="Wikipedia article title")
    async def wiki_info(self, ctx: commands.Context, *, title: str):
        if ctx.interaction:
            await ctx.defer()
        result = await self._wiki_info(title)
        if not result:
            await ctx.send("Wikipedia article not found.")
            return
        embed = discord.Embed(
            title=f"📖 {result['title']}",
            url=result["url"],
            description=result["extract"],
            color=discord.Color.green(),
        )
        if result["thumbnail"]:
            embed.set_thumbnail(url=result["thumbnail"])
        embed.set_footer(text=f"Wikipedia • Page ID: {result['pageid']}")
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # Worldometer / Population / COVID-19 (proper JSON APIs)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="worldometer", aliases=["country"], description="Show country population and demographic stats")
    @app_commands.describe(country="Country name or ISO code (e.g. US, JP, Egypt)")
    async def worldometer(self, ctx: commands.Context, *, country: str = "US"):
        if ctx.interaction:
            await ctx.defer()
        info = await self._fetch_country_stats(country)
        if not info:
            await ctx.send(f"Couldn't find stats for `{country}`.")
            return
        name = info.get("name", {}).get("common", country)
        pop = info.get("population")
        area = info.get("area")
        region = info.get("region", "N/A")
        capital = ", ".join(info.get("capital", [])) or "N/A"
        slug = name.lower().replace(" ", "-")
        embed = discord.Embed(
            title=f"🌍 {name}",
            url=f"https://www.worldometers.info/world-population/{urllib.parse.quote(slug)}-population/",
            color=discord.Color.orange(),
        )
        if pop is not None:
            embed.add_field(name="Population", value=f"{pop:,}", inline=True)
        if area is not None:
            embed.add_field(name="Area", value=f"{area:,.0f} km²", inline=True)
            if pop:
                embed.add_field(name="Density", value=f"{pop / area:,.1f} / km²", inline=True)
        embed.add_field(name="Capital", value=capital, inline=True)
        embed.add_field(name="Region", value=region, inline=True)
        flag = (info.get("flags") or {}).get("png")
        if flag:
            embed.set_thumbnail(url=flag)
        embed.set_footer(text="Data via REST Countries API • Link to Worldometer")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="population", aliases=["pop"], description="Show global world population estimate")
    async def population(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        data = await self._fetch_covid(None)
        pop = data.get("population") if data else None
        embed = discord.Embed(
            title="🌍 World Population",
            url="https://www.worldometers.info/world-population/",
            color=discord.Color.green(),
        )
        if pop:
            embed.add_field(name="Estimated Total", value=f"**{pop:,}**", inline=False)
        else:
            embed.description = "Live world population API unavailable. Click the title to view Worldometer."
        embed.set_footer(text="Powered by disease.sh / Worldometer")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="corona", aliases=["covid"], description="Show global or country COVID-19 statistics")
    @app_commands.describe(country="Country name or leave empty for global stats")
    async def corona(self, ctx: commands.Context, *, country: Optional[str] = None):
        if ctx.interaction:
            await ctx.defer()
        data = await self._fetch_covid(country)
        if not data:
            await ctx.send("Couldn't fetch COVID-19 data right now.")
            return
        title = f"🦠 COVID-19 Stats: {data.get('country', country)}" if country else "🦠 COVID-19 Global Stats"
        embed = discord.Embed(title=title, color=discord.Color.green())
        embed.add_field(name="Cases", value=f"{data.get('cases', 0):,}", inline=True)
        embed.add_field(name="Recovered", value=f"{data.get('recovered', 0):,}", inline=True)
        embed.add_field(name="Deaths", value=f"{data.get('deaths', 0):,}", inline=True)
        embed.add_field(name="Active", value=f"{data.get('active', 0):,}", inline=True)
        if data.get("population"):
            embed.add_field(name="Population", value=f"{data['population']:,}", inline=True)
        flag = (data.get("countryInfo") or {}).get("flag")
        if flag:
            embed.set_thumbnail(url=flag)
        embed.set_footer(text="Powered by disease.sh (Worldometer data)")
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # Translate (+ 🏳️ flag reaction auto-translate)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="translate", aliases=["tr", "tran", "ترجم"], description="Translate text (Google API or free MyMemory fallback)")
    @app_commands.describe(target="Target language code (e.g. en, ar, ja, fr)", text="Text to translate", source="Source language code (default: auto)")
    async def translate(self, ctx: commands.Context, target: str, *, text: str, source: str = "auto"):
        if ctx.interaction:
            await ctx.defer()
        result = await self._translate_text(text, target=target, source=source)
        if not result:
            await ctx.send("Translation failed. Check your language code or try again later.")
            return
        embed = discord.Embed(title="🔤 Translation", color=discord.Color.purple())
        embed.add_field(name=f"Original ({result['source']})", value=result["original"][:1024], inline=False)
        embed.add_field(name=f"Translated ({result['target']})", value=result["translated"][:1024], inline=False)
        embed.set_footer(text=result["provider"])
        await ctx.send(embed=embed)

    @commands.Cog.listener()
    async def on_reaction_add(self, reaction: discord.Reaction, user: discord.User):
        if user.bot or str(reaction.emoji) != "🏳️":
            return
        content = reaction.message.content.strip()
        if not content:
            return
        result = await self._translate_text(content, target="en", source="auto")
        if not result:
            return
        embed = discord.Embed(
            title="🏳️ Quick Translation (→ EN)",
            description=result["translated"][:4000],
            color=getattr(user, "color", discord.Color.blue()),
        )
        embed.set_footer(
            text=f"{reaction.message.author.display_name} • {result['provider']}",
            icon_url=reaction.message.author.display_avatar.url,
        )
        try:
            await reaction.message.channel.send(embed=embed)
        except discord.HTTPException:
            pass

    # ------------------------------------------------------------------
    # Currency conversion (ExchangeRate-API v6 w/ free open.er-api fallback)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="currency", aliases=["cur", "convert_currency"], description="Convert currency (e.g. /currency 100 USD JPY)")
    @app_commands.describe(amount="Amount to convert", from_currency="Base currency code (e.g. USD)", to_currency="Target currency code (e.g. JPY, AED, EUR)")
    async def currency(self, ctx: commands.Context, amount: float, from_currency: str, to_currency: Optional[str] = None):
        if ctx.interaction:
            await ctx.defer()
        base = from_currency.upper().strip()
        if EXCHANGERATE_API_KEY:
            url = f"https://v6.exchangerate-api.com/v6/{EXCHANGERATE_API_KEY}/latest/{urllib.parse.quote(base)}"
            provider = "ExchangeRate-API v6"
        else:
            url = f"https://open.er-api.com/v6/latest/{urllib.parse.quote(base)}"
            provider = "open.er-api.com (free)"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send(f"Couldn't fetch rates for `{base}`.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("Currency API request failed.")
            return

        rates = data.get("conversion_rates") or data.get("rates") or {}
        if not rates:
            await ctx.send(f"Invalid currency code `{base}`.")
            return
        embed = discord.Embed(title=f"💱 Currency Conversion ({amount:g} {base})", color=discord.Color.gold())
        if to_currency:
            tgt = to_currency.upper().strip()
            rate = rates.get(tgt)
            if rate is None:
                await ctx.send(f"Unknown target currency `{tgt}`.")
                return
            embed.add_field(name=tgt, value=f"**{amount * rate:,.4f} {tgt}** (rate: {rate:g})", inline=False)
        else:
            for tgt in ("USD", "EUR", "GBP", "AED", "JPY"):
                if tgt in rates and tgt != base:
                    embed.add_field(name=tgt, value=f"{amount * rates[tgt]:,.2f}", inline=True)
        embed.set_footer(text=provider)
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # Spelling check (LanguageTool free public API)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="spelling", aliases=["spellcheck"], description="Check spelling and grammar using LanguageTool")
    @app_commands.describe(text="Text to check", lang="Language code (default: en-US)")
    async def spelling(self, ctx: commands.Context, *, text: str, lang: str = "en-US"):
        if ctx.interaction:
            await ctx.defer()
        try:
            async with self.session.post(
                "https://api.languagetool.org/v2/check",
                data={"text": text, "language": lang},
            ) as resp:
                if resp.status != 200:
                    await ctx.send("Spellcheck API returned an error.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("Spellcheck request failed.")
            return

        matches = data.get("matches", [])
        if not matches:
            await ctx.send("✅ No spelling or grammar issues found!")
            return
        embed = discord.Embed(title="📝 Spelling & Grammar Check", color=discord.Color.teal())
        for m in matches[:8]:
            repls = ", ".join(r.get("value", "") for r in m.get("replacements", [])[:4]) or "—"
            ctx_text = m.get("context", {}).get("text", "")
            embed.add_field(
                name=m.get("message", "Issue")[:256],
                value=f"Context: `{ctx_text[:120]}`\nSuggestions: **{repls}**",
                inline=False,
            )
        embed.set_footer(text="Powered by LanguageTool API")
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # WolframAlpha Short Answers API
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="wolfram", aliases=["wa", "maths", "ولفرام"], description="Query WolframAlpha (requires WOLFRAM_APP_ID in .env)")
    @app_commands.describe(query="Question or math expression")
    async def wolfram(self, ctx: commands.Context, *, query: str):
        if not WOLFRAM_APP_ID:
            await ctx.send("WolframAlpha is not configured. Set `WOLFRAM_APP_ID` in `.env`.")
            return
        if ctx.interaction:
            await ctx.defer()
        params = {"appid": WOLFRAM_APP_ID, "i": query}
        try:
            async with self.session.get("https://api.wolframalpha.com/v1/result", params=params) as resp:
                body = await resp.text()
                if resp.status != 200:
                    await ctx.send(f"WolframAlpha couldn't answer that: `{body[:200]}`")
                    return
        except Exception:
            await ctx.send("WolframAlpha request failed.")
            return
        embed = discord.Embed(title="🧮 WolframAlpha", color=discord.Color.red())
        embed.add_field(name="Query", value=query[:1024], inline=False)
        embed.add_field(name="Answer", value=body[:1024], inline=False)
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # CERN News (using CERN CDS/home RSS feed — clean XML, no brittle HTML!)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="cernnews", aliases=["cern", "المنظمة", "سيرن"], description="Latest news from CERN")
    @app_commands.describe(count="Number of headlines (1-5)")
    async def cernnews(self, ctx: commands.Context, count: int = 3):
        import xml.etree.ElementTree as ET

        count = max(1, min(5, count))
        if ctx.interaction:
            await ctx.defer()
        try:
            async with self.session.get("https://home.cern/api/news/news/feed.rss") as resp:
                if resp.status != 200:
                    await ctx.send("Couldn't reach the CERN news feed right now.")
                    return
                xml_text = await resp.text()
            root = ET.fromstring(xml_text)
        except Exception:
            await ctx.send("Failed to parse CERN news feed.")
            return

        items = root.findall(".//item")[:count]
        if not items:
            await ctx.send("No CERN news items found.")
            return
        embed = discord.Embed(title="⚛️ Latest CERN News", url="https://home.cern/news", color=discord.Color.dark_blue())
        for item in items:
            title = (item.findtext("title") or "Untitled").strip()
            link = (item.findtext("link") or "").strip()
            desc = self._strip_html(item.findtext("description") or "")[:250]
            pub = (item.findtext("pubDate") or "").strip()
            embed.add_field(
                name=title[:256],
                value=f"{desc}\n[Read more]({link}) • {pub}" if link else desc,
                inline=False,
            )
        embed.set_footer(text="Source: home.cern RSS feed")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Web(bot))
