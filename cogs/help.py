import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

MOD_PERMS = {
    "ban_members",
    "kick_members",
    "moderate_members",
    "manage_messages",
    "manage_channels",
    "manage_roles",
    "manage_guild",
    "administrator",
}

OWNER_NAMES = {"evaluate", "eval", "source", "sync", "logs", "load", "unload", "reload"}
SLASH_EXTRA_COGS = {
    "rp": "Roleplay",
    "logs": "Bot Owner",
    "load": "Bot Owner",
    "unload": "Bot Owner",
    "reload": "Bot Owner",
}

MAX_PER_PAGE = 15

COG_LABELS = {
    "Bot": "Bot",
    "CustomCommands": "Custom Commands",
    "Economy": "Economy",
    "Fun": "Fun",
    "Games": "Games",
    "Leveling": "Leveling",
    "Media": "Media",
    "Moderation": "Moderation",
    "Polls": "Polls & Suggestions",
    "Roleplay": "Roleplay",
    "SoulWorker": "SoulWorker Story",
    "Stats": "Stats",
    "Tools": "Bot Tools",
    "Utility": "Utility",
    "Voice": "Voice & Music",
    "Web": "Web Tools",
}

HELP_EXCLUDE = {"help", "modhelp"}


def _check_flags(cmd, name: str):
    is_owner = name in OWNER_NAMES
    is_mod = False
    for check in getattr(cmd, "checks", None) or ():
        qual = getattr(check, "__qualname__", "")
        if "is_owner" in qual:
            is_owner = True
        if "has_permissions" in qual:
            for cell in getattr(check, "__closure__", None) or ():
                try:
                    val = cell.cell_contents
                except ValueError:
                    continue
                if isinstance(val, dict) and any(val.get(p) for p in MOD_PERMS):
                    is_mod = True
    return is_mod, is_owner


def _is_hybrid(cmd) -> bool:
    return isinstance(cmd, commands.HybridCommand)


def _label(cmd) -> str:
    if isinstance(cmd, commands.Command):
        base = f"s.{cmd.name}"
    else:
        base = f"/{cmd.name}"
    aliases = getattr(cmd, "aliases", None) or ()
    if aliases:
        base += f" ({', '.join(aliases)})"
    return base


def _usage(cmd) -> str:
    sig = ""
    if isinstance(cmd, commands.Command) and cmd.signature:
        sig = f" {cmd.signature}"
    if _is_hybrid(cmd):
        return f"Usage: `s.{cmd.name}{sig}` / `/{cmd.name}{sig}`"
    if isinstance(cmd, commands.Command):
        return f"Usage: `s.{cmd.name}{sig}`"
    return f"Usage: `/{cmd.name}`"


def _desc(cmd) -> str:
    return cmd.description or cmd.help or "No description"


def build_command_pages(bot: commands.Bot, mod_only: bool):
    groups: dict[str, list[dict]] = {}

    def add(cmd, cog_name: str):
        if cmd.name in HELP_EXCLUDE:
            return
        is_mod, is_owner = _check_flags(cmd, cmd.name)
        if mod_only:
            if not (is_mod or is_owner):
                return
        else:
            if is_mod or is_owner:
                return
        groups.setdefault(cog_name, []).append(
            {"cmd": cmd, "mod": is_mod, "owner": is_owner, "cog": cog_name}
        )

    seen_prefix = set()
    for cmd in bot.commands:
        if cmd.hidden or cmd.name in HELP_EXCLUDE:
            continue
        seen_prefix.add(cmd.name)
        cog_name = cmd.cog.__class__.__name__ if cmd.cog else "Bot"
        add(cmd, cog_name)

    app_map = {c.name: c for c in bot.tree.get_commands()}
    for name, cog_name in SLASH_EXTRA_COGS.items():
        cmd = app_map.get(name)
        if cmd is None or cmd.name in seen_prefix:
            continue
        add(cmd, cog_name)

    pages = []
    for cog_name in sorted(groups, key=lambda c: COG_LABELS.get(c, c).lower()):
        entries = sorted(groups[cog_name], key=lambda e: e["cmd"].name.lower())
        total_parts = (len(entries) + MAX_PER_PAGE - 1) // MAX_PER_PAGE
        label = COG_LABELS.get(cog_name, cog_name)
        for part in range(total_parts):
            chunk = entries[part * MAX_PER_PAGE : (part + 1) * MAX_PER_PAGE]
            pages.append(
                {
                    "cog": label,
                    "part": part + 1,
                    "total_parts": total_parts,
                    "entries": chunk,
                }
            )
    return pages


def make_embed(bot: commands.Bot, page: dict, mod_only: bool, index: int, total: int) -> discord.Embed:
    if mod_only:
        title = f"🛡️ Moderator & Admin — {page['cog']}"
        color = discord.Color.orange()
    else:
        title = f"📖 User Commands — {page['cog']}"
        color = discord.Color.blurple()

    desc_parts = []
    if page["total_parts"] > 1:
        desc_parts.append(f"Part {page['part']}/{page['total_parts']} of {page['cog']}")
    embed = discord.Embed(title=title, description="\n".join(desc_parts), color=color)

    if bot.user:
        embed.set_author(name="Catherine", icon_url=bot.user.display_avatar.url)

    for entry in page["entries"]:
        cmd = entry["cmd"]
        label = _label(cmd)
        if entry["owner"]:
            label += " (Owner)"
        value = _desc(cmd)
        value += f"\n{_usage(cmd)}"
        if entry["owner"]:
            value = "🔒 Owner-only\n" + value
        embed.add_field(name=label, value=value[:1024], inline=False)

    mod_note = " • s.modhelp for staff" if not mod_only else " • s.help for user commands"
    embed.set_footer(text=f"Page {index + 1}/{total} • s.help · s.modhelp{mod_note}")
    return embed


class HelpView(discord.ui.View):
    def __init__(self, pages: list[dict], author_id: int, mod_only: bool, bot: commands.Bot):
        super().__init__(timeout=180)
        self.pages = pages
        self.index = 0
        self.author_id = author_id
        self.mod_only = mod_only
        self.bot = bot
        self._refresh()

    def _refresh(self):
        total = len(self.pages)
        self.first.disabled = self.index == 0
        self.prev.disabled = self.index == 0
        self.next.disabled = self.index == total - 1
        self.last.disabled = self.index == total - 1
        self.page.label = f"{self.index + 1}/{total}"

    async def _move(self, interaction: discord.Interaction, index: int):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the person who asked for help can page through this menu.", ephemeral=True
            )
            return
        self.index = max(0, min(index, len(self.pages) - 1))
        self._refresh()
        embed = make_embed(self.bot, self.pages[self.index], self.mod_only, self.index, len(self.pages))
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(emoji="⏮️", style=discord.ButtonStyle.secondary)
    async def first(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._move(interaction, 0)

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._move(interaction, self.index - 1)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True)
    async def page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._move(interaction, self.index + 1)

    @discord.ui.button(emoji="⏭️", style=discord.ButtonStyle.secondary)
    async def last(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._move(interaction, len(self.pages) - 1)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True


class Help(commands.Cog):
    """Paginated user and moderator help commands."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _show(self, target, mod_only: bool, page: Optional[int] = None):
        pages = build_command_pages(self.bot, mod_only)
        if not pages:
            content = "No commands available."
            if isinstance(target, discord.Interaction):
                if target.response.is_done():
                    await target.followup.send(content, ephemeral=True)
                else:
                    await target.response.send_message(content, ephemeral=True)
            else:
                await target.send(content)
            return

        idx = 1 if page is None else max(1, min(int(page), len(pages))) - 1
        view = HelpView(pages, target.user.id if isinstance(target, discord.Interaction) else target.author.id, mod_only, self.bot)
        embed = make_embed(self.bot, pages[idx], mod_only, idx, len(pages))

        if isinstance(target, discord.Interaction):
            if target.response.is_done():
                await target.followup.send(embed=embed, view=view, ephemeral=False)
            else:
                await target.response.send_message(embed=embed, view=view, ephemeral=False)
        else:
            await target.send(embed=embed, view=view)

    @commands.hybrid_command(name="help", description="Show paginated help for user commands (prefix s. or slash /)")
    async def help_cmd(self, ctx: commands.Context, page: Optional[int] = None):
        await self._show(ctx, False, page)

    @commands.hybrid_command(name="modhelp", aliases=["mhelp"], description="Show paginated help for moderator/admin commands")
    async def modhelp_cmd(self, ctx: commands.Context, page: Optional[int] = None):
        await self._show(ctx, True, page)


async def setup(bot: commands.Bot):
    await bot.add_cog(Help(bot))
