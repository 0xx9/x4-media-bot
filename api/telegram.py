import json
from pathlib import Path
from typing import Any

import httpx

import config


class TelegramAPI:
    """Raw Telegram Bot API — no python-telegram-bot."""

    def __init__(self) -> None:
        self.base = config.telegram_api_base()
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        timeout = httpx.Timeout(connect=30.0, read=600.0, write=600.0, pool=30.0)
        self._client = httpx.AsyncClient(timeout=timeout)

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _request(self, method: str, *, json_data: dict | None = None, data: dict | None = None, files: dict | None = None) -> dict:
        assert self._client is not None
        url = f"{self.base}/{method}"
        resp = await self._client.post(url, json=json_data, data=data, files=files)
        payload = resp.json()
        if not payload.get("ok"):
            desc = payload.get("description", "unknown error")
            raise RuntimeError(f"Telegram API {method} failed: {desc}")
        return payload["result"]

    async def get_me(self) -> dict:
        return await self._request("getMe")

    async def set_my_commands(self, commands: list[dict]) -> bool:
        await self._request("setMyCommands", json_data={"commands": commands})
        return True

    async def get_updates(self, offset: int, timeout: int = 25, limit: int = 100) -> list[dict]:
        return await self._request(
            "getUpdates",
            json_data={
                "offset": offset,
                "timeout": timeout,
                "limit": limit,
                "allowed_updates": ["message", "callback_query"],
            },
        )

    async def copy_message(self, chat_id: int, from_chat_id: int, message_id: int) -> dict:
        return await self._request(
            "copyMessage",
            json_data={
                "chat_id": chat_id,
                "from_chat_id": from_chat_id,
                "message_id": message_id,
            },
        )

    async def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        reply_markup: dict | None = None,
        parse_mode: str = "HTML",
        reply_to_message_id: int | None = None,
    ) -> dict:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True,
        }
        if reply_markup:
            body["reply_markup"] = reply_markup
        if reply_to_message_id:
            body["reply_to_message_id"] = reply_to_message_id
        return await self._request("sendMessage", json_data=body)

    async def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        *,
        reply_markup: dict | None = None,
        parse_mode: str = "HTML",
    ) -> dict:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True,
        }
        if reply_markup:
            body["reply_markup"] = reply_markup
        return await self._request("editMessageText", json_data=body)

    async def delete_message(self, chat_id: int, message_id: int) -> bool:
        await self._request("deleteMessage", json_data={"chat_id": chat_id, "message_id": message_id})
        return True

    async def answer_callback_query(self, callback_query_id: str, text: str = "", show_alert: bool = False) -> bool:
        await self._request(
            "answerCallbackQuery",
            json_data={
                "callback_query_id": callback_query_id,
                "text": text[:200],
                "show_alert": show_alert,
            },
        )
        return True

    async def send_chat_action(self, chat_id: int, action: str) -> bool:
        await self._request("sendChatAction", json_data={"chat_id": chat_id, "action": action})
        return True

    async def send_video_file(
        self,
        chat_id: int,
        file_path: str,
        *,
        caption: str = "",
        reply_to_message_id: int | None = None,
        width: int | None = None,
        height: int | None = None,
        duration: int | None = None,
    ) -> dict:
        from pathlib import Path

        path = Path(file_path)
        data: dict[str, str] = {
            "chat_id": str(chat_id),
            "supports_streaming": "true",
        }
        if caption:
            data["caption"] = caption[:1024]
            data["parse_mode"] = "HTML"
        if reply_to_message_id:
            data["reply_to_message_id"] = str(reply_to_message_id)
        if width:
            data["width"] = str(width)
        if height:
            data["height"] = str(height)
        if duration:
            data["duration"] = str(duration)

        with path.open("rb") as fh:
            files = {"video": (path.name, fh, "video/mp4")}
            return await self._request("sendVideo", data=data, files=files)

    async def edit_message_caption(
        self,
        chat_id: int,
        message_id: int,
        caption: str,
        *,
        reply_markup: dict | None = None,
        parse_mode: str = "HTML",
    ) -> dict:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "caption": caption[:1024],
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            body["reply_markup"] = reply_markup
        return await self._request("editMessageCaption", json_data=body)

    async def send_photo_url(
        self,
        chat_id: int,
        photo_url: str,
        *,
        caption: str = "",
        reply_markup: dict | None = None,
        parse_mode: str = "HTML",
        reply_to_message_id: int | None = None,
    ) -> dict:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "photo": photo_url,
        }
        if caption:
            body["caption"] = caption[:1024]
            body["parse_mode"] = parse_mode
        if reply_markup:
            body["reply_markup"] = reply_markup
        if reply_to_message_id:
            body["reply_to_message_id"] = reply_to_message_id
        return await self._request("sendPhoto", json_data=body)

    async def send_animation_url(
        self,
        chat_id: int,
        animation_url: str,
        *,
        caption: str = "",
        reply_markup: dict | None = None,
        parse_mode: str = "HTML",
        reply_to_message_id: int | None = None,
    ) -> dict:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "animation": animation_url,
        }
        if caption:
            body["caption"] = caption[:1024]
            body["parse_mode"] = parse_mode
        if reply_markup:
            body["reply_markup"] = reply_markup
        if reply_to_message_id:
            body["reply_to_message_id"] = reply_to_message_id
        return await self._request("sendAnimation", json_data=body)

    async def get_file(self, file_id: str) -> dict:
        return await self._request("getFile", json_data={"file_id": file_id})

    async def download_telegram_file(self, file_id: str, dest: Path) -> Path:
        info = await self.get_file(file_id)
        url = f"{config.telegram_file_api_base()}/{info['file_path']}"
        assert self._client is not None
        resp = await self._client.get(url)
        resp.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        return dest

    async def send_audio_file(
        self,
        chat_id: int,
        file_path: str,
        *,
        caption: str = "",
        title: str = "",
        performer: str = "",
        duration: int | None = None,
        reply_to_message_id: int | None = None,
        thumb_path: str | None = None,
        filename: str | None = None,
    ) -> dict:
        from pathlib import Path

        path = Path(file_path)
        audio_name = filename or path.name
        if not audio_name.lower().endswith(".mp3"):
            audio_name = f"{audio_name}.mp3"
        data: dict[str, str] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1024]
            data["parse_mode"] = "HTML"
        if title:
            data["title"] = title[:64]
        if performer:
            data["performer"] = performer[:64]
        if duration:
            data["duration"] = str(duration)
        if reply_to_message_id:
            data["reply_to_message_id"] = str(reply_to_message_id)

        files: dict[str, tuple] = {"audio": (audio_name, path.read_bytes(), "audio/mpeg")}
        if thumb_path:
            thumb = Path(thumb_path)
            if thumb.exists():
                mime = "image/png" if thumb.suffix.lower() == ".png" else "image/jpeg"
                files["thumb"] = (thumb.name, thumb.read_bytes(), mime)
        return await self._request("sendAudio", data=data, files=files)

    async def send_photo_file(
        self,
        chat_id: int,
        file_path: str,
        *,
        caption: str = "",
        reply_to_message_id: int | None = None,
    ) -> dict:
        from pathlib import Path

        path = Path(file_path)
        data: dict[str, str] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1024]
            data["parse_mode"] = "HTML"
        if reply_to_message_id:
            data["reply_to_message_id"] = str(reply_to_message_id)

        with path.open("rb") as fh:
            files = {"photo": (path.name, fh, "image/jpeg")}
            return await self._request("sendPhoto", data=data, files=files)

    async def send_document_file(
        self,
        chat_id: int,
        file_path: str,
        *,
        caption: str = "",
        reply_to_message_id: int | None = None,
    ) -> dict:
        from pathlib import Path

        path = Path(file_path)
        data: dict[str, str] = {"chat_id": str(chat_id)}
        if caption:
            data["caption"] = caption[:1024]
            data["parse_mode"] = "HTML"
        if reply_to_message_id:
            data["reply_to_message_id"] = str(reply_to_message_id)

        with path.open("rb") as fh:
            files = {"document": (path.name, fh, "application/octet-stream")}
            return await self._request("sendDocument", data=data, files=files)

    @staticmethod
    def inline_keyboard(rows: list[list[dict]]) -> dict:
        return {"inline_keyboard": rows}

    @staticmethod
    def btn(text: str, callback_data: str) -> dict:
        return {"text": text, "callback_data": callback_data[:64]}

    @staticmethod
    def url_btn(text: str, url: str) -> dict:
        return {"text": text, "url": url}
