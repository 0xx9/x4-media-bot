import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
BOT_NAME = os.getenv("BOT_NAME", "X4 @x4Downloadbot").strip()
START_GIF_URL = os.getenv("START_GIF_URL", "").strip()
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "xx4xx").strip().lstrip("@")
ADMIN_USER_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_USER_IDS", "").split(",")
    if x.strip().isdigit()
}
ADMIN_ONLY = os.getenv("ADMIN_ONLY", "0").strip() not in ("0", "false", "no")
DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR", str(BASE_DIR / "data" / "downloads")))
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "emarati.db")))
MAX_CONCURRENT_DOWNLOADS = max(1, int(os.getenv("MAX_CONCURRENT_DOWNLOADS", "3")))
LOCAL_BOT_API_URL = os.getenv("LOCAL_BOT_API_URL", "").strip().rstrip("/")
LOCAL_BOT_API_FILE_URL = os.getenv("LOCAL_BOT_API_FILE_URL", "").strip().rstrip("/")

DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
POLL_OFFSET_PATH = BASE_DIR / "data" / "poll_offset.txt"


def load_poll_offset() -> int:
    try:
        if POLL_OFFSET_PATH.exists():
            return int(POLL_OFFSET_PATH.read_text(encoding="utf-8").strip())
    except (ValueError, OSError):
        pass
    return 0


def save_poll_offset(offset: int) -> None:
    try:
        POLL_OFFSET_PATH.parent.mkdir(parents=True, exist_ok=True)
        POLL_OFFSET_PATH.write_text(str(offset), encoding="utf-8")
    except OSError:
        pass



def telegram_api_base() -> str:
    if LOCAL_BOT_API_URL:
        return LOCAL_BOT_API_URL
    return f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


def telegram_file_api_base() -> str:
    if LOCAL_BOT_API_FILE_URL:
        return LOCAL_BOT_API_FILE_URL
    return f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}"
