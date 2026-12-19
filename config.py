import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent.parent.parent / "projects" / "soulworker"
TOKEN = os.getenv("DISCORD_TOKEN", "")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))
OWNER_IDS = [int(x) for x in os.getenv("OWNER_IDS", "").split(",") if x]
