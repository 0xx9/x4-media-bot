import re
import uuid
from pathlib import Path

import httpx
import yt_dlp

import config
from core.instagram_cookies import get_instagram_cookie_path

SHORTCODE_RE = re.compile(r"instagram\.com/(?:p|reel|reels|tv)/([^/?#]+)", re.I)


def _shortcode(url: str) -> str | None:
    m = SHORTCODE_RE.search(url)
    return m.group(1) if m else None


def _shortcode_to_media_id(shortcode: str) -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    media_id = 0
    for ch in shortcode:
        media_id = media_id * 64 + alphabet.index(ch)
    return str(media_id)


def _cookie_header(cookie_path: Path) -> str:
    parts = []
    for line in cookie_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith(".instagram.com") and "\t" in line:
            cols = line.split("\t")
            if len(cols) >= 7:
                parts.append(f"{cols[5]}={cols[6]}")
    return "; ".join(parts)


def _download_file(url: str, dest: Path) -> None:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
        ),
        "Referer": "https://www.instagram.com/",
    }
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        with client.stream("GET", url, headers=headers) as resp:
            resp.raise_for_status()
            with dest.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)


def download_instagram(url: str, job_id: str) -> dict:
    cookie_path = get_instagram_cookie_path()
    if not cookie_path:
        return {"success": False, "error": "IG_LOGIN_REQUIRED", "platform": "instagram"}

    shortcode = _shortcode(url)
    if not shortcode:
        return {"success": False, "error": "BAD_URL", "platform": "instagram"}

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
        ),
        "X-IG-App-ID": "936619743392459",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": f"https://www.instagram.com/p/{shortcode}/",
        "Cookie": _cookie_header(cookie_path),
    }

    media_id = _shortcode_to_media_id(shortcode)
    api = f"https://www.instagram.com/api/v1/media/{media_id}/info/"

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(api, headers=headers)
            if resp.status_code != 200:
                return {
                    "success": False,
                    "error": "IG_API_FAILED",
                    "error_message": f"HTTP {resp.status_code}",
                    "platform": "instagram",
                }
            data = resp.json()
    except Exception as e:
        return {
            "success": False,
            "error": "IG_API_FAILED",
            "error_message": str(e)[:300],
            "platform": "instagram",
        }

    items = data.get("items") or []
    if not items:
        return {"success": False, "error": "IG_NO_MEDIA", "platform": "instagram"}

    item = items[0]
    media_url = None
    ext = "mp4"
    media_kind = "video"

    if item.get("video_versions"):
        media_url = max(item["video_versions"], key=lambda v: v.get("width", 0)).get("url")
    elif item.get("image_versions2"):
        imgs = item["image_versions2"].get("candidates") or []
        if imgs:
            media_url = max(imgs, key=lambda v: v.get("width", 0)).get("url")
            ext = "jpg"
            media_kind = "photo"
    elif item.get("carousel_media"):
        for slide in item["carousel_media"]:
            if slide.get("video_versions"):
                media_url = max(slide["video_versions"], key=lambda v: v.get("width", 0)).get("url")
                break
            imgs = slide.get("image_versions2", {}).get("candidates") or []
            if imgs and not media_url:
                media_url = max(imgs, key=lambda v: v.get("width", 0)).get("url")
                ext = "jpg"
                media_kind = "photo"

    if not media_url:
        return {"success": False, "error": "IG_NO_MEDIA", "platform": "instagram"}

    dest = config.DOWNLOAD_DIR / f"{job_id}.{ext}"
    try:
        _download_file(media_url, dest)
    except Exception as e:
        return {
            "success": False,
            "error": "IG_DOWNLOAD_FAILED",
            "error_message": str(e)[:300],
            "platform": "instagram",
        }

    user = item.get("user") or {}
    caption = item.get("caption") or {}
    return {
        "success": True,
        "platform": "instagram",
        "original_url": url,
        "file_path": str(dest),
        "file_size": dest.stat().st_size,
        "title": (caption.get("text") or f"Instagram {shortcode}")[:200],
        "uploader": user.get("username") or "",
        "duration": int(item.get("video_duration") or 0),
        "width": item.get("original_width"),
        "height": item.get("original_height"),
        "thumbnail": "",
        "view_count": item.get("play_count") or item.get("view_count"),
        "id": shortcode,
        "job_id": job_id,
        "media_kind": media_kind,
    }


def download_instagram_ytdlp(url: str, job_id: str) -> dict:
    cookie_path = get_instagram_cookie_path()
    outtmpl = str(config.DOWNLOAD_DIR / f"{job_id}.%(ext)s")
    opts = {
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
        "retries": 3,
        "socket_timeout": 30,
    }
    if cookie_path:
        opts["cookiefile"] = str(cookie_path)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                return {"success": False, "error": "NO_INFO", "platform": "instagram"}
            if info.get("_type") == "playlist" and info.get("entries"):
                info = info["entries"][0]
            file_path = Path(ydl.prepare_filename(info))
            if not file_path.exists():
                candidates = list(config.DOWNLOAD_DIR.glob(f"{job_id}.*"))
                file_path = candidates[0] if candidates else file_path
            if not file_path.exists():
                return {"success": False, "error": "FILE_MISSING", "platform": "instagram"}
            return {
                "success": True,
                "platform": "instagram",
                "original_url": url,
                "file_path": str(file_path),
                "file_size": file_path.stat().st_size,
                "title": info.get("title") or "",
                "uploader": info.get("uploader") or "",
                "duration": int(info.get("duration") or 0),
                "width": info.get("width"),
                "height": info.get("height"),
                "thumbnail": info.get("thumbnail") or "",
                "view_count": info.get("view_count"),
                "id": info.get("id") or "",
                "job_id": job_id,
            }
    except Exception as e:
        msg = str(e)
        if "login required" in msg.lower() or "not available" in msg.lower():
            return {"success": False, "error": "IG_LOGIN_REQUIRED", "error_message": msg[:300], "platform": "instagram"}
        return {"success": False, "error": "DOWNLOAD_FAILED", "error_message": msg[:500], "platform": "instagram"}


def download_instagram_auto(url: str, job_id: str | None = None) -> dict:
    jid = job_id or uuid.uuid4().hex[:12]
    result = download_instagram(url, jid)
    if result.get("success"):
        result["job_id"] = jid
        return result
    if result.get("error") != "IG_LOGIN_REQUIRED":
        ytdlp_result = download_instagram_ytdlp(url, jid)
        if ytdlp_result.get("success"):
            ytdlp_result["job_id"] = jid
            return ytdlp_result
    return result
