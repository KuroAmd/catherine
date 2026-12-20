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
DEFAULT_PREFIXES = ("s.", "sw!", "بیب ", "بيب ")

# Optional API keys
TRANSLATE_API_KEY = os.getenv("TRANSLATE_API_KEY", "")
EXCHANGERATE_API_KEY = os.getenv("EXCHANGERATE_API_KEY", "")
WOLFRAM_APP_ID = os.getenv("WOLFRAM_APP_ID", "")

# LibreTranslate — free machine translation (libretranslate.de needs no key; self-hosted can pass key)
LIBRETRANSLATE_API_KEY = os.getenv("LIBRETRANSLATE_API_KEY", "")
LIBRETRANSLATE_URL = os.getenv("LIBRETRANSLATE_URL", "https://libretranslate.de/translate")

# Optional runtime overrides
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "soulworker.db")))
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0") or 0)
SPECIAL_USER_ID = int(os.getenv("SPECIAL_USER_ID", "0") or 0)
