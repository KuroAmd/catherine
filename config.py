import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Load .env for local development; production uses shell/secrets env vars
load_dotenv(BASE_DIR / ".env", override=False)

# Secrets & config from environment variables (.env for local, shell/secrets for prod)
TOKEN = os.getenv("DISCORD_TOKEN", "")
GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)
OWNER_IDS = [
    int(x.strip())
    for x in os.getenv("OWNER_IDS", "").split(",")
    if x.strip().isdigit()
]
DEFAULT_PREFIXES = ("s.", "sw!")

# Optional API keys
TRANSLATE_API_KEY = os.getenv("TRANSLATE_API_KEY", "")
EXCHANGERATE_API_KEY = os.getenv("EXCHANGERATE_API_KEY", "")
WOLFRAM_APP_ID = os.getenv("WOLFRAM_APP_ID", "")

# LibreTranslate — free machine translation (libretranslate.de needs no key; self-hosted can pass key)
LIBRETRANSLATE_API_KEY = os.getenv("LIBRETRANSLATE_API_KEY", "")
LIBRETRANSLATE_URL = os.getenv("LIBRETRANSLATE_URL", "https://libretranslate.de/translate")

# Terminal output auto-post
TERMINAL_CHANNEL_ID = int(os.getenv("TERMINAL_CHANNEL_ID", "0") or 0)
TERMINAL_AUTOPOST_SECONDS = max(10, int(os.getenv("TERMINAL_AUTOPOST_SECONDS", "15") or 15))

# GitHub integration & activity auto-post
GITHUB_USERNAME = os.getenv("GITHUB_USERNAME", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_CHANNEL_ID = int(os.getenv("GITHUB_CHANNEL_ID", "0") or 0)
GITHUB_POLL_SECONDS = max(30, int(os.getenv("GITHUB_POLL_SECONDS", "120") or 120))

# Optional runtime overrides
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "soulworker.db")))
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0") or 0)
SPECIAL_USER_ID = int(os.getenv("SPECIAL_USER_ID", "0") or 0)
