import discord
from discord import app_commands
from discord.ext import commands
import aiohttp


class Media(commands.Cog):
    """Media integration: random cat and dog pictures from free APIs."""

    CAT_API = "https://api.thecatapi.com/v1/images/search"
    DOG_API = "https://dog.ceo/api/breeds/image/random"
    CAT_FALLBACK = "https://cataas.com/cat"
    DOG_FALLBACK = "https://dog.ceo/api/breeds/image/random"

    def __init__(self, bot):
        self.bot = bot

    async def _fetch_image(self, url: str, is_cat: bool = True) -> str:
        """Fetch image URL from API."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if is_cat:
                            # thecatapi returns [{'url': '...'}]
                            if isinstance(data, list) and data:
                                return data[0].get("url")
                        else:
                            # dog.ceo returns {'message': '...', 'status': 'success'}
                            return data.get("message")
        except Exception:
            pass
        return self.CAT_FALLBACK if is_cat else self.DOG_FALLBACK

    @app_commands.command(name="cat", description="Get a random cat picture")
    async def cat_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        img_url = await self._fetch_image(self.CAT_API, is_cat=True)
        embed = discord.Embed(title="🐱 Random Cat", color=discord.Color.orange())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by The Cat API")
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="dog", description="Get a random dog picture")
    async def dog_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        img_url = await self._fetch_image(self.DOG_API, is_cat=False)
        embed = discord.Embed(title="🐶 Random Dog", color=discord.Color.brown())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by Dog CEO API")
        await interaction.followup.send(embed=embed)

    @commands.command(name="cat", aliases=["meow", "kitty"])
    async def cat_prefix(self, ctx):
        async with ctx.typing():
            img_url = await self._fetch_image(self.CAT_API, is_cat=True)
        embed = discord.Embed(title="🐱 Random Cat", color=discord.Color.orange())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by The Cat API")
        await ctx.send(embed=embed)

    @commands.command(name="dog", aliases=["woof", "puppy"])
    async def dog_prefix(self, ctx):
        async with ctx.typing():
            img_url = await self._fetch_image(self.DOG_API, is_cat=False)
        embed = discord.Embed(title="🐶 Random Dog", color=discord.Color.brown())
        embed.set_image(url=img_url)
        embed.set_footer(text="Powered by Dog CEO API")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Media(bot))