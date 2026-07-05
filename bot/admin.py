import html
import time
from datetime import datetime

from api.telegram import TelegramAPI
from bot.keyboards import (
    admin_confirm_broadcast_keyboard,
    admin_list_keyboard,
    admin_manage_keyboard,
    admin_menu_keyboard,
    admin_page_keyboard,
    admin_wait_keyboard,
)
from bot.texts import t

PAGE = 8


class AdminPanel:
    def __init__(self, api: TelegramAPI, store) -> None:
        self.api = api
        self.store = store
        self._state: dict[int, dict] = {}

    def _menu_text(self) -> str:
        stats = self.store.stats_summary()
        fwd = t("ar", "forward_on") if self.store.is_forward_enabled() else t("ar", "forward_off")
        return t(
            "ar",
            "admin_menu",
            users=stats["total_users"],
            downloads=stats["total_downloads"],
            today=stats["today_downloads"],
            requests=stats["total_requests"],
            admins=stats["active_admins"],
            rate=stats["success_rate"],
            forward_status=fwd,
        )

    def _menu_keyboard(self):
        return admin_menu_keyboard(self.store.is_forward_enabled())

    @staticmethod
    def _fmt_ts(ts: int) -> str:
        if not ts:
            return "—"
        return datetime.fromtimestamp(ts).strftime("%m/%d %H:%M")

    async def show_menu(self, chat_id: int, user_id: int) -> None:
        self.clear_state(user_id)
        await self.api.send_message(chat_id, self._menu_text(), reply_markup=self._menu_keyboard())

    def clear_state(self, user_id: int) -> bool:
        return self._state.pop(user_id, None) is not None

    def has_state(self, user_id: int) -> bool:
        return user_id in self._state

    async def handle_callback(self, chat_id: int, message_id: int, user_id: int, data: str) -> bool:
        if data == "adm:cancel":
            self.clear_state(user_id)
            await self.api.edit_message_text(
                chat_id,
                message_id,
                t("ar", "admin_action_cancelled"),
                reply_markup=self._menu_keyboard(),
            )
            return True

        if data == "adm:menu":
            self.clear_state(user_id)
            await self.api.edit_message_text(chat_id, message_id, self._menu_text(), reply_markup=self._menu_keyboard())
            return True

        if data in ("adm:fwd:1", "adm:fwd:0"):
            self.store.set_forward_enabled(data == "adm:fwd:1")
            await self.api.edit_message_text(chat_id, message_id, self._menu_text(), reply_markup=self._menu_keyboard())
            return True

        if data == "adm:stats":
            stats = self.store.stats_summary()
            platform_lines = "\n".join(f"• {p['platform']}: {p['c']}" for p in stats["by_platform"]) or "—"
            text = t(
                "ar",
                "admin_stats_full",
                users=stats["total_users"],
                downloads=stats["total_downloads"],
                today=stats["today_downloads"],
                failed=stats["failed_downloads"],
                requests=stats["total_requests"],
                rate=stats["success_rate"],
                platforms=platform_lines,
            )
            await self.api.edit_message_text(chat_id, message_id, text, reply_markup=admin_list_keyboard())
            return True

        if data.startswith("adm:usr:"):
            page = int(data.split(":")[2])
            await self._show_users(chat_id, message_id, page)
            return True

        if data.startswith("adm:req:"):
            page = int(data.split(":")[2])
            await self._show_requests(chat_id, message_id, page)
            return True

        if data.startswith("adm:dls:"):
            page = int(data.split(":")[2])
            await self._show_downloads(chat_id, message_id, page)
            return True

        if data == "adm:admins":
            await self._show_admins(chat_id, message_id)
            return True

        if data == "adm:add":
            self._state[user_id] = {"action": "add_admin"}
            await self.api.edit_message_text(chat_id, message_id, t("ar", "admin_add_wait"), reply_markup=admin_wait_keyboard())
            return True

        if data.startswith("adm:tog:"):
            target = int(data.split(":")[2])
            admin = self.store.get_admin(target)
            if admin and not admin.get("is_super"):
                self.store.set_admin_enabled(target, not admin["enabled"])
            await self._show_admins(chat_id, message_id)
            return True

        if data.startswith("adm:del:"):
            target = int(data.split(":")[2])
            self.store.remove_admin(target)
            await self._show_admins(chat_id, message_id)
            return True

        if data == "adm:bc":
            self._state[user_id] = {"action": "broadcast_wait"}
            await self.api.edit_message_text(chat_id, message_id, t("ar", "admin_broadcast_wait"), reply_markup=admin_wait_keyboard())
            return True

        if data == "adm:bc_confirm":
            state = self._state.get(user_id)
            if not state or state.get("action") != "broadcast_confirm":
                await self.api.edit_message_text(chat_id, message_id, t("ar", "failed"), reply_markup=admin_list_keyboard())
                return True
            message = state.get("message", "")
            await self.api.edit_message_text(chat_id, message_id, t("ar", "admin_broadcast_sending"))
            sent, failed = await self._do_broadcast(message)
            self.store.log_broadcast(user_id, message, sent, failed)
            self._state.pop(user_id, None)
            await self.api.edit_message_text(
                chat_id,
                message_id,
                t("ar", "admin_broadcast_done", sent=sent, failed=failed),
                reply_markup=admin_list_keyboard(),
            )
            return True

        if data == "adm:bc_cancel":
            self._state.pop(user_id, None)
            await self.api.edit_message_text(chat_id, message_id, t("ar", "admin_broadcast_cancelled"), reply_markup=admin_list_keyboard())
            return True

        return False

    async def _show_users(self, chat_id: int, message_id: int, page: int) -> None:
        total = self.store.count_users()
        users = self.store.list_users(limit=PAGE, offset=page * PAGE)
        lines = [f"👥 <b>المستخدمون</b> ({total}) — صفحة {page + 1}"]
        for u in users:
            name = html.escape(u.get("first_name") or "—")
            uname = f"@{u['username']}" if u.get("username") else "—"
            lines.append(
                f"\n• <b>{name}</b> ({html.escape(uname)})\n"
                f"  ID: <code>{u['user_id']}</code>\n"
                f"  ⬇️ {u.get('ok_dl', 0)} | 📋 {u.get('req_count', 0)} | 🕐 {self._fmt_ts(u.get('last_seen', 0))}"
            )
        if not users:
            lines.append("\nلا يوجد مستخدمون")
        pages = max(1, (total + PAGE - 1) // PAGE)
        await self.api.edit_message_text(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=admin_page_keyboard("usr", page, pages),
        )

    async def _show_requests(self, chat_id: int, message_id: int, page: int) -> None:
        total = self.store.count_requests()
        reqs = self.store.list_requests(limit=PAGE, offset=page * PAGE)
        lines = [f"📋 <b>الطلبات</b> ({total}) — صفحة {page + 1}"]
        for r in reqs:
            name = html.escape(r.get("first_name") or r.get("username") or str(r["user_id"]))
            content = html.escape((r.get("content") or r.get("title") or "—")[:80])
            ok = "✅" if r.get("success") else ("❌" if r.get("success") == 0 else "⏳")
            lines.append(f"\n{ok} <b>{name}</b> [{html.escape(r['req_type'])}]\n  {content}\n  🕐 {self._fmt_ts(r.get('created_at', 0))}")
        if not reqs:
            lines.append("\nلا توجد طلبات")
        pages = max(1, (total + PAGE - 1) // PAGE)
        await self.api.edit_message_text(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=admin_page_keyboard("req", page, pages),
        )

    async def _show_downloads(self, chat_id: int, message_id: int, page: int) -> None:
        total = self.store.count_downloads()
        items = self.store.list_downloads(limit=PAGE, offset=page * PAGE)
        lines = [f"⬇️ <b>التحميلات</b> ({total}) — صفحة {page + 1}"]
        for d in items:
            name = html.escape(d.get("first_name") or d.get("username") or str(d["user_id"]))
            url = html.escape((d.get("url") or "—")[:60])
            title = html.escape((d.get("title") or "—")[:40])
            ok = "✅" if d.get("success") else "❌"
            lines.append(
                f"\n{ok} <b>{name}</b> · {html.escape(d.get('platform') or '—')}\n"
                f"  🔗 {url}\n  📌 {title}\n  🕐 {self._fmt_ts(d.get('created_at', 0))}"
            )
        if not items:
            lines.append("\nلا توجد تحميلات")
        pages = max(1, (total + PAGE - 1) // PAGE)
        await self.api.edit_message_text(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=admin_page_keyboard("dls", page, pages),
        )

    async def _show_admins(self, chat_id: int, message_id: int) -> None:
        admins = self.store.list_admins()
        lines = ["👑 <b>الأدمن</b>"]
        rows = []
        for a in admins:
            name = html.escape(a.get("first_name") or a.get("username") or str(a["user_id"]))
            status = "✅" if a["enabled"] else "❌"
            crown = " 👑" if a.get("is_super") else ""
            lines.append(f"\n{status}{crown} <b>{name}</b>\n  ID: <code>{a['user_id']}</code>")
            if not a.get("is_super"):
                label = "🔴 تعطيل" if a["enabled"] else "🟢 تفعيل"
                rows.append([
                    TelegramAPI.btn(f"{label} {a['user_id']}", f"adm:tog:{a['user_id']}"),
                    TelegramAPI.btn(f"🗑 {a['user_id']}", f"adm:del:{a['user_id']}"),
                ])
        if not admins:
            lines.append("\nلا يوجد أدمن")
        await self.api.edit_message_text(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=admin_manage_keyboard(rows),
        )

    async def handle_text(self, chat_id: int, user_id: int, text: str) -> bool:
        state = self._state.get(user_id)
        if not state:
            return False

        if text.startswith("/"):
            self.clear_state(user_id)
            return False

        if state.get("action") == "add_admin":
            raw = text.strip()
            if not raw.isdigit():
                await self.api.send_message(chat_id, t("ar", "admin_add_invalid"))
                return True
            new_id = int(raw)
            self.store.add_admin(new_id)
            self._state.pop(user_id, None)
            await self.api.send_message(chat_id, t("ar", "admin_add_done", user_id=new_id), reply_markup=admin_list_keyboard())
            return True

        if state.get("action") == "broadcast_wait":
            self._state[user_id] = {"action": "broadcast_confirm", "message": text}
            preview = html.escape(text[:500])
            await self.api.send_message(
                chat_id,
                t("ar", "admin_broadcast_preview", text=preview, count=len(self.store.all_user_ids())),
                reply_markup=admin_confirm_broadcast_keyboard(),
            )
            return True
        return False

    async def _do_broadcast(self, message: str) -> tuple[int, int]:
        import asyncio
        sent = 0
        failed = 0
        for uid in self.store.all_user_ids():
            try:
                await self.api.send_message(uid, message)
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)
        return sent, failed
