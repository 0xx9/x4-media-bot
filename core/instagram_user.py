import re
import time
import uuid
from pathlib import Path

import httpx

import config
from core.instagram import _cookie_header, _download_file
from core.instagram_cookies import get_instagram_cookie_path

IG_USERNAME_RE = re.compile(r"^@?([A-Za-z0-9._]{1,30})$")


def parse_instagram_username(text: str) -> str | None:
    text = (text or "").strip()
    if not text or " " in text or "/" in text:
        return None
    if text.startswith("@"):
        text = text[1:]
    if not text or text.startswith("http"):
        return None
    if not IG_USERNAME_RE.match("@" + text):
        return None
    return text.lower()


def _api_headers(referer: str = "https://www.instagram.com/") -> dict | None:
    cookie_path = get_instagram_cookie_path()
    if not cookie_path:
        return None
    cookie_raw = _cookie_header(cookie_path)
    csrf = ""
    for part in cookie_raw.split("; "):
        if part.startswith("csrftoken="):
            csrf = part.split("=", 1)[1]
            break
    return {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
        ),
        "X-IG-App-ID": "936619743392459",
        "X-ASBD-ID": "129477",
        "X-Requested-With": "XMLHttpRequest",
        "X-CSRFToken": csrf,
        "Referer": referer,
        "Cookie": cookie_raw,
    }


_PROFILE_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL = 300
_LAST_IG_CALL = 0.0
_MIN_IG_GAP = 2.0


def _throttle() -> None:
    global _LAST_IG_CALL
    wait = _MIN_IG_GAP - (time.monotonic() - _LAST_IG_CALL)
    if wait > 0:
        time.sleep(wait)
    _LAST_IG_CALL = time.monotonic()


def _get_json(url: str, referer: str = "https://www.instagram.com/", retries: int = 2) -> dict:
    headers = _api_headers(referer)
    if not headers:
        return {"ok": False, "error": "IG_LOGIN_REQUIRED"}
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        for attempt in range(retries + 1):
            _throttle()
            resp = client.get(url, headers=headers)
            if resp.status_code == 404:
                return {"ok": False, "error": "IG_USER_NOT_FOUND"}
            if resp.status_code == 429:
                if attempt < retries:
                    time.sleep(5 * (attempt + 1))
                    continue
                return {"ok": False, "error": "IG_RATE_LIMIT"}
            if resp.status_code != 200:
                return {"ok": False, "error": "IG_API_FAILED", "message": f"HTTP {resp.status_code}"}
            try:
                return {"ok": True, "data": resp.json()}
            except Exception as e:
                return {"ok": False, "error": "IG_API_FAILED", "message": str(e)[:200]}
    return {"ok": False, "error": "IG_RATE_LIMIT"}


def _profile_from_html(username: str) -> dict | None:
    headers = _api_headers(f"https://www.instagram.com/{username}/")
    if not headers:
        return None
    headers["Accept"] = "text/html"
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        _throttle()
        resp = client.get(f"https://www.instagram.com/{username}/", headers=headers)
        if resp.status_code != 200:
            return None
        html = resp.text
        m = re.search(r'"user_id":"(\d+)"', html)
        if not m:
            return None
        user_id = m.group(1)
        uname = username
        um = re.search(r'"username":"([^"]+)"', html)
        if um:
            uname = um.group(1)
        name_m = re.search(r'"full_name":"([^"]*)"', html)
        bio_m = re.search(r'"biography":"([^"]*)"', html)
        pic_m = re.search(r'"profile_pic_url_hd":"([^"]+)"', html) or re.search(r'"profile_pic_url":"([^"]+)"', html)
        priv_m = re.search(r'"is_private":(true|false)', html)
        return {
            "success": True,
            "username": uname,
            "full_name": (name_m.group(1) if name_m else "").encode().decode("unicode_escape"),
            "biography": (bio_m.group(1) if bio_m else "").encode().decode("unicode_escape"),
            "user_id": user_id,
            "followers": None,
            "following": None,
            "posts": None,
            "is_private": priv_m.group(1) == "true" if priv_m else False,
            "profile_pic_url": (pic_m.group(1) if pic_m else "").replace("\\u0026", "&"),
            "highlights": [],
        }


def fetch_user_profile(username: str) -> dict:
    username = username.lower().strip().lstrip("@")
    cached = _PROFILE_CACHE.get(username)
    if cached and time.monotonic() - cached[0] < _CACHE_TTL:
        return cached[1]

    url = f"https://www.instagram.com/api/v1/users/web_profile_info/?username={username}"
    res = _get_json(url, referer=f"https://www.instagram.com/{username}/")
    if not res.get("ok"):
        if res.get("error") == "IG_RATE_LIMIT":
            fallback = _profile_from_html(username)
            if fallback:
                _PROFILE_CACHE[username] = (time.monotonic(), fallback)
                return fallback
        return {"success": False, **res}

    user = (res["data"].get("data") or {}).get("user") or {}
    if not user:
        return {"success": False, "error": "IG_USER_NOT_FOUND"}

    highlights = []
    for edge in (user.get("edge_highlight_reels") or {}).get("edges") or []:
        node = edge.get("node") or {}
        if node.get("id"):
            highlights.append({
                "id": node["id"],
                "title": (node.get("title") or "Highlight").strip(),
                "cover": ((node.get("cover_media") or {}).get("thumbnail_src") or ""),
            })

    pic = (user.get("profile_pic_url_hd") or user.get("profile_pic_url") or "")
    profile = {
        "success": True,
        "username": user.get("username") or username,
        "full_name": user.get("full_name") or "",
        "biography": user.get("biography") or "",
        "user_id": str(user.get("id") or ""),
        "followers": (user.get("edge_followed_by") or {}).get("count"),
        "following": (user.get("edge_follow") or {}).get("count"),
        "posts": (user.get("edge_owner_to_timeline_media") or {}).get("count"),
        "is_private": bool(user.get("is_private")),
        "profile_pic_url": pic,
        "highlights": highlights,
    }
    _PROFILE_CACHE[username] = (time.monotonic(), profile)
    return profile


def _media_from_item(item: dict) -> tuple[str | None, str, str]:
    if item.get("video_versions"):
        url = max(item["video_versions"], key=lambda v: v.get("width", 0)).get("url")
        return url, "mp4", "video"
    imgs = (item.get("image_versions2") or {}).get("candidates") or []
    if imgs:
        url = max(imgs, key=lambda v: v.get("width", 0)).get("url")
        return url, "jpg", "photo"
    return None, "jpg", "photo"


def _download_media_item(item: dict, job_id: str, title: str) -> dict | None:
    media_url, ext, kind = _media_from_item(item)
    if not media_url:
        return None
    dest = config.DOWNLOAD_DIR / f"{job_id}.{ext}"
    try:
        _download_file(media_url, dest)
    except Exception:
        return None
    return {
        "success": True,
        "file_path": str(dest),
        "file_size": dest.stat().st_size,
        "media_kind": kind,
        "title": title,
        "job_id": job_id,
        "platform": "instagram",
    }


def download_user_stories(user_id: str, username: str) -> dict:
    url = f"https://www.instagram.com/api/v1/feed/user/{user_id}/story/"
    res = _get_json(url, referer=f"https://www.instagram.com/{username}/")
    if not res.get("ok"):
        return {"success": False, **res}

    reel = (res["data"].get("reel") or {})
    items = reel.get("items") or []
    if not items:
        return {"success": False, "error": "IG_NO_STORIES"}

    downloaded = []
    for i, item in enumerate(items):
        jid = uuid.uuid4().hex[:10]
        got = _download_media_item(item, jid, f"@{username} story {i+1}")
        if got:
            downloaded.append(got)

    if not downloaded:
        return {"success": False, "error": "IG_DOWNLOAD_FAILED"}

    return {"success": True, "items": downloaded, "count": len(downloaded), "platform": "instagram"}


def download_highlight(highlight_id: str, title: str, username: str) -> dict:
    url = f"https://www.instagram.com/api/v1/feed/reels_media/?reel_ids={highlight_id}"
    res = _get_json(url, referer=f"https://www.instagram.com/{username}/")
    if not res.get("ok"):
        return {"success": False, **res}

    reels = res["data"].get("reels") or {}
    reel = reels.get(highlight_id) or {}
    items = reel.get("items") or []
    if not items:
        return {"success": False, "error": "IG_HIGHLIGHT_EMPTY"}

    downloaded = []
    for i, item in enumerate(items):
        jid = uuid.uuid4().hex[:10]
        got = _download_media_item(item, jid, f"@{username} · {title} ({i+1})")
        if got:
            downloaded.append(got)

    if not downloaded:
        return {"success": False, "error": "IG_DOWNLOAD_FAILED"}

    return {
        "success": True,
        "items": downloaded,
        "count": len(downloaded),
        "title": title,
        "platform": "instagram",
    }


def download_profile_photo(username: str, profile_pic_url: str) -> dict:
    if not profile_pic_url:
        return {"success": False, "error": "IG_NO_PHOTO"}
    jid = uuid.uuid4().hex[:10]
    dest = config.DOWNLOAD_DIR / f"{jid}.jpg"
    try:
        _download_file(profile_pic_url, dest)
    except Exception as e:
        return {"success": False, "error": "IG_DOWNLOAD_FAILED", "error_message": str(e)[:200]}
    return {
        "success": True,
        "file_path": str(dest),
        "job_id": jid,
        "media_kind": "photo",
        "platform": "instagram",
    }
