import config
from api.telegram import TelegramAPI


def start_keyboard() -> dict:
    username = config.CHANNEL_USERNAME.lstrip("@")
    return TelegramAPI.inline_keyboard(
        [[TelegramAPI.url_btn(f"@{username}", f"https://t.me/{username}")]]
    )


def search_keyboard(results: list[dict], page: int = 0, page_size: int = 4) -> dict:
    start = page * page_size
    chunk = results[start : start + page_size]
    rows = []
    for i, item in enumerate(chunk):
        idx = start + i
        title = (item.get("title") or "Video")[:42]
        rows.append([TelegramAPI.btn(f"▶ {title}", f"dl:{idx}")])
    nav = []
    total_pages = max(1, (len(results) + page_size - 1) // page_size)
    if page > 0:
        nav.append(TelegramAPI.btn("◀", f"sp:{page-1}"))
    if page < total_pages - 1:
        nav.append(TelegramAPI.btn("▶", f"sp:{page+1}"))
    if nav:
        rows.append(nav)
    return TelegramAPI.inline_keyboard(rows)


def youtube_format_keyboard(locale: str) -> dict:
    return TelegramAPI.inline_keyboard(
        [
            [TelegramAPI.btn("🎬 MP4", "yt:mp4"), TelegramAPI.btn("🎵 MP3", "yt:mp3")],
        ]
    )


def mp3_editor_keyboard(locale: str) -> dict:
    if locale == "en":
        return TelegramAPI.inline_keyboard(
            [
                [
                    TelegramAPI.btn("📝 Title", "mp3:e:title"),
                    TelegramAPI.btn("🎤 Artist", "mp3:e:artist"),
                ],
                [
                    TelegramAPI.btn("💿 Album", "mp3:e:album"),
                    TelegramAPI.btn("🏷 Publisher", "mp3:e:publisher"),
                ],
                [
                    TelegramAPI.btn("🖼 Cover", "mp3:e:cover"),
                    TelegramAPI.btn("📄 Filename", "mp3:e:filename"),
                ],
                [
                    TelegramAPI.btn("↩️ Reset", "mp3:reset"),
                    TelegramAPI.btn("✅ Send", "mp3:send"),
                ],
                [TelegramAPI.btn("❌ Cancel", "mp3:cancel")],
            ]
        )
    return TelegramAPI.inline_keyboard(
        [
            [
                TelegramAPI.btn("📝 الاسم", "mp3:e:title"),
                TelegramAPI.btn("🎤 الفنان", "mp3:e:artist"),
            ],
            [
                TelegramAPI.btn("💿 الألبوم", "mp3:e:album"),
                TelegramAPI.btn("🏷 الناشر", "mp3:e:publisher"),
            ],
            [
                TelegramAPI.btn("🖼 الغلاف", "mp3:e:cover"),
                TelegramAPI.btn("📄 اسم الملف", "mp3:e:filename"),
            ],
            [
                TelegramAPI.btn("↩️ إرجاع", "mp3:reset"),
                TelegramAPI.btn("✅ إرسال", "mp3:send"),
            ],
            [TelegramAPI.btn("❌ إلغاء", "mp3:cancel")],
        ]
    )


def admin_menu_keyboard(forward_on: bool = False) -> dict:
    fwd_btn = "🔴 إقفال التحويل" if forward_on else "🟢 تفعيل التحويل"
    fwd_data = "adm:fwd:0" if forward_on else "adm:fwd:1"
    return TelegramAPI.inline_keyboard(
        [
            [
                TelegramAPI.btn("📊 إحصائيات", "adm:stats"),
                TelegramAPI.btn("👥 المستخدمون", "adm:usr:0"),
            ],
            [
                TelegramAPI.btn("📋 الطلبات", "adm:req:0"),
                TelegramAPI.btn("⬇️ التحميلات", "adm:dls:0"),
            ],
            [
                TelegramAPI.btn("📢 بث رسالة", "adm:bc"),
                TelegramAPI.btn("👑 الأدمن", "adm:admins"),
            ],
            [TelegramAPI.btn(fwd_btn, fwd_data)],
        ]
    )


def admin_list_keyboard() -> dict:
    return TelegramAPI.inline_keyboard([[TelegramAPI.btn("◀️ القائمة الرئيسية", "adm:menu")]])


def admin_wait_keyboard() -> dict:
    return TelegramAPI.inline_keyboard(
        [
            [TelegramAPI.btn("❌ إلغاء", "adm:cancel")],
            [TelegramAPI.btn("◀️ القائمة الرئيسية", "adm:menu")],
        ]
    )

def admin_page_keyboard(kind: str, page: int, total_pages: int) -> dict:
    nav = []
    if page > 0:
        nav.append(TelegramAPI.btn("◀ السابق", f"adm:{kind}:{page - 1}"))
    if page < total_pages - 1:
        nav.append(TelegramAPI.btn("التالي ▶", f"adm:{kind}:{page + 1}"))
    rows = []
    if nav:
        rows.append(nav)
    rows.append([TelegramAPI.btn("◀️ القائمة الرئيسية", "adm:menu")])
    return TelegramAPI.inline_keyboard(rows)


def admin_manage_keyboard(extra_rows: list | None = None) -> dict:
    rows = list(extra_rows or [])
    rows.append([TelegramAPI.btn("➕ إضافة أدمن", "adm:add")])
    rows.append([TelegramAPI.btn("◀️ القائمة الرئيسية", "adm:menu")])
    return TelegramAPI.inline_keyboard(rows)


def admin_confirm_broadcast_keyboard() -> dict:
    return TelegramAPI.inline_keyboard(
        [
            [
                TelegramAPI.btn("✅ إرسال للجميع", "adm:bc_confirm"),
                TelegramAPI.btn("❌ إلغاء", "adm:bc_cancel"),
            ],
            [TelegramAPI.btn("◀️ القائمة", "adm:menu")],
        ]
    )
