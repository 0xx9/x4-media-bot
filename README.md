# x4-media-bot

Telegram bot for downloading media from social platforms — Instagram, TikTok, YouTube, etc. Users send a link, bot downloads and sends the file back.

Has an admin panel for stats and basic management. Supports channel subscription checks before allowing downloads.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
python main.py
```

Main things to configure in `.env`:

- `TELEGRAM_BOT_TOKEN` — from @BotFather
- `BOT_NAME` — display name
- `CHANNEL_USERNAME` — channel users must join (without @)
- `ADMIN_USER_IDS` — comma-separated Telegram user IDs

## Instagram downloads

For Instagram content you need valid session cookies. Either set the individual cookie env vars (`INSTAGRAM_SESSION_ID`, etc.) or point `INSTAGRAM_COOKIES_FILE` to a cookies file.

There's a helper in `core/instagram_cookies.py` for managing active cookie sets.

## Local Bot API

If you're sending large files, set `LOCAL_BOT_API_URL` to a local [Telegram Bot API server](https://github.com/tdlib/telegram-bot-api). Without it, files are capped at the standard 50MB limit.

## Structure

```
main.py          — entry point, polling loop
bot/handlers.py  — message handling
core/downloader.py — platform download logic
core/platforms.py  — supported platforms
db/store.py      — SQLite stats/storage
api/telegram.py  — Telegram API wrapper
```

## PM2

```bash
pm2 start main.py --name x4-media-bot --interpreter python3
```

Downloads land in `data/downloads/` and get cleaned up automatically.
