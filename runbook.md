# Catherine Bot — Runbook

Operations guide for running **Catherine** on the OCF server (`aa@135.181.143.18`) inside your private `/home/aa/Amd` directory, synced automatically from GitHub **`KuroAmd/catherine`** (`main` branch), using OS environment variables instead of a `.env` file.

---

## 1. Architecture & Isolation

- **Source of truth:** `https://github.com/KuroAmd/catherine.git` (branch: `main`).
- **Strictly separate from OCF GitLab:** `@ocfalsahab` GitLab is only for OCF main projects and is **never** connected to Catherine.
- **Server workspace:** `/home/aa/Amd` (`chmod 700`, private to user `aa`).
- **Runtime:** Docker Compose (`python:3.11-slim` + `ffmpeg`), with persistent SQLite DB and logs mounted outside the container.

```text
/home/aa/Amd/                    (drwx------ aa:aa)
├── apps/
│   └── catherine/               (Git clone of KuroAmd/catherine)
│       ├── data/                (Persistent SQLite DB volume)
│       └── logs/                (Persistent bot.log volume)
├── bin/
│   └── deploy-catherine.sh      (Lock-protected auto-pull & redeploy script)
├── logs/
│   ├── deploy.log               (Auto-sync & deploy history)
│   └── deploy.lock              (flock file preventing overlapping runs)
└── secrets/                     (drwx------ aa:aa)
    └── catherine.exports        (chmod 600 — private env var exports, never in Git)
```

---

## 2. Environment Variables (No `.env` File)

[config.py](config.py) reads **exclusively** from OS / process environment variables. No `.env` file or `python-dotenv` is used.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DISCORD_TOKEN` | **Yes** | — | Discord bot token |
| `OWNER_IDS` | **Yes** | — | Comma-separated owner Discord user IDs |
| `GUILD_ID` | No | `0` | Optional primary guild ID |
| `TRANSLATE_API_KEY` | No | — | Google Translate v2 API key (no longer used; LibreTranslate is primary) |
| `EXCHANGERATE_API_KEY` | No | — | ExchangeRate-API v6 key (uses free `open.er-api.com` fallback if unset) |
| `WOLFRAM_APP_ID` | No | — | WolframAlpha Short Answers App ID |
| `LOG_CHANNEL_ID` | No | `0` | Default server audit log channel ID |
| `SPECIAL_USER_ID` | No | `0` | Optional user ID for the `flamegorl` command |
| `DB_PATH` | No | `/app/data/soulworker.db` | SQLite database path |
| `LIBRETRANSLATE_API_KEY` | No | — | Optional API key for LibreTranslate (needed only if using a key-locked instance) |
| `LIBRETRANSLATE_URL` | No | `https://libretranslate.de/translate` | LibreTranslate API endpoint (default instance needs no API key) |

### 2.1 One-time setup on OCF (Linux)
```bash
ssh aa@135.181.143.18
cat > ~/Amd/secrets/catherine.exports <<'EOF'
export DISCORD_TOKEN="your-real-discord-token"
export OWNER_IDS="your-discord-user-id"
export GUILD_ID="0"
# Optional:
# export TRANSLATE_API_KEY=""            # no longer used
# export EXCHANGERATE_API_KEY=""
# export WOLFRAM_APP_ID=""
# export LOG_CHANNEL_ID="0"
# export SPECIAL_USER_ID="0"
# LibreTranslate (free, no key needed for default libretranslate.de instance):
# export LIBRETRANSLATE_API_KEY=""
# export LIBRETRANSLATE_URL="https://libretranslate.de/translate"
EOF
chmod 600 ~/Amd/secrets/catherine.exports
```

### 2.2 Local development setup (Windows PowerShell)
```powershell
$env:DISCORD_TOKEN = "your-real-discord-token"
$env:OWNER_IDS = "your-discord-user-id"

# Optional environment variables for translation (LibreTranslate is primary, free no-key):
# export LIBRETRANSLATE_API_KEY=""
# export LIBRETRANSLATE_URL="https://libretranslate.de/translate"

[Environment]::SetEnvironmentVariable("DISCORD_TOKEN", "your-real-discord-token", "User")
[Environment]::SetEnvironmentVariable("OWNER_IDS", "your-discord-user-id", "User")
```

---

## 3. First-Time Start on OCF

After creating `~/Amd/secrets/catherine.exports`:

```bash
set -a && source ~/Amd/secrets/catherine.exports && set +a
cd ~/Amd/apps/catherine
mkdir -p data logs
docker compose up -d --build
docker logs -f --tail 50 catherine-bot
```

---

## 4. Automatic GitHub Sync (`KuroAmd/catherine` → OCF)

A cron job runs every **2 minutes** as user `aa`:

```cron
*/2 * * * * /home/aa/Amd/bin/deploy-catherine.sh >> /home/aa/Amd/logs/deploy.log 2>&1
```

What `~/Amd/bin/deploy-catherine.sh` does on each run:
1. Acquires `flock` on `~/Amd/logs/deploy.lock` so two deploys can never overlap.
2. Runs `git fetch origin main --quiet` and compares `HEAD` against `origin/main`.
3. **If unchanged:** exits silently with `0` (no container restart, avoids Discord HTTP 429 rate limits).
4. **If new commits exist:** runs `git pull --ff-only origin main`.
5. Sources `~/Amd/secrets/catherine.exports` if it exists.
6. If `DISCORD_TOKEN` is still unset, logs that code was synced and skips starting Docker.
7. Otherwise runs `docker compose up -d --build --remove-orphans` and logs the deployed commit hash.

---

## 5. Day-to-Day Workflow

1. Edit code locally in `D:\Programs0\ThyProjects\Mine\Discord Bots\projects\Catherine`.
2. Verify syntax locally:
   ```powershell
   python -m compileall -q .
   ```
3. Commit and push to GitHub `main`:
   ```powershell
   git add -A
   git commit -m "Describe your change"
   git push origin main
   ```
4. Within **2 minutes**, OCF automatically pulls the new commit and rebuilds/restarts `catherine-bot` (if `DISCORD_TOKEN` is configured).

---

## 6. Operations Cheat Sheet

```bash
# Connect to OCF
ssh aa@135.181.143.18

# Check container status
docker ps --filter name=catherine-bot

# Follow live bot logs
docker logs -f --tail 100 catherine-bot

# Trigger sync/deploy immediately (don't wait for cron)
~/Amd/bin/deploy-catherine.sh

# Check auto-deploy log & cron schedule
tail -n 40 ~/Amd/logs/deploy.log
crontab -l

# Restart or stop container
cd ~/Amd/apps/catherine && docker compose restart
cd ~/Amd/apps/catherine && docker compose down

# Roll back 1 commit (then push a revert to main so auto-sync doesn't pull it back)
git -C ~/Amd/apps/catherine log --oneline -n 5
git -C ~/Amd/apps/catherine revert --no-edit HEAD
```

---

## 7. Troubleshooting

| Symptom | Check / Fix |
|---|---|
| Auto-sync says `Skipping Docker restart because DISCORD_TOKEN is not set yet` | Populate `~/Amd/secrets/catherine.exports` and run `chmod 600` on it. |
| `git pull --ff-only` fails in `deploy.log` | Someone edited files directly on OCF; check `git -C ~/Amd/apps/catherine status`. |
| Bot stops responding or returns HTTP `429` | Avoid rapid manual restarts; check `docker logs --tail 50 catherine-bot`. |
| Changes not showing up after push | Run `tail -n 20 ~/Amd/logs/deploy.log` and confirm commit landed on `github.com/KuroAmd/catherine` `main`. |
| Need to rotate secrets | Update `~/Amd/secrets/catherine.exports`, then run `set -a && source ~/Amd/secrets/catherine.exports && set +a && cd ~/Amd/apps/catherine && docker compose up -d`. |

---

## 8. Security Reminders

- Never commit tokens, API keys, or `catherine.exports` to Git.
- Rotate the old **RapidAPI** and **ExchangeRate-API** keys that existed in the pre-2025 repo history.
- Keep `/home/aa/Amd` and `/home/aa/Amd/secrets` at mode `700`, and `catherine.exports` at mode `600`.
