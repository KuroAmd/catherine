# Catherine Bot — Runbook

Simple operations guide for running **Catherine** on the OCF server (`aa@135.181.143.18`) inside your private `~/Amd` directory, with real environment variables (no `.env` file) and automatic Git sync.

---

## 1. Directory Layout on OCF (`135.181.143.18`)

```text
/home/aa/Amd/              (chmod 700 — private to aa)
├── apps/
│   └── catherine/         (Git clone of the bot repository)
│       ├── data/          (Persistent SQLite DB volume)
│       └── logs/          (Persistent bot.log volume)
├── bin/
│   └── deploy-catherine.sh  (Checks remote main, rebuilds & restarts only on new commits)
├── logs/
│   └── deploy.log         (Auto-sync & deploy history)
└── secrets/               (chmod 700 — private secrets area)
```

---

## 2. Environment Variables (No `.env` File)

[config.py](config.py) reads **exclusively** from OS / process environment variables.

| Variable | Required | Purpose |
|---|---|---|
| `DISCORD_TOKEN` | Yes | Discord bot token |
| `OWNER_IDS` | Yes | Comma-separated Discord owner user IDs |
| `GUILD_ID` | No | Optional primary guild ID |
| `TRANSLATE_API_KEY` | No | Google Translate v2 API key (free MyMemory fallback used if unset) |
| `EXCHANGERATE_API_KEY` | No | ExchangeRate-API v6 key (free `open.er-api.com` fallback used if unset) |
| `WOLFRAM_APP_ID` | No | WolframAlpha Short Answers App ID |
| `LOG_CHANNEL_ID` | No | Default audit log channel ID |
| `SPECIAL_USER_ID` | No | Optional user ID for the `flamegorl` command |

### Setting them on OCF (Linux)
Export them in your private shell profile (or root/systemd environment) — **never** inside the Git repo:

```bash
# Example: private file outside the repo, chmod 600
nano ~/Amd/secrets/catherine.exports   # lines like: export DISCORD_TOKEN="..."
chmod 600 ~/Amd/secrets/catherine.exports
```

Then source it in `~/.bashrc` or before running Docker Compose:
```bash
set -a && source ~/Amd/secrets/catherine.exports && set +a
```

### Setting them locally (Windows PowerShell)
```powershell
# Current session only
$env:DISCORD_TOKEN = "your-token-here"
$env:OWNER_IDS = "your-user-id"

# Persistent user environment variables
[Environment]::SetEnvironmentVariable("DISCORD_TOKEN", "your-token-here", "User")
[Environment]::SetEnvironmentVariable("OWNER_IDS", "your-user-id", "User")
```

---

## 3. Git Sync & Auto-Deploy (`main` branch)

`~/Amd/bin/deploy-catherine.sh` fetches `origin/main` and compares `HEAD` to `origin/main`:
- If unchanged → exits quietly (no restart, avoids Discord 429 rate limits).
- If new commits exist → fast-forward pulls, rebuilds the Docker image, and restarts the container with `docker compose up -d --build`.

### Automatic polling via `cron` (every 5 minutes)
```bash
crontab -e
# Add this line:
*/5 * * * * /home/aa/Amd/bin/deploy-catherine.sh >> /home/aa/Amd/logs/deploy.log 2>&1
```

### Switching the remote to GitLab (if/when you create a private GitLab repo)
1. On OCF, create a read-only deploy key for GitLab:
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_gitlab_catherine -N "" -C "catherine-ocf-deploy"
   cat ~/.ssh/id_ed25519_gitlab_catherine.pub
   ```
2. Add that public key under **GitLab repo → Settings → Repository → Deploy keys** (read-only).
3. Add a `~/.ssh/config` entry on OCF pointing `gitlab.com` to that key, then switch the remote:
   ```bash
   git -C ~/Amd/apps/catherine remote set-url origin git@gitlab.com:<namespace>/catherine.git
   git -C ~/Amd/apps/catherine fetch origin
   ```

> **Note:** On GitLab CI, avoid pushing secrets in repo files. Use **GitLab CI/CD Variables** (masked & protected) if you later switch from polling to push-triggered deploys.

---

## 4. Common Operations

Connect to OCF:
```bash
ssh aa@135.181.143.18
```

```bash
# First-time start (after setting env vars)
set -a && source ~/Amd/secrets/catherine.exports && set +a
cd ~/Amd/apps/catherine && docker compose up -d --build

# Check running status
docker ps --filter name=catherine-bot

# Live bot logs
docker logs -f --tail 50 catherine-bot

# Manual deploy / pull latest main
~/Amd/bin/deploy-catherine.sh

# Restart or stop
cd ~/Amd/apps/catherine && docker compose restart
cd ~/Amd/apps/catherine && docker compose down

# Roll back to previous commit
git -C ~/Amd/apps/catherine reset --hard HEAD~1
set -a && source ~/Amd/secrets/catherine.exports && set +a
cd ~/Amd/apps/catherine && docker compose up -d --build

# View auto-deploy history
tail -n 30 ~/Amd/logs/deploy.log
```

---

## 5. Safety Notes
- Do **not** commit tokens or API keys to Git.
- Rotate any API keys that were present in old commits (RapidAPI and ExchangeRate-API keys from the pre-2025 repo).
- Avoid restarting the bot rapidly in a loop to prevent Discord HTTP **429** rate limits.
