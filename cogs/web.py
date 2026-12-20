import html
import re
import urllib.parse
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from config import EXCHANGERATE_API_KEY, LIBRETRANSLATE_API_KEY, LIBRETRANSLATE_URL, TRANSLATE_API_KEY, WOLFRAM_APP_ID


class Web(commands.Cog):
    """Web & info APIs: Wikipedia, World Population, Translate (+ flag reaction), Currency, Spelling, WolframAlpha."""

    WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
    HEADERS = {
        "User-Agent": "CatherineBot/2.0 (https://github.com/KuroAmd/catherine; discord.py)",
        "Accept-Encoding": "gzip, deflate",
    }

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

    async def _translate_libretranslate(self, text: str, target: str = "en", source: str = "auto") -> Optional[dict]:
        """Translate via LibreTranslate. The default libretranslate.de instance needs no API key."""
        url = LIBRETRANSLATE_URL.rstrip("/")
        if not url:
            return None
        payload = {"q": text, "target": target}
        if source and source.lower() != "auto":
            payload["source"] = source
        if LIBRETRANSLATE_API_KEY:
            payload["api_key"] = LIBRETRANSLATE_API_KEY
        try:
            async with self.session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                translated = data.get("translatedText")
                if translated:
                    detected = data.get("detectedSourceLanguage", source if source and source.lower() != "auto" else "auto")
                    return {
                        "original": text,
                        "translated": html.unescape(translated),
                        "source": detected,
                        "target": target,
                        "provider": "LibreTranslate",
                    }
        except Exception:
            pass
        return None

    async def _translate_text(self, text: str, target: str = "en", source: str = "auto") -> Optional[dict]:
        # Try LibreTranslate first (free; no key needed for public instances like libretranslate.de)
        result = await self._translate_libretranslate(text, target=target, source=source)
        if result:
            return result

        # Fallback: MyMemory (free, no key required)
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
    # World Population (disease.sh live JSON API)
    # ------------------------------------------------------------------

    @commands.hybrid_command(name="population", aliases=["pop", "worldometer"], description="Show global world population estimate")
    async def population(self, ctx: commands.Context):
        if ctx.interaction:
            await ctx.defer()
        pop = None
        try:
            async with self.session.get("https://disease.sh/v3/covid-19/all") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    pop = data.get("population")
        except Exception:
            pass
        embed = discord.Embed(
            title="🌍 World Population",
            url="https://www.worldometers.info/world-population/",
            color=discord.Color.green(),
        )
        if pop:
            embed.add_field(name="Estimated Total", value=f"**{pop:,}**", inline=False)
        else:
            embed.description = "Live population API unavailable. Click the title to view Worldometer."
        embed.set_footer(text="Powered by disease.sh • Worldometer")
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


async def setup(bot):
    await bot.add_cog(Web(bot))
