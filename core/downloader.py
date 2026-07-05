import asyncio
import uuid
import time
from pathlib import Path

import yt_dlp

import config
from core.platforms import detect_platform
from core.instagram_cookies import get_instagram_cookie_path

BEST_VIDEO_FORMAT = (
    "bestvideo[ext=mp4][vcodec^=avc1]+bestaudio[ext=m4a]/"
    "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
    "bestvideo+bestaudio/best[ext=mp4]/best"
)

BEST_AUDIO_FORMAT = "bestaudio/best"


def _youtube_opts(media_format: str) -> dict:
    if media_format == "audio":
        return {
            "format": BEST_AUDIO_FORMAT,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }
    return {
        "format": BEST_VIDEO_FORMAT,
        "merge_output_format": "mp4",
    }


PLATFORM_OPTS = {
    "youtube": _youtube_opts("video"),
    "instagram": {
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
    },
    "tiktok": {
        "format": "best[ext=mp4]/best",
        "merge_output_format": "mp4",
    },
    "twitter": {
        "format": "best[ext=mp4]/bestvideo+bestaudio/best",
        "merge_output_format": "mp4",
    },
}


def _base_opts(platform: str, outtmpl: str, progress_hook=None, media_format: str = "video") -> dict:
    opts = {
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 4,
        "nocheckcertificate": True,
        "prefer_ffmpeg": True,
        "geo_bypass": True,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]

    cookie_path = None
    if platform == "instagram":
        cookie_path = get_instagram_cookie_path()
    elif platform == "twitter":
        tw = config.BASE_DIR / "data" / "twitter_cookies.txt"
        legacy_tw = Path("/root/telegram-downloader-bot/twitter_cookies.txt")
        if tw.exists():
            cookie_path = tw
        elif legacy_tw.exists():
            cookie_path = legacy_tw
    if cookie_path:
        opts["cookiefile"] = str(cookie_path)

    if platform == "youtube":
        opts.update(_youtube_opts(media_format))
    else:
        opts.update(PLATFORM_OPTS.get(platform, PLATFORM_OPTS["youtube"]))
    return opts


def _info_to_result(info: dict, file_path: Path, platform: str, original_url: str, media_format: str = "video") -> dict:
    ext = file_path.suffix.lower().lstrip(".")
    if media_format == "audio" or ext in ("mp3", "m4a", "opus", "ogg"):
        media_kind = "audio"
    elif ext in ("jpg", "jpeg", "png", "webp"):
        media_kind = "photo"
    else:
        media_kind = "video"
    return {
        "success": True,
        "platform": platform,
        "original_url": original_url,
        "file_path": str(file_path),
        "file_size": file_path.stat().st_size if file_path.exists() else 0,
        "title": info.get("title") or "",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": int(info.get("duration") or 0),
        "width": info.get("width"),
        "height": info.get("height"),
        "thumbnail": info.get("thumbnail") or "",
        "view_count": info.get("view_count"),
        "id": info.get("id") or "",
        "media_kind": media_kind,
        "media_format": media_format,
    }


def _download_sync(url: str, platform: str, job_id: str, progress_callback=None, media_format: str = "video") -> dict:
    outtmpl = str(config.DOWNLOAD_DIR / f"{job_id}.%(ext)s")
    last_pct = {"v": -1}

    def hook(d):
        if not progress_callback:
            return
        status = d.get("status")
        pct = None
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            if total:
                pct = min(99, int(done * 100 / total))
            else:
                frag = d.get("fragment_index")
                frag_count = d.get("fragment_count")
                if frag and frag_count:
                    pct = min(99, int(frag * 100 / frag_count))
        elif status == "finished":
            pct = 100
        if pct is None or pct == last_pct["v"]:
            return
        last_pct["v"] = pct
        progress_callback(pct)

    opts = _base_opts(platform, outtmpl, hook, media_format)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                return {"success": False, "error": "NO_INFO", "platform": platform}
            if info.get("_type") == "playlist" and info.get("entries"):
                info = info["entries"][0]
            file_path = Path(ydl.prepare_filename(info))
            if not file_path.exists():
                candidates = list(config.DOWNLOAD_DIR.glob(f"{job_id}.*"))
                file_path = candidates[0] if candidates else file_path
            if not file_path.exists():
                return {"success": False, "error": "FILE_MISSING", "platform": platform}
            return _info_to_result(info, file_path, platform, url, media_format)
    except Exception as e:
        return {
            "success": False,
            "error": "DOWNLOAD_FAILED",
            "error_message": str(e)[:500],
            "platform": platform,
        }


def _metadata_sync(url: str, platform: str) -> dict:
    opts = _base_opts(platform, "/tmp/%(id)s.%(ext)s")
    opts["skip_download"] = True
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                return {"success": False}
            return {
                "success": True,
                "title": info.get("title") or "",
                "uploader": info.get("uploader") or "",
                "duration": int(info.get("duration") or 0),
                "view_count": info.get("view_count"),
                "thumbnail": info.get("thumbnail") or "",
                "platform": platform,
            }
    except Exception as e:
        return {"success": False, "error_message": str(e)[:300]}


def _search_sync(query: str, limit: int = 8) -> list[dict]:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": True,
        "noplaylist": True,
        "socket_timeout": 20,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
        entries = info.get("entries") or []
        results = []
        for e in entries:
            if not e:
                continue
            vid = e.get("id")
            if not vid:
                continue
            results.append(
                {
                    "id": vid,
                    "title": (e.get("title") or "Video").strip(),
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "duration": int(e.get("duration") or 0),
                    "uploader": e.get("uploader") or e.get("channel") or "",
                }
            )
        return results


async def fetch_metadata(url: str) -> dict:
    platform = detect_platform(url) or "youtube"
    return await asyncio.to_thread(_metadata_sync, url, platform)


async def download_url(url: str, progress_callback=None, media_format: str = "video") -> dict:
    platform = detect_platform(url)
    if not platform:
        return {"success": False, "error": "UNSUPPORTED", "platform": "unknown"}
    job_id = uuid.uuid4().hex[:12]

    if platform == "instagram":
        from core.instagram import download_instagram_auto
        result = await asyncio.to_thread(download_instagram_auto, url, job_id)
        return result

    result = await asyncio.to_thread(_download_sync, url, platform, job_id, progress_callback, media_format)
    result["job_id"] = job_id
    return result


async def search_youtube(query: str, limit: int = 8) -> list[dict]:
    return await asyncio.to_thread(_search_sync, query, limit)


def cleanup_files(job_id: str | None = None, file_path: str | None = None) -> None:
    targets: set[Path] = set()
    if file_path:
        p = Path(file_path)
        targets.add(p)
        targets.update(config.DOWNLOAD_DIR.glob(f"{p.stem}*"))
    if job_id:
        targets.update(config.DOWNLOAD_DIR.glob(f"{job_id}*"))
    for path in targets:
        if not path.is_file():
            continue
        try:
            path.unlink()
        except OSError:
            pass


def cleanup_download_dir(max_age_seconds: int = 3600) -> int:
    """Remove stale downloads left on disk."""
    removed = 0
    now = time.time()
    for path in config.DOWNLOAD_DIR.iterdir():
        if not path.is_file():
            continue
        try:
            if now - path.stat().st_mtime > max_age_seconds:
                path.unlink()
                removed += 1
        except OSError:
            pass
    return removed

