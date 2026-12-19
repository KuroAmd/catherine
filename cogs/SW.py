from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

CHARACTER_STORIES = {
    "catherine": {
        "name": "Catherine",
        "title": "SoulForcer • Daughter of Aaron (Candus City)",
        "weapon": "Hope & a handmade wire ring",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Catherine",
        "color": discord.Color.gold(),
        "aliases": ("kat", "cat", "كاثرين"),
        "thoughts": (
            "Me? I'm just Catherine — Aaron's daughter and a rookie SoulForcer who wants to help "
            "everyone in Candus City! I was pulled into the Great Void when I was little, where I met "
            "Stella and gave her a Burning Red figure. The Starry Forest League rejected me at first "
            "because my SoulForce was low and I kept sneaking off on missions... okay, maybe I *do* "
            "cause a little trouble, but I only want to protect the people I love and become someone "
            "worthy of standing beside the SoulWorkers!"
        ),
    },
    "haru": {
        "name": "Haru Estia",
        "title": "Soulum Sword • Inner Strength / Retribution",
        "weapon": "Soulum Sword",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Haru_Estia",
        "color": discord.Color.blue(),
        "aliases": ("haru", "estia", "هارو"),
        "thoughts": (
            "Haru is the kind of person you naturally trust in a crisis! Even when she's scared or "
            "still hurting from everything she lost before the Void, she picks up that huge Soulum Sword "
            "and steps right in front of everyone else. She might seem earnest and quiet at first, but "
            "she has the heart of a true leader — I really look up to her!"
        ),
    },
    "erwin": {
        "name": "Erwin Arclight",
        "title": "Gun Jazz • Pleasure / Focus",
        "weapon": "Gun Jazz (Dual Pistols)",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Erwin_Arclight",
        "color": discord.Color.teal(),
        "aliases": ("erwin", "arclight", "ايروين", "إروين"),
        "thoughts": (
            "What Erwin is to me? First time I saw him, he inspired me! He acts like a flashy, "
            "overconfident flirt, and he gets so flustered whenever I tell him honestly how I feel... "
            "but he always gives it his all and never abandons anyone. I gave him a wire ring I made "
            "myself — it's a little crooked, yet he never takes it off. We made a promise: in five "
            "years, I'd become the most beautiful woman he's ever seen and be his bride. Even if fate "
            "gets in the way, I know he carries that promise toward a brighter future."
        ),
    },
    "lily": {
        "name": "Lily Bloommerchen",
        "title": "Mist Scythe • Madness / Resolve",
        "weapon": "Mist Scythe",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Lily_Bloommerchen",
        "color": discord.Color.purple(),
        "aliases": ("lily", "lilly", "bloommerchen", "ليلي"),
        "thoughts": (
            "Lily scares me a little when she starts laughing in the middle of a fight with that giant "
            "scythe... but I know she wasn't always like that. She used to be gentle before betrayal "
            "and tragedy pushed her over the edge. Underneath the madness, she's fiercely loyal and "
            "just refuses to let anyone take what's left of her family away again."
        ),
    },
    "stella": {
        "name": "Stella Unibell",
        "title": "Howling Guitar • Sorrow / Hope",
        "weapon": "Howling Guitar",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Stella_Unibell",
        "color": discord.Color.magenta(),
        "aliases": ("stella", "unibell", "ستيلا"),
        "thoughts": (
            "Stella is my precious friend from the Great Void! I gave her a Burning Red action figure "
            "back when we were both trapped in the dark, and she's kept such a sweet, hopeful heart "
            "even though the ghosts around her make her feel lonely. Whenever I see her with her guitar "
            "and her phantom friends, I just want to give her the biggest hug and keep her smiling!"
        ),
    },
    "jin": {
        "name": "Jin Seipatsu",
        "title": "Spirit Arms • Passion / Resolute",
        "weapon": "Spirit Arms (Gauntlets)",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Jin_Seipatsu",
        "color": discord.Color.orange(),
        "aliases": ("jin", "seipatsu", "جين"),
        "thoughts": (
            "Jin is like the dependable big brother of the whole squad! He's righteous, hardworking, "
            "and always ready to throw himself between a friend and a SoulDreg. Sometimes I worry he "
            "carries way too much guilt and responsibility all on his own shoulders — he deserves "
            "someone reminding him that he doesn't have to be strong alone."
        ),
    },
    "iris": {
        "name": "Iris Yuma",
        "title": "Hammer Stol • Fury / Courage",
        "weapon": "Hammer Stol",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Iris_Yuma",
        "color": discord.Color.red(),
        "aliases": ("iris", "yuma", "ايريس", "إيريس"),
        "thoughts": (
            "Iris is super fiery and hates being told what to do by adults — honestly, after what she "
            "went through with her strict family, I can't blame her! Don't let her sharp temper and "
            "explosive hammer fool you though: once she trusts you, she'll charge through a whole army "
            "to back you up."
        ),
    },
    "chii": {
        "name": "Chii Aruel",
        "title": "Soul Blade • Destitution / Resolution",
        "weapon": "Soul Blade (Tachi)",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Chii_Aruel",
        "color": discord.Color.dark_teal(),
        "aliases": ("chii", "aruel", "تشي"),
        "thoughts": (
            "Chii is so unique — part wandering SoulDreg, part cat, and yet she fights with incredible "
            "grace and determination! She acts independent and sharp like a stray cat, still figuring "
            "out who she really is and what it means to belong somewhere. I think Candus City would "
            "treat her kindly... and I definitely want to pat her ears at least once!"
        ),
    },
    "ephnel": {
        "name": "Ephnel",
        "title": "Soul Spear • Indomitable / Renovate",
        "weapon": "Soul Spear",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Ephnel",
        "color": discord.Color.dark_gold(),
        "aliases": ("ephnel", "ايفنيل", "إيفنيل"),
        "thoughts": (
            "Ephnel is all sass, sarcasm, and street smarts! She pretends she only cares about staying "
            "paid and alive, and rolls her eyes at big heroic speeches — but when push comes to shove, "
            "she's tough as nails and never folds. Honestly, she keeps the team grounded when everyone "
            "else gets too dramatic!"
        ),
    },
    "nabi": {
        "name": "Lee Nabi",
        "title": "Sniper Rifle • Loyalty",
        "weapon": "Sniper Rifle",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Lee_Nabi",
        "color": discord.Color.dark_grey(),
        "aliases": ("nabi", "lee nabi", "نابي"),
        "thoughts": (
            "Poor Nabi... she's so quiet and disciplined because of how harshly she was raised under "
            "the Starry Forest Lords. She follows orders like a machine, barely letting herself feel "
            "anything. I just hope one day she realizes her life belongs to her — not to whoever gives "
            "the next command."
        ),
    },
    "dhana": {
        "name": "Dhana Opini",
        "title": "Giant Scissors • SoulWorker",
        "weapon": "Giant Scissors",
        "wiki": "https://soulworkeronline.fandom.com/wiki/Dhana_Opini",
        "color": discord.Color.dark_magenta(),
        "aliases": ("dhana", "opini", "دانا"),
        "thoughts": (
            "Dhana arrived later than the rest of us, wielding those wild giant scissors with total "
            "focus! Cloudream keeps throwing harder battles at every new SoulWorker who steps out of "
            "the Void, and she cuts right through them without flinching. I'd love to hear more of her "
            "story over tea in Candus City!"
        ),
    },
}

_ALIAS_INDEX: dict[str, str] = {}
for _key, _info in CHARACTER_STORIES.items():
    _ALIAS_INDEX[_key] = _key
    _ALIAS_INDEX[_info["name"].lower()] = _key
    for _a in _info["aliases"]:
        _ALIAS_INDEX[_a.lower()] = _key


class SoulWorker(commands.Cog):
    """SoulWorker character lore told from Catherine's perspective."""

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="story", aliases=["lore", "قصة"], description="Ask Catherine what she thinks of a SoulWorker main character")
    @app_commands.describe(character="Character name (or 'list' to see everyone)")
    async def story(
        self,
        ctx: commands.Context,
        character: str = "Catherine",
    ):
        key = character.strip().lower()
        if key in ("list", "all", "help", "characters"):
            names = ", ".join(f"`{c['name']}`" for c in CHARACTER_STORIES.values())
            embed = discord.Embed(
                title="📖 SoulWorker Characters",
                description=f"Ask me about any of these characters:\n{names}",
                color=discord.Color.gold(),
            )
            embed.set_footer(text="Example: /story erwin • Source: soulworkeronline.fandom.com")
            await ctx.send(embed=embed)
            return

        resolved = _ALIAS_INDEX.get(key)
        if not resolved:
            names = ", ".join(f"`{k}`" for k in CHARACTER_STORIES.keys())
            await ctx.send(f"Hmm, who's `{character}`? Try one of: {names}")
            return

        info = CHARACTER_STORIES[resolved]
        mood = await self.bot.get_mood(ctx.guild.id) if ctx.guild and hasattr(self.bot, "get_mood") else ""
        embed = discord.Embed(
            title=f"💭 Catherine on {info['name']}",
            url=info["wiki"],
            description=f"{info['thoughts']}{mood}",
            color=info["color"],
        )
        embed.add_field(name="Profile", value=info["title"], inline=True)
        embed.add_field(name="Weapon", value=info["weapon"], inline=True)
        embed.set_footer(text="SoulWorker Wiki • soulworkeronline.fandom.com")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(SoulWorker(bot))
