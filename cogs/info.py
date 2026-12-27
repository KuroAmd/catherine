import io
import re
import urllib.parse
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


class Info(commands.Cog):
    """Information & utility commands: weather, IP lookup, QR codes, definitions."""

    def __init__(self, bot):
        self.bot = bot
        self.session: Optional[aiohttp.ClientSession] = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(
            headers={"Accept-Encoding": "gzip, deflate", "User-Agent": "DiscordBot/2.0 (discord.py)"},
            timeout=aiohttp.ClientTimeout(total=10),
        )

    async def cog_unload(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def _fetch_weather(self, location: str = "cairo") -> Optional[dict]:
        url = f"https://wttr.in/{urllib.parse.quote(location)}?format=j1"
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "current_condition" in data and data["current_condition"]:
                        curr = data["current_condition"][0]
                        return {
                            "temp_C": curr.get("temp_C"),
                            "temp_F": curr.get("temp_F"),
                            "weatherDesc": curr.get("weatherDesc", [{}])[0].get("value", ""),
                            "humidity": curr.get("humidity"),
                            "wind": curr.get("windSpeed", ""),
                        }
        except Exception:
            pass
        return None

    @commands.hybrid_command(
        name="weather", aliases=["w"], description="Check the weather for a location"
    )
    @app_commands.describe(location="City name or location (default: Cairo)")
    async def weather(self, ctx: commands.Context, *, location: str = "Cairo"):
        if ctx.interaction:
            await ctx.defer()
        data = await self._fetch_weather(location)
        if not data:
            await ctx.send(f"❌ Could not fetch weather for `{location}`. Please try again later.")
            return

        embed = discord.Embed(
            title=f"🌤️ Weather for {location}",
            color=discord.Color.blue(),
        )
        embed.add_field(name="Temperature", value=f"{data['temp_C']}°C ({data['temp_F']}°F)")
        embed.add_field(name="Condition", value=data["weatherDesc"])
        embed.add_field(name="Humidity", value=f"{data['humidity']}%")
        embed.add_field(
            name="Wind",
            value=data["wind"] if data["wind"] else "N/A",
        )
        embed.set_footer(text="Data provided by wttr.in")
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="ip", description="Look up information about an IP address"
    )
    @app_commands.describe(ip="IP address to look up (default: your public IP)")
    async def ip_lookup(self, ctx: commands.Context, *, ip: str = "auto"):
        if ctx.interaction:
            await ctx.defer()
        url = "http://ip-api.com/json/"
        if ip.lower() != "auto":
            url = f"http://ip-api.com/json/{ip}"

        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send("❌ Could not reach the IP lookup service.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("❌ Error connecting to IP lookup service.")
            return

        if data.get("status") == "fail":
            await ctx.send(f"❌ Could not look up IP: `{ip or 'your IP'}`.")
            return

        embed = discord.Embed(title="📡 IP Information", color=discord.Color.green())
        embed.add_field(name="IP", value=data.get("query", ip or "unknown"))
        embed.add_field(name="Country", value=data.get("country", "N/A"))
        embed.add_field(name="Region", value=data.get("regionName", "N/A"))
        embed.add_field(name="City", value=data.get("city", "N/A"))
        embed.add_field(name="ISP", value=data.get("isp", "N/A"))
        embed.add_field(
            name="Coordinates",
            value=f"{data.get('lat', 'N/A')}, {data.get('lon', 'N/A')}",
        )
        embed.add_field(
            name="Timezone",
            value=data.get("timezone", "N/A"),
        )
        await ctx.send(embed=embed)

    @commands.hybrid_command(
        name="qr", description="Generate a QR code for the given text or URL"
    )
    @app_commands.describe(data="Text or URL to encode in QR code")
    async def qr_code(self, ctx: commands.Context, *, data: str):
        if ctx.interaction:
            await ctx.defer()
        if not data:
            await ctx.send("❌ Please provide text or a URL to encode.")
            return
        # Use a free QR code API
        url = f"https://api.qrserver.com/v1/create-qr-code/?data={urllib.parse.quote(data)}&size=200x200"
        try:
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    qr_data = await resp.read()
                    embed = discord.Embed(title="📱 QR Code", color=discord.Color.purple())
                    embed.set_image(url="attachment://qr.png")
                    await ctx.send(embed=embed, file=discord.File(io.BytesIO(qr_data), "qr.png"))
                else:
                    await ctx.send("❌ Could not generate QR code. Please try again.")
        except Exception:
            await ctx.send("❌ Error generating QR code. Please try again.")

    @commands.hybrid_command(
        name="define", description="Look up definition of a word"
    )
    @app_commands.describe(word="Word to define")
    async def define(self, ctx: commands.Context, *, word: str):
        if ctx.interaction:
            await ctx.defer()
        if not word:
            await ctx.send("❌ Please provide a word to define.")
            return
        # Use free dictionary API
        url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}"
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    await ctx.send(f"❌ Could not find definition for `{word}`.")
                    return
                data = await resp.json()
        except Exception:
            await ctx.send("❌ Error connecting to dictionary service.")
            return

        if not data or not isinstance(data, list):
            await ctx.send(f"❌ Could not find definition for `{word}`.")
            return

        entry = data[0]
        meanings = entry.get("meanings", [])
        if not meanings:
            await ctx.send(f"❌ No definitions found for `{word}`.")
            return

        embed = discord.Embed(title=f"📖 Definition of {word}", color=discord.Color.gold())
        for meaning in meanings[:3]:
            part_of_speech = meaning.get("partOfSpeech", "")
            definitions = meaning.get("definitions", [])
            if definitions:
                defi = definitions[0]
                definition = defi.get("definition", "")
                embed.add_field(
                    name=part_of_speech,
                    value=f"*{definition}*",
                    inline=False,
                )
        footer_text = f"Found {len(meanings)} meanings for {word}" if len(meanings) > 1 else None
        for meaning in meanings[:3]:
            for defi in meaning.get("definitions", [])[:1]:
                example = defi.get("example")
                if example:
                    footer_text = f"Example: {example}"
                    break
            if footer_text and "Example:" in footer_text:
                break
        if footer_text:
            embed.set_footer(text=footer_text)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Info(bot))