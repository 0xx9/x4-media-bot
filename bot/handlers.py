import asyncio
import html
import logging
import time
import uuid
from pathlib import Path

import config
from api.telegram import TelegramAPI
from bot.admin import AdminPanel
from bot.forward import ForwardRelay
from bot.keyboards import mp3_editor_keyboard, search_keyboard, start_keyboard, youtube_format_keyboard
from bot.texts import fmt_duration, fmt_views, media_caption, t
from core.downloader import cleanup_files, download_url, fetch_metadata, search_youtube
from core.mp3_tags import apply_mp3_tags, cover_path_for, default_filename, download_cover, read_mp3_tags, rename_mp3, sanitize_filename
from core.platforms import detect_platform, extract_url, is_probable_search
from db.store import Store

logger = logging.getLogger("emarati.handlers")


class BotHandlers:
    def __init__(self, api: TelegramAPI, store: Store) -> None:
        self.api = api
        self.store = store
        self._search_cache: dict[str, dict] = {}
        self._yt_choice_cache: dict[str, dict] = {}
        self._mp3_edit_cache: dict[str, dict] = {}
        self._mp3_msg_index: dict[str, str] = {}
        self._user_locks: dict[int, asyncio.Lock] = {}
        self._sem = asyncio.Semaphore(config.MAX_CONCURRENT_DOWNLOADS)
        self.admin = AdminPanel(api, store)
        self.forward = ForwardRelay(api, store)

    async def _deny_admin(self, chat_id: int, user: dict) -> None:
        await self.api.send_message(chat_id, t("ar", "admin_access_denied"))

    def _lock(self, user_id: int) -> asyncio.Lock:
        if user_id not in self._user_locks:
            self._user_locks[user_id] = asyncio.Lock()
        return self._user_locks[user_id]

    def _locale(self, user_id: int) -> str:
        return self.store.get_locale(user_id)

    def _user_forward_mode(self, user_id: int) -> bool:
        return not self.store.is_admin(user_id) and self.store.is_forward_enabled()

    async def _send_welcome(self, chat_id: int, locale: str) -> None:
        text = t(locale, "welcome")
        keyboard = start_keyboard()
        if config.START_GIF_URL:
            try:
                await self.api.send_animation_url(
                    chat_id,
                    config.START_GIF_URL,
                    caption=text,
                    reply_markup=keyboard,
                )
                return
            except Exception:
                logger.exception("start gif send failed")
        await self.api.send_message(chat_id, text, reply_markup=keyboard)

    def _youtube_caption(self, locale: str, meta: dict, *, extra: str = "") -> str:
        title = html.escape(meta.get("title") or "—")
        uploader = html.escape(meta.get("uploader") or "—")
        duration = fmt_duration(meta.get("duration") or 0)
        views = fmt_views(meta.get("view_count"))
        body = t(locale, "details", title=title, uploader=uploader, duration=duration, views=views)
        if extra:
            body = f"{body}\n\n{extra}"
        return body

    async def handle_update(self, update: dict) -> None:
        if "callback_query" in update:
            await self._on_callback(update["callback_query"])
            return
        if "message" not in update:
            return
        await self._on_message(update["message"])

    async def _on_message(self, msg: dict) -> None:
        user = msg.get("from") or {}
        user_id = user.get("id")
        chat_id = msg["chat"]["id"]
        if not user_id:
            return

        if self.store.is_admin(user_id) and await self.forward.handle_admin_reply(msg):
            return

        if self._user_forward_mode(user_id):
            fwd_text = (msg.get("text") or "").strip()
            if not fwd_text.startswith("/admin"):
                await self.forward.relay_to_admins(msg, notify_user=False)

        text = (msg.get("text") or "").strip()
        if text:
            if await self._handle_mp3_photo(msg):
                return
            await self._on_text(msg)
            return

        if await self._handle_mp3_photo(msg):
            return

        if await self._handle_uploaded_mp3(msg):
            return

    async def _on_text(self, msg: dict) -> None:
        user = msg.get("from") or {}
        user_id = user.get("id")
        chat_id = msg["chat"]["id"]
        text = (msg.get("text") or "").strip()
        if not user_id or not text:
            return

        if text.startswith("/admin") or text == "/admin":
            if not self.store.is_admin(user_id):
                await self._deny_admin(chat_id, user)
                return
            self.store.touch_admin(user)
            self.admin.clear_state(user_id)
            await self.admin.show_menu(chat_id, user_id)
            return

        if text.startswith("/start") or text.startswith("/cancel"):
            if str(user_id) in self._mp3_edit_cache:
                await self._cleanup_mp3_pending(str(user_id))
                await self.api.send_message(chat_id, t(self._locale(user_id), "mp3_cancelled"))
            if self.admin.clear_state(user_id):
                await self.api.send_message(chat_id, t("ar", "admin_action_cancelled"))
            if text.startswith("/start"):
                self.store.touch_user(user)
                locale = self._locale(user_id)
                await self._send_welcome(chat_id, locale)
            return

        if await self._handle_mp3_text(chat_id, user_id, text):
            return

        if self.store.is_admin(user_id) and await self.admin.handle_text(chat_id, user_id, text):
            return

        if text.startswith("/stats") and self.store.is_admin(user_id):
            stats = self.store.stats_summary()
            await self.api.send_message(
                chat_id,
                t("ar", "admin_stats", users=stats["total_users"], downloads=stats["total_downloads"], today=stats["today_downloads"], rate=stats["success_rate"]),
            )
            return

        self.store.touch_user(user)
        if self.store.is_admin(user_id):
            self.store.touch_admin(user)
        locale = self._locale(user_id)

        url = extract_url(text)
        if url:
            platform = detect_platform(url)
            if not platform:
                await self.api.send_message(chat_id, t(locale, "unsupported"))
                return
            self.store.log_request(user_id=user_id, req_type="url", content=url, platform=platform or "")
            if platform == "youtube":
                await self._show_youtube_picker(
                    chat_id=chat_id,
                    user_id=user_id,
                    url=url,
                    locale=locale,
                    reply_to=msg.get("message_id"),
                )
                return
            await self._process_download(
                chat_id=chat_id,
                user_id=user_id,
                url=url,
                locale=locale,
                reply_to=msg.get("message_id"),
            )
            return

        if is_probable_search(text):
            self.store.log_request(user_id=user_id, req_type="search", content=text, platform="youtube")
            status = await self.api.send_message(chat_id, t(locale, "searching"))
            try:
                results = await asyncio.wait_for(search_youtube(text, limit=8), timeout=15)
            except Exception:
                results = []
            if not results:
                await self.api.edit_message_text(chat_id, status["message_id"], t(locale, "failed"))
                return
            self._search_cache[str(user_id)] = {"query": text, "results": results, "user_id": user_id, "t": time.monotonic()}
            await self.api.edit_message_text(
                chat_id,
                status["message_id"],
                f"{t(locale, 'search_title', query=html.escape(text))}\n{t(locale, 'pick_video')}",
                reply_markup=search_keyboard(results, page=0),
            )
            return

    async def _on_callback(self, cb: dict) -> None:
        data = cb.get("data") or ""
        user = cb.get("from") or {}
        user_id = user.get("id")
        msg = cb.get("message") or {}
        chat_id = msg.get("chat", {}).get("id")
        message_id = msg.get("message_id")
        if not user_id or not chat_id:
            return

        await self.api.answer_callback_query(cb["id"])

        if data.startswith("mp3:"):
            if await self._handle_mp3_callback(chat_id, message_id, user_id, data):
                return

        if data.startswith("adm:"):
            if not self.store.is_admin(user_id):
                await self.api.send_message(chat_id, t("ar", "admin_access_denied"))
                return
            if await self.admin.handle_callback(chat_id, message_id, user_id, data):
                return

        if data in ("yt:mp4", "yt:mp3"):
            locale = self._locale(user_id)
            pending = self._yt_choice_cache.get(str(user_id))
            if not pending:
                await self.api.send_message(chat_id, t(locale, "failed"))
                return
            media_format = "video" if data == "yt:mp4" else "audio"
            await self._process_download(
                chat_id=chat_id,
                user_id=user_id,
                url=pending["url"],
                locale=locale,
                reply_to=pending.get("reply_to"),
                status_message_id=message_id,
                status_is_photo=bool(msg.get("photo")),
                meta=pending.get("meta") or {},
                media_format=media_format,
            )
            return

        cache = self._search_cache.get(str(user_id))
        if not cache:
            return
        results = cache.get("results") or []

        if data.startswith("sp:"):
            page = int(data.split(":", 1)[1])
            locale = self._locale(user_id)
            query = html.escape(cache.get("query") or "")
            await self.api.edit_message_text(
                chat_id,
                message_id,
                f"{t(locale, 'search_title', query=query)}\n{t(locale, 'pick_video')}",
                reply_markup=search_keyboard(results, page=page),
            )
            return

        if data.startswith("dl:"):
            idx = int(data.split(":", 1)[1])
            if idx < 0 or idx >= len(results):
                return
            item = results[idx]
            await self._show_youtube_picker(
                chat_id=chat_id,
                user_id=user_id,
                url=item["url"],
                locale=self._locale(user_id),
                reply_to=message_id,
            )
            return

    async def _show_youtube_picker(
        self,
        *,
        chat_id: int,
        user_id: int,
        url: str,
        locale: str,
        reply_to: int | None = None,
    ) -> None:
        status = await self.api.send_message(chat_id, t(locale, "fetching_info"), reply_to_message_id=reply_to)
        meta = await fetch_metadata(url)
        try:
            await self.api.delete_message(chat_id, status["message_id"])
        except Exception:
            pass

        if not meta.get("success"):
            await self.api.send_message(chat_id, t(locale, "failed"), reply_to_message_id=reply_to)
            return

        caption = self._youtube_caption(locale, meta, extra=t(locale, "pick_format"))
        keyboard = youtube_format_keyboard(locale)
        thumbnail = meta.get("thumbnail") or ""

        self._yt_choice_cache[str(user_id)] = {
            "url": url,
            "meta": meta,
            "reply_to": reply_to,
            "t": time.monotonic(),
        }

        try:
            if thumbnail:
                await self.api.send_photo_url(
                    chat_id,
                    thumbnail,
                    caption=caption,
                    reply_markup=keyboard,
                    reply_to_message_id=reply_to,
                )
                return
        except Exception:
            logger.exception("thumbnail send failed")

        await self.api.send_message(chat_id, caption, reply_markup=keyboard, reply_to_message_id=reply_to)

    async def _update_progress(
        self,
        *,
        chat_id: int,
        message_id: int,
        is_photo: bool,
        locale: str,
        detail: str,
        pct: int,
    ) -> None:
        text = f"{detail}\n\n{t(locale, 'downloading', pct=f'{pct}%')}" if detail else t(locale, "downloading", pct=f"{pct}%")
        try:
            if is_photo:
                await self.api.edit_message_caption(chat_id, message_id, text, reply_markup=None)
            else:
                await self.api.edit_message_text(chat_id, message_id, text)
        except Exception:
            pass

    async def _process_download(
        self,
        *,
        chat_id: int,
        user_id: int,
        url: str,
        locale: str,
        reply_to: int | None = None,
        status_message_id: int | None = None,
        status_is_photo: bool = False,
        meta: dict | None = None,
        media_format: str = "video",
    ) -> None:
        async with self._lock(user_id):
            started = time.monotonic()
            platform = detect_platform(url) or "unknown"
            detail = ""
            if meta and meta.get("success"):
                detail = self._youtube_caption(locale, meta)
            elif platform == "youtube":
                fetched = await fetch_metadata(url)
                if fetched.get("success"):
                    detail = self._youtube_caption(locale, fetched)
                    meta = fetched

            status_id = status_message_id
            is_photo = status_is_photo
            if not status_id:
                status = await self.api.send_message(chat_id, t(locale, "downloading", pct="0%"))
                status_id = status["message_id"]
                is_photo = False
            else:
                await self._update_progress(
                    chat_id=chat_id,
                    message_id=status_id,
                    is_photo=is_photo,
                    locale=locale,
                    detail=detail,
                    pct=0,
                )

            job_id = None
            file_path = None
            loop = asyncio.get_running_loop()
            last_pct = {"v": -1, "t": 0.0}

            def on_progress(pct: int) -> None:
                now = time.monotonic()
                if pct < 100 and pct == last_pct["v"]:
                    return
                if pct < 100 and now - last_pct["t"] < 0.8:
                    return
                last_pct["v"] = pct
                last_pct["t"] = now
                loop.call_soon_threadsafe(
                    lambda p=pct: asyncio.create_task(
                        self._update_progress(
                            chat_id=chat_id,
                            message_id=status_id,
                            is_photo=is_photo,
                            locale=locale,
                            detail=detail,
                            pct=p,
                        )
                    )
                )

            async with self._sem:
                result = await download_url(url, progress_callback=on_progress, media_format=media_format)
                job_id = result.get("job_id")
                file_path = result.get("file_path")

            elapsed_ms = int((time.monotonic() - started) * 1000)

            if not result.get("success"):
                err_code = result.get("error", "")
                err = html.escape(result.get("error_message") or result.get("error") or "error")
                self.store.log_download(
                    user_id=user_id,
                    platform=platform,
                    url=url,
                    title=result.get("title") or "",
                    success=False,
                    duration_ms=elapsed_ms,
                    error=err_code or err,
                )
                fail_text = f"{t(locale, 'failed')}\n<code>{err}</code>"
                if err_code == "IG_LOGIN_REQUIRED":
                    fail_text = t(locale, "ig_login")
                try:
                    if is_photo:
                        await self.api.edit_message_caption(chat_id, status_id, fail_text, reply_markup=None)
                    else:
                        await self.api.edit_message_text(chat_id, status_id, fail_text)
                except Exception:
                    await self.api.send_message(chat_id, fail_text)
                cleanup_files(job_id, file_path)
                return

            await self._update_progress(
                chat_id=chat_id,
                message_id=status_id,
                is_photo=is_photo,
                locale=locale,
                detail=detail,
                pct=100,
            )
            await asyncio.sleep(0.3)

            media_kind = result.get("media_kind") or "video"
            if media_kind == "audio":
                await self._show_mp3_editor(
                    chat_id=chat_id,
                    user_id=user_id,
                    locale=locale,
                    reply_to=reply_to,
                    status_id=status_id,
                    is_photo=is_photo,
                    result=result,
                    meta=meta,
                    platform=platform,
                    url=url,
                    elapsed_ms=elapsed_ms,
                    job_id=job_id,
                    file_path=file_path,
                )
                return

            action = "upload_photo" if media_kind == "photo" else "upload_video"
            await self.api.send_chat_action(chat_id, action)
            title = html.escape((result.get("title") or "")[:200])
            caption = media_caption(title)

            try:
                if media_kind == "photo":
                    await self.api.send_photo_file(
                        chat_id,
                        file_path,
                        caption=caption,
                        reply_to_message_id=reply_to,
                    )
                else:
                    await self.api.send_video_file(
                        chat_id,
                        file_path,
                        caption=caption,
                        reply_to_message_id=reply_to,
                        width=result.get("width"),
                        height=result.get("height"),
                        duration=result.get("duration"),
                    )
                self.store.log_download(
                    user_id=user_id,
                    platform=platform,
                    url=url,
                    title=result.get("title") or "",
                    success=True,
                    file_size=int(result.get("file_size") or 0),
                    duration_ms=elapsed_ms,
                )
                try:
                    await self.api.delete_message(chat_id, status_id)
                except Exception:
                    pass
            except Exception:
                logger.exception("upload failed")
                try:
                    await self.api.send_document_file(chat_id, file_path, caption=caption, reply_to_message_id=reply_to)
                    self.store.log_download(
                        user_id=user_id,
                        platform=platform,
                        url=url,
                        title=result.get("title") or "",
                        success=True,
                        file_size=int(result.get("file_size") or 0),
                        duration_ms=elapsed_ms,
                    )
                    try:
                        await self.api.delete_message(chat_id, status_id)
                    except Exception:
                        pass
                except Exception as e2:
                    err = html.escape(str(e2)[:300])
                    self.store.log_download(
                        user_id=user_id,
                        platform=platform,
                        url=url,
                        title=result.get("title") or "",
                        success=False,
                        duration_ms=elapsed_ms,
                        error=err,
                    )
                    fail_text = f"{t(locale, 'failed')}\n<code>{err}</code>"
                    try:
                        if is_photo:
                            await self.api.edit_message_caption(chat_id, status_id, fail_text, reply_markup=None)
                        else:
                            await self.api.edit_message_text(chat_id, status_id, fail_text)
                    except Exception:
                        await self.api.send_message(chat_id, fail_text)
            finally:
                cleanup_files(job_id, file_path)

    @staticmethod
    def _mp3_attachment(msg: dict) -> dict | None:
        if msg.get("voice"):
            return None
        audio = msg.get("audio")
        if audio:
            mime = (audio.get("mime_type") or "audio/mpeg").lower()
            name = (audio.get("file_name") or "").lower()
            if "mpeg" in mime or "mp3" in mime or name.endswith(".mp3") or audio.get("title"):
                return {
                    "file_id": audio["file_id"],
                    "telegram": audio,
                    "duration": int(audio.get("duration") or 0),
                }
        doc = msg.get("document")
        if doc:
            mime = (doc.get("mime_type") or "").lower()
            name = (doc.get("file_name") or "").lower()
            if name.endswith(".mp3") or "mpeg" in mime or mime == "audio/mp3":
                return {
                    "file_id": doc["file_id"],
                    "telegram": doc,
                    "duration": int(doc.get("duration") or 0),
                }
        return None

    def _register_mp3_pending(self, user_id: int, pending: dict) -> None:
        key = str(user_id)
        old = self._mp3_edit_cache.get(key)
        if old:
            self._mp3_msg_index.pop(str(old.get("editor_msg_id")), None)
        self._mp3_edit_cache[key] = pending
        msg_id = pending.get("editor_msg_id")
        if msg_id:
            self._mp3_msg_index[str(msg_id)] = key

    def _get_mp3_pending(self, user_id: int, message_id: int | None = None) -> dict | None:
        pending = self._mp3_edit_cache.get(str(user_id))
        if pending:
            return pending
        if message_id:
            owner = self._mp3_msg_index.get(str(message_id))
            if owner:
                return self._mp3_edit_cache.get(owner)
        return None

    async def _handle_uploaded_mp3(self, msg: dict) -> bool:
        attachment = self._mp3_attachment(msg)
        if not attachment:
            return False

        user = msg.get("from") or {}
        user_id = user.get("id")
        chat_id = msg["chat"]["id"]
        if not user_id:
            return False

        self.store.touch_user(user)
        locale = self._locale(user_id)

        if str(user_id) in self._mp3_edit_cache:
            await self._cleanup_mp3_pending(str(user_id))

        job_id = uuid.uuid4().hex[:12]
        dest = config.DOWNLOAD_DIR / f"{job_id}.mp3"
        status = await self.api.send_message(
            chat_id,
            t(locale, "mp3_reading"),
            reply_to_message_id=msg.get("message_id"),
        )

        try:
            await self.api.download_telegram_file(attachment["file_id"], dest)
            tags = await asyncio.to_thread(read_mp3_tags, dest, job_id)
            tg = attachment.get("telegram") or {}
            if not tags.get("title") and tg.get("title"):
                tags["title"] = str(tg["title"])[:200]
            if not tags.get("artist") and tg.get("performer"):
                tags["artist"] = str(tg["performer"])[:200]
            if tg.get("file_name"):
                tags["filename"] = sanitize_filename(Path(tg["file_name"]).stem)
            if attachment.get("duration"):
                tags["duration"] = attachment["duration"]

            defaults = {
                "title": tags.get("title") or "",
                "artist": tags.get("artist") or "",
                "album": tags.get("album") or "",
                "publisher": tags.get("publisher") or "",
                "filename": tags.get("filename") or default_filename(tags.get("title") or "", job_id),
                "cover_path": tags.get("cover_path"),
                "thumbnail_url": "",
            }
            pending = {
                **defaults,
                "file_path": str(dest),
                "job_id": job_id,
                "duration": int(tags.get("duration") or 0),
                "locale": locale,
                "reply_to": msg.get("message_id"),
                "platform": "upload",
                "url": "",
                "elapsed_ms": 0,
                "awaiting": None,
                "editor_msg_id": status["message_id"],
                "editor_is_photo": False,
                "chat_id": chat_id,
                "orig": dict(defaults),
            }
            self._register_mp3_pending(user_id, pending)
            text = self._mp3_editor_text(locale, pending)
            keyboard = mp3_editor_keyboard(locale)
            await self.api.edit_message_text(chat_id, status["message_id"], text, reply_markup=keyboard)
            self.store.log_request(user_id=user_id, req_type="mp3_edit", content=tg.get("file_name") or "upload")
        except Exception:
            logger.exception("uploaded mp3 failed")
            cleanup_files(job_id, str(dest))
            await self.api.edit_message_text(chat_id, status["message_id"], t(locale, "failed"))
        return True

    def _mp3_defaults(self, result: dict, meta: dict | None, job_id: str) -> dict:
        title = result.get("title") or (meta or {}).get("title") or ""
        artist = result.get("uploader") or (meta or {}).get("uploader") or ""
        thumb = result.get("thumbnail") or (meta or {}).get("thumbnail") or ""
        return {
            "title": title[:200],
            "artist": artist[:200],
            "album": "",
            "publisher": artist[:200],
            "filename": default_filename(title, job_id),
            "cover_path": None,
            "thumbnail_url": thumb,
        }

    def _mp3_editor_text(self, locale: str, pending: dict) -> str:
        cover = t(locale, "mp3_cover_yes") if pending.get("cover_path") else t(locale, "mp3_cover_no")
        empty = "—"
        return t(
            locale,
            "mp3_editor",
            title=html.escape(pending.get("title") or empty),
            artist=html.escape(pending.get("artist") or empty),
            album=html.escape(pending.get("album") or empty),
            publisher=html.escape(pending.get("publisher") or empty),
            filename=html.escape(pending.get("filename") or empty),
            cover=cover,
        )

    async def _refresh_mp3_editor(self, user_id: int) -> None:
        pending = self._mp3_edit_cache.get(str(user_id))
        if not pending:
            return
        locale = pending.get("locale") or self._locale(user_id)
        text = self._mp3_editor_text(locale, pending)
        keyboard = mp3_editor_keyboard(locale)
        chat_id = pending["chat_id"]
        message_id = pending["editor_msg_id"]
        is_photo = pending.get("editor_is_photo")
        try:
            if is_photo:
                await self.api.edit_message_caption(chat_id, message_id, text, reply_markup=keyboard)
            else:
                await self.api.edit_message_text(chat_id, message_id, text, reply_markup=keyboard)
        except Exception:
            await self.api.send_message(chat_id, text, reply_markup=keyboard)

    async def _cleanup_mp3_pending(self, user_key: str) -> None:
        pending = self._mp3_edit_cache.pop(user_key, None)
        if not pending:
            return
        self._mp3_msg_index.pop(str(pending.get("editor_msg_id")), None)
        cleanup_files(pending.get("job_id"), pending.get("file_path"))
        cover = pending.get("cover_path")
        if cover:
            try:
                from pathlib import Path
                Path(cover).unlink(missing_ok=True)
            except OSError:
                pass

    async def _show_mp3_editor(
        self,
        *,
        chat_id: int,
        user_id: int,
        locale: str,
        reply_to: int | None,
        status_id: int,
        is_photo: bool,
        result: dict,
        meta: dict | None,
        platform: str,
        url: str,
        elapsed_ms: int,
        job_id: str,
        file_path: str,
    ) -> None:
        defaults = self._mp3_defaults(result, meta, job_id)
        cover_path = None
        if defaults.get("thumbnail_url"):
            dest = cover_path_for(job_id)
            cover_path = await asyncio.to_thread(download_cover, defaults["thumbnail_url"], dest)
            if cover_path:
                defaults["cover_path"] = str(cover_path)

        pending = {
            **defaults,
            "file_path": file_path,
            "job_id": job_id,
            "duration": result.get("duration"),
            "locale": locale,
            "reply_to": reply_to,
            "platform": platform,
            "url": url,
            "elapsed_ms": elapsed_ms,
            "awaiting": None,
            "editor_msg_id": status_id,
            "editor_is_photo": is_photo,
            "chat_id": chat_id,
            "orig": dict(defaults),
        }
        self._register_mp3_pending(user_id, pending)
        text = self._mp3_editor_text(locale, pending)
        keyboard = mp3_editor_keyboard(locale)
        try:
            if is_photo:
                await self.api.edit_message_caption(chat_id, status_id, text, reply_markup=keyboard)
            else:
                await self.api.edit_message_text(chat_id, status_id, text, reply_markup=keyboard)
        except Exception:
            sent = await self.api.send_message(chat_id, text, reply_markup=keyboard, reply_to_message_id=reply_to)
            pending["editor_msg_id"] = sent["message_id"]
            pending["editor_is_photo"] = False
            self._register_mp3_pending(user_id, pending)

    async def _handle_mp3_callback(self, chat_id: int, message_id: int, user_id: int, data: str) -> bool:
        pending = self._get_mp3_pending(user_id, message_id)
        locale = self._locale(user_id)
        if not pending:
            await self.api.send_message(chat_id, t(locale, "mp3_no_pending"))
            return True

        if data == "mp3:cancel":
            is_photo = pending.get("editor_is_photo")
            await self._cleanup_mp3_pending(str(user_id))
            try:
                if is_photo:
                    await self.api.edit_message_caption(chat_id, message_id, t(locale, "mp3_cancelled"), reply_markup=None)
                else:
                    await self.api.edit_message_text(chat_id, message_id, t(locale, "mp3_cancelled"))
            except Exception:
                await self.api.send_message(chat_id, t(locale, "mp3_cancelled"))
            return True

        if data == "mp3:reset":
            orig = pending.get("orig") or {}
            for key in ("title", "artist", "album", "publisher", "filename", "cover_path"):
                pending[key] = orig.get(key, pending.get(key))
            pending["awaiting"] = None
            await self._refresh_mp3_editor(user_id)
            return True

        if data == "mp3:send":
            await self._send_mp3(user_id, chat_id, message_id)
            return True

        if data.startswith("mp3:e:"):
            field = data.split(":", 2)[2]
            field_map = {
                "title": "mp3_edit_title",
                "artist": "mp3_edit_artist",
                "album": "mp3_edit_album",
                "publisher": "mp3_edit_publisher",
                "filename": "mp3_edit_filename",
                "cover": "mp3_edit_cover",
            }
            prompt_key = field_map.get(field)
            if not prompt_key:
                return True
            pending["awaiting"] = field
            await self.api.send_message(chat_id, t(locale, prompt_key))
            return True
        return False

    async def _handle_mp3_text(self, chat_id: int, user_id: int, text: str) -> bool:
        pending = self._mp3_edit_cache.get(str(user_id))
        if not pending or not pending.get("awaiting"):
            return False
        field = pending["awaiting"]
        if field == "cover":
            return False
        if field == "filename":
            pending["filename"] = sanitize_filename(text)
        elif field in ("title", "artist", "album", "publisher"):
            pending[field] = text.strip()[:200]
        pending["awaiting"] = None
        locale = pending.get("locale") or self._locale(user_id)
        await self.api.send_message(chat_id, t(locale, "mp3_field_updated"))
        await self._refresh_mp3_editor(user_id)
        return True

    async def _handle_mp3_photo(self, msg: dict) -> bool:
        user = msg.get("from") or {}
        user_id = user.get("id")
        chat_id = msg["chat"]["id"]
        if not user_id:
            return False
        pending = self._mp3_edit_cache.get(str(user_id))
        if not pending or pending.get("awaiting") != "cover":
            return False
        photos = msg.get("photo") or []
        if not photos:
            return False
        locale = pending.get("locale") or self._locale(user_id)
        dest = cover_path_for(pending["job_id"], custom=True)
        try:
            await self.api.download_telegram_file(photos[-1]["file_id"], dest)
            pending["cover_path"] = str(dest)
            pending["awaiting"] = None
            await self.api.send_message(chat_id, t(locale, "mp3_cover_updated"))
            await self._refresh_mp3_editor(user_id)
        except Exception:
            await self.api.send_message(chat_id, t(locale, "mp3_cover_invalid"))
        return True

    async def _send_mp3(self, user_id: int, chat_id: int, message_id: int) -> None:
        pending = self._get_mp3_pending(user_id, message_id)
        if not pending:
            await self.api.send_message(chat_id, t(self._locale(user_id), "mp3_no_pending"))
            return

        locale = pending.get("locale") or self._locale(user_id)
        try:
            if pending.get("editor_is_photo"):
                await self.api.edit_message_caption(chat_id, message_id, t(locale, "mp3_sending"), reply_markup=None)
            else:
                await self.api.edit_message_text(chat_id, message_id, t(locale, "mp3_sending"), reply_markup=None)
        except Exception:
            pass

        file_path = pending["file_path"]
        job_id = pending["job_id"]
        try:
            if not Path(file_path).exists():
                raise FileNotFoundError("MP3 file missing — download again")

            tagged_path = await asyncio.to_thread(
                apply_mp3_tags,
                file_path,
                title=pending.get("title") or "",
                artist=pending.get("artist") or "",
                album=pending.get("album") or "",
                publisher=pending.get("publisher") or "",
                cover_path=pending.get("cover_path"),
            )
            final_path = await asyncio.to_thread(rename_mp3, tagged_path, pending.get("filename") or job_id)

            caption = media_caption()
            await self.api.send_chat_action(chat_id, "upload_audio")
            await self.api.send_audio_file(
                chat_id,
                str(final_path),
                caption=caption,
                title=pending.get("title") or "",
                performer=pending.get("artist") or "",
                duration=pending.get("duration"),
                reply_to_message_id=pending.get("reply_to"),
                thumb_path=pending.get("cover_path"),
                filename=f"{pending.get('filename') or job_id}.mp3",
            )
            self.store.log_download(
                user_id=user_id,
                platform=pending.get("platform") or "youtube",
                url=pending.get("url") or "",
                title=pending.get("title") or "",
                success=True,
                file_size=int(final_path.stat().st_size),
                duration_ms=int(pending.get("elapsed_ms") or 0),
            )
            await self._cleanup_mp3_pending(str(user_id))
            try:
                await self.api.delete_message(chat_id, message_id)
            except Exception:
                pass
            cleanup_files(job_id, str(final_path))
            cover = pending.get("cover_path")
            if cover:
                try:
                    Path(cover).unlink(missing_ok=True)
                except OSError:
                    pass
        except Exception as e:
            logger.exception("mp3 send failed")
            err = html.escape(str(e)[:300])
            await self.api.send_message(chat_id, f"{t(locale, 'failed')}\n<code>{err}</code>")
