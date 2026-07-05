import html
import logging

from api.telegram import TelegramAPI
from bot.texts import t

logger = logging.getLogger("emarati.forward")

_MEDIA_KEYS = ("photo", "video", "document", "audio", "voice", "video_note", "animation", "sticker")


class ForwardRelay:
    def __init__(self, api: TelegramAPI, store) -> None:
        self.api = api
        self.store = store

    def _user_label(self, user: dict) -> str:
        name = html.escape(user.get("first_name") or "مستخدم")
        uname = user.get("username")
        uid = user.get("id")
        if uname:
            return f"{name} (@{html.escape(uname)}) · <code>{uid}</code>"
        return f"{name} · <code>{uid}</code>"

    async def relay_to_admins(self, msg: dict, *, notify_user: bool = False) -> bool:
        user = msg.get("from") or {}
        user_id = user.get("id")
        chat_id = msg["chat"]["id"]
        if not user_id:
            return False

        self.store.touch_user(user)
        text = (msg.get("text") or msg.get("caption") or "").strip()
        self.store.log_request(
            user_id=user_id,
            req_type="forward",
            content=text[:500] or self._content_label(msg),
        )

        header = t("ar", "forward_header", user=self._user_label(user))
        admins = self.store.list_enabled_admin_ids()
        if not admins:
            if notify_user:
                await self.api.send_message(chat_id, t("ar", "forward_no_admin"))
            return True

        for admin_id in admins:
            try:
                if text and not self._has_media(msg):
                    body = f"{header}\n\n{html.escape(text)}"
                    sent = await self.api.send_message(admin_id, body)
                    self.store.save_forward_mirror(user_id, admin_id, sent["message_id"])
                else:
                    sent = await self.api.send_message(admin_id, header)
                    self.store.save_forward_mirror(user_id, admin_id, sent["message_id"])
                    copied = await self.api.copy_message(admin_id, chat_id, msg["message_id"])
                    self.store.save_forward_mirror(user_id, admin_id, copied["message_id"])
            except Exception:
                logger.exception("forward to admin %s failed", admin_id)

        if notify_user:
            await self.api.send_message(chat_id, t("ar", "forward_sent_user"))
        return True

    @staticmethod
    def _has_media(msg: dict) -> bool:
        return bool(
            msg.get("photo")
            or msg.get("video")
            or msg.get("document")
            or msg.get("audio")
            or msg.get("voice")
            or msg.get("video_note")
            or msg.get("animation")
            or msg.get("sticker")
        )

    @staticmethod
    def _content_label(msg: dict) -> str:
        for key in ("photo", "video", "document", "audio", "voice", "video_note", "animation", "sticker"):
            if msg.get(key):
                return key
        return "message"

    async def handle_admin_reply(self, msg: dict) -> bool:
        user = msg.get("from") or {}
        admin_id = user.get("id")
        if not admin_id or not self.store.is_admin(admin_id):
            return False

        reply = msg.get("reply_to_message")
        if not reply:
            return False

        target_user = self.store.get_forward_user(admin_id, reply.get("message_id"))
        if not target_user:
            return False

        chat_id = msg["chat"]["id"]
        text = (msg.get("text") or "").strip()

        try:
            if text:
                await self.api.send_message(
                    target_user,
                    t("ar", "forward_reply_user", text=html.escape(text)),
                )
            elif msg.get("photo") or msg.get("video") or msg.get("document") or msg.get("audio") or msg.get("voice") or msg.get("animation") or msg.get("video_note") or msg.get("sticker"):
                await self.api.copy_message(target_user, chat_id, msg["message_id"])
                if msg.get("caption"):
                    await self.api.send_message(target_user, t("ar", "forward_reply_label"))
            else:
                return False

            await self.api.send_message(chat_id, t("ar", "forward_reply_ok", user_id=target_user))
            self.store.log_request(user_id=admin_id, req_type="forward_reply", content=text[:300], platform="", title=str(target_user))
            return True
        except Exception:
            logger.exception("forward reply failed")
            await self.api.send_message(chat_id, t("ar", "forward_reply_fail"))
            return True
