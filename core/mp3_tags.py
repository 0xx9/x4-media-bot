import re
import uuid
from pathlib import Path

import httpx

import config

try:
    from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TPUB, ID3NoHeaderError
    from mutagen.mp3 import MP3
except ImportError:  # pragma: no cover
    APIC = ID3 = TALB = TIT2 = TPE1 = TPUB = ID3NoHeaderError = MP3 = None


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned.lower().endswith(".mp3"):
        cleaned = cleaned[:-4]
    if not cleaned:
        cleaned = "audio"
    return cleaned[:max_len]


def default_filename(title: str, job_id: str) -> str:
    return sanitize_filename(title or job_id)


def cover_path_for(job_id: str, *, custom: bool = False) -> Path:
    suffix = "cover_custom" if custom else "cover"
    return config.DOWNLOAD_DIR / f"{job_id}_{suffix}.jpg"


def download_cover(url: str, dest: Path) -> Path | None:
    if not url:
        return None
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    }
    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            content_type = (resp.headers.get("content-type") or "").lower()
            if "png" in content_type:
                dest = dest.with_suffix(".png")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(resp.content)
            return dest
    except Exception:
        return None


def read_mp3_tags(file_path: str | Path, job_id: str) -> dict:
    path = Path(file_path)
    result = {
        "title": "",
        "artist": "",
        "album": "",
        "publisher": "",
        "filename": sanitize_filename(path.stem),
        "cover_path": None,
        "duration": 0,
    }
    if MP3 is None or not path.exists():
        if not result["title"]:
            result["title"] = path.stem
        return result

    try:
        try:
            audio = MP3(path, ID3=ID3)
        except ID3NoHeaderError:
            audio = MP3(path)
    except Exception:
        result["title"] = path.stem
        return result

    tags = audio.tags
    if tags is not None:
        result["title"] = _frame_text(tags, "TIT2")
        result["artist"] = _frame_text(tags, "TPE1")
        result["album"] = _frame_text(tags, "TALB")
        result["publisher"] = _frame_text(tags, "TPUB")
        cover = _extract_cover(tags, job_id)
        if cover:
            result["cover_path"] = str(cover)

    if audio.info and getattr(audio.info, "length", None):
        result["duration"] = int(audio.info.length)

    if not result["title"]:
        result["title"] = path.stem
    if not result["filename"]:
        result["filename"] = default_filename(result["title"], job_id)
    return result


def _frame_text(tags, frame_id: str) -> str:
    if frame_id not in tags:
        return ""
    frame = tags[frame_id]
    text = getattr(frame, "text", None)
    if isinstance(text, list):
        return str(text[0]).strip() if text else ""
    if text is not None:
        return str(text).strip()
    return str(frame).strip()


def _extract_cover(tags, job_id: str) -> Path | None:
    for key in tags.keys():
        if not str(key).startswith("APIC"):
            continue
        apic = tags[key]
        data = getattr(apic, "data", None)
        if not data:
            continue
        mime = (getattr(apic, "mime", None) or "image/jpeg").lower()
        ext = ".png" if "png" in mime else ".jpg"
        dest = config.DOWNLOAD_DIR / f"{job_id}_cover{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest
    return None


def apply_mp3_tags(
    file_path: str | Path,
    *,
    title: str = "",
    artist: str = "",
    album: str = "",
    publisher: str = "",
    cover_path: str | Path | None = None,
) -> Path:
    path = Path(file_path)
    if MP3 is None:
        return path

    try:
        audio = MP3(path, ID3=ID3)
    except ID3NoHeaderError:
        audio = MP3(path)
        audio.add_tags()

    if audio.tags is None:
        audio.add_tags()

    tags = audio.tags
    for frame in ("TIT2", "TPE1", "TALB", "TPUB"):
        tags.delall(frame)
    tags.delall("APIC")

    if title:
        tags.add(TIT2(encoding=3, text=title[:200]))
    if artist:
        tags.add(TPE1(encoding=3, text=artist[:200]))
    if album:
        tags.add(TALB(encoding=3, text=album[:200]))
    if publisher:
        tags.add(TPUB(encoding=3, text=publisher[:200]))

    if cover_path:
        cover = Path(cover_path)
        if cover.exists():
            mime = "image/png" if cover.suffix.lower() == ".png" else "image/jpeg"
            tags.add(
                APIC(
                    encoding=3,
                    mime=mime,
                    type=3,
                    desc="Cover",
                    data=cover.read_bytes(),
                )
            )

    audio.save()
    return path


def rename_mp3(file_path: str | Path, filename: str) -> Path:
    src = Path(file_path)
    if not src.exists():
        return src
    safe = sanitize_filename(filename)
    dest = src.with_name(f"{safe}.mp3")
    if dest.resolve() == src.resolve():
        return src
    if dest.exists():
        dest = src.with_name(f"{safe}_{uuid.uuid4().hex[:6]}.mp3")
    return src.rename(dest)
