import re

PLATFORMS = ("youtube", "instagram", "tiktok", "twitter")

_PATTERNS = {
    "youtube": (
        r"youtube\.com",
        r"youtu\.be",
        r"youtube-nocookie\.com",
    ),
    "instagram": (
        r"instagram\.com",
        r"instagr\.am",
    ),
    "tiktok": (
        r"tiktok\.com",
        r"vm\.tiktok\.com",
        r"vt\.tiktok\.com",
    ),
    "twitter": (
        r"twitter\.com",
        r"x\.com",
        r"mobile\.twitter\.com",
    ),
}

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_url(text: str) -> str | None:
    match = URL_RE.search(text or "")
    if not match:
        return None
    return match.group(0).rstrip(".,);]")


def detect_platform(url: str) -> str | None:
    low = url.lower()
    for platform, patterns in _PATTERNS.items():
        if any(re.search(p, low) for p in patterns):
            return platform
    return None


def is_probable_search(text: str) -> bool:
    text = (text or "").strip()
    if not text or extract_url(text):
        return False
    if text.startswith("@"):
        return False
    return len(text) >= 2

