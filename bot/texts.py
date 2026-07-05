import html

import config

TEXTS = {
    "ar": {
        "welcome": "<b>{bot_name}</b>\n• أرسل رابط — تحميل مباشر\n• أرسل كلمة — بحث يوتيوب\n• أرسل MP3 — تعديل البيانات",
        "downloading": "⏳ جاري التحميل… {pct}",
        "uploading": "📤 جاري الإرسال…",
        "done": "✅ تم",
        "searching": "🔎 جاري البحث…",
        "search_title": "🔎 نتائج البحث: <b>{query}</b>",
        "pick_video": "اختر الفيديو:",
        "pick_format": "اختر الصيغة:",
        "fetching_info": "🔎 جاري جلب معلومات الفيديو…",
        "unsupported": "❌ الرابط غير مدعوم.\nيدعم: YouTube · Instagram · TikTok · Twitter",
        "failed": "❌ فشل التحميل",
        "ig_login": "❌ انستقرام يحتاج تسجيل دخول.\nأضف INSTAGRAM_SESSION_ID في ملف .env",
        "ig_user_loading": "🔎 جاري جلب معلومات @{username}…",
        "ig_user_not_found": "❌ الحساب @{username} غير موجود",
        "ig_user_private": "🔒 الحساب @{username} خاص",
        "ig_user_info": (
            "👤 <b>@{username}</b>\n"
            "📛 {full_name}\n"
            "👥 {followers} متابع · {following} متابعين · {posts} منشور\n"
            "📝 {bio}"
        ),
        "ig_pick_highlight": "⭐ اختر الهايلايت:",
        "ig_no_stories": "❌ لا يوجد ستوري حالياً",
        "ig_no_highlights": "❌ لا يوجد هايلايت",
        "ig_rate_limit": "⏱ انستقرام يحدّ الطلبات — حاول بعد دقيقة",
        "ig_choose_action": "اختر:",
        "lang_set": "✅ العربية",
        "details": (
            "📌 <b>{title}</b>\n"
            "👤 {uploader}\n"
            "⏱ {duration}\n"
            "👁 {views}"
        ),
        "admin_stats": (
            "📊 <b>إحصائيات {bot_name}</b>\n"
            "المستخدمون: <code>{users}</code>\n"
            "التحميلات: <code>{downloads}</code>\n"
            "اليوم: <code>{today}</code>\n"
            "النجاح: <code>{rate}%</code>"
        ),
        "access_denied": "🔒 غير مسموح.",
        "admin_access_denied": "🔒 لوحة /admin للأدمن المفعّل فقط.",
        "admin_menu": (
            "👑 <b>لوحة تحكم الأدمن</b> — {bot_name}\n\n"
            "👥 المستخدمون: <code>{users}</code>\n"
            "⬇️ التحميلات: <code>{downloads}</code> (اليوم: <code>{today}</code>)\n"
            "📋 الطلبات: <code>{requests}</code>\n"
            "👑 الأدمن النشط: <code>{admins}</code>\n"
            "✅ النجاح: <code>{rate}%</code>\n"
            "{forward_status}\n\n"
            "اختر من الأزرار 👇"
        ),
        "admin_stats_full": (
            "📊 <b>إحصائيات تفصيلية</b>\n\n"
            "👥 المستخدمون: <code>{users}</code>\n"
            "⬇️ تحميلات ناجحة: <code>{downloads}</code>\n"
            "📅 اليوم: <code>{today}</code>\n"
            "❌ فاشلة: <code>{failed}</code>\n"
            "📋 إجمالي الطلبات: <code>{requests}</code>\n"
            "✅ النجاح: <code>{rate}%</code>\n\n"
            "<b>حسب المنصة:</b>\n{platforms}"
        ),
        "admin_broadcast_wait": "📢 أرسل نص الرسالة للبث لجميع المستخدمين:",
        "admin_broadcast_preview": "📢 <b>معاينة البث</b>\n\n{text}\n\n👥 سيُرسل إلى <code>{count}</code> مستخدم.\nتأكيد؟",
        "admin_broadcast_sending": "📤 جاري الإرسال…",
        "admin_broadcast_done": "✅ تم البث\nنجح: <code>{sent}</code> | فشل: <code>{failed}</code>",
        "admin_broadcast_cancelled": "❌ تم إلغاء البث",
        "admin_add_wait": "➕ أرسل <b>Telegram User ID</b> للأدمن الجديد:",
        "admin_add_invalid": "❌ أرسل رقم ID صحيح فقط (مثال: 8220091004)",
        "admin_add_done": "✅ تم إضافة الأدمن <code>{user_id}</code>",
        "admin_action_cancelled": "❌ تم الإلغاء",
        "forward_header": "📩 <b>رسالة جديدة</b>\n👤 {user}\n↩️ <i>رد على هذه الرسالة لإرسال الرد للمستخدم</i>",
        "forward_sent_user": "✅ تم إرسال رسالتك للأدمن",
        "forward_no_admin": "⏳ لا يوجد أدمن متاح حالياً",
        "forward_reply_user": "💬 <b>رد الدعم:</b>\n{text}",
        "forward_reply_label": "💬 <b>رد الدعم</b>",
        "forward_reply_ok": "✅ تم إرسال الرد للمستخدم <code>{user_id}</code>",
        "forward_reply_fail": "❌ فشل إرسال الرد",
        "forward_on": "🟢 <b>التحويل مفعّل</b> — كل رسائل المستخدمين تصل للأدمن",
        "forward_off": "🔴 <b>التحويل مقفول</b> — البوت للأدمن فقط",
        "mp3_editor": (
            "🎵 <b>تعديل MP3</b>\n\n"
            "📝 الاسم: <code>{title}</code>\n"
            "🎤 الفنان: <code>{artist}</code>\n"
            "💿 الألبوم: <code>{album}</code>\n"
            "🏷 الناشر: <code>{publisher}</code>\n"
            "📄 اسم الملف: <code>{filename}.mp3</code>\n"
            "🖼 الغلاف: {cover}\n\n"
            "عدّل من الأزرار ثم اضغط إرسال ✅"
        ),
        "mp3_cover_yes": "✅ موجود",
        "mp3_cover_no": "❌ بدون",
        "mp3_edit_title": "📝 أرسل <b>اسم الأغنية</b> الجديد:",
        "mp3_edit_artist": "🎤 أرسل <b>اسم الفنان</b> الجديد:",
        "mp3_edit_album": "💿 أرسل <b>اسم الألبوم</b> الجديد:",
        "mp3_edit_publisher": "🏷 أرسل <b>اسم الناشر</b> الجديد:",
        "mp3_edit_filename": "📄 أرسل <b>اسم الملف</b> بدون .mp3:",
        "mp3_edit_cover": "🖼 أرسل <b>صورة الغلاف</b> (صورة فقط):",
        "mp3_field_updated": "✅ تم التحديث",
        "mp3_cover_updated": "✅ تم تحديث صورة الغلاف",
        "mp3_cover_invalid": "❌ أرسل صورة فقط للغلاف",
        "mp3_sending": "📤 جاري الإرسال…",
        "mp3_cancelled": "❌ تم إلغاء التعديل",
        "mp3_reset_done": "↩️ تم إرجاع القيم الافتراضية",
        "mp3_no_pending": "❌ لا يوجد ملف MP3 للتعديل",
        "mp3_reading": "🔎 جاري قراءة بيانات MP3…",
    },
    "en": {
        "welcome": "<b>{bot_name}</b>\n• Send a link — instant download\n• Send text — YouTube search\n• Send MP3 — edit metadata",
        "downloading": "⏳ Downloading… {pct}",
        "uploading": "📤 Sending…",
        "done": "✅ Done",
        "searching": "🔎 Searching…",
        "search_title": "🔎 Results: <b>{query}</b>",
        "pick_video": "Pick a video:",
        "pick_format": "Choose format:",
        "fetching_info": "🔎 Fetching video info…",
        "unsupported": "❌ Unsupported link.\nSupports: YouTube · Instagram · TikTok · Twitter",
        "failed": "❌ Download failed",
        "ig_login": "❌ Instagram requires login.\nAdd INSTAGRAM_SESSION_ID to .env",
        "ig_user_loading": "🔎 Fetching @{username}…",
        "ig_user_not_found": "❌ Account @{username} not found",
        "ig_user_private": "🔒 Account @{username} is private",
        "ig_user_info": (
            "👤 <b>@{username}</b>\n"
            "📛 {full_name}\n"
            "👥 {followers} followers · {following} following · {posts} posts\n"
            "📝 {bio}"
        ),
        "ig_pick_highlight": "⭐ Pick a highlight:",
        "ig_no_stories": "❌ No stories right now",
        "ig_no_highlights": "❌ No highlights",
        "ig_rate_limit": "⏱ Instagram rate limit — try again in a minute",
        "ig_choose_action": "Choose:",
        "lang_set": "✅ English",
        "details": (
            "📌 <b>{title}</b>\n"
            "👤 {uploader}\n"
            "⏱ {duration}\n"
            "👁 {views}"
        ),
        "admin_stats": (
            "📊 <b>{bot_name}</b>\n"
            "Users: <code>{users}</code>\n"
            "Downloads: <code>{downloads}</code>\n"
            "Today: <code>{today}</code>\n"
            "Success: <code>{rate}%</code>"
        ),
        "access_denied": "🔒 Not allowed.",
        "admin_access_denied": "🔒 /admin is for enabled admins only.",
        "admin_menu": (
            "👑 <b>Admin Panel</b> — {bot_name}\n\n"
            "👥 Users: <code>{users}</code>\n"
            "⬇️ Downloads: <code>{downloads}</code> (today: <code>{today}</code>)\n"
            "📋 Requests: <code>{requests}</code>\n"
            "👑 Active admins: <code>{admins}</code>\n"
            "✅ Success: <code>{rate}%</code>\n\n"
            "Choose from the buttons 👇"
        ),
        "admin_stats_full": (
            "📊 <b>Detailed Stats</b>\n\n"
            "👥 Users: <code>{users}</code>\n"
            "⬇️ Successful: <code>{downloads}</code>\n"
            "📅 Today: <code>{today}</code>\n"
            "❌ Failed: <code>{failed}</code>\n"
            "📋 Total requests: <code>{requests}</code>\n"
            "✅ Success: <code>{rate}%</code>\n\n"
            "<b>By platform:</b>\n{platforms}"
        ),
        "admin_broadcast_wait": "📢 Send the broadcast message text:",
        "admin_broadcast_preview": "📢 <b>Broadcast preview</b>\n\n{text}\n\n👥 Will send to <code>{count}</code> users.\nConfirm?",
        "admin_broadcast_sending": "📤 Sending…",
        "admin_broadcast_done": "✅ Broadcast done\nSent: <code>{sent}</code> | Failed: <code>{failed}</code>",
        "admin_broadcast_cancelled": "❌ Broadcast cancelled",
        "mp3_editor": (
            "🎵 <b>Edit MP3</b>\n\n"
            "📝 Title: <code>{title}</code>\n"
            "🎤 Artist: <code>{artist}</code>\n"
            "💿 Album: <code>{album}</code>\n"
            "🏷 Publisher: <code>{publisher}</code>\n"
            "📄 Filename: <code>{filename}.mp3</code>\n"
            "🖼 Cover: {cover}\n\n"
            "Edit with the buttons, then tap Send ✅"
        ),
        "mp3_cover_yes": "✅ set",
        "mp3_cover_no": "❌ none",
        "mp3_edit_title": "📝 Send the new <b>title</b>:",
        "mp3_edit_artist": "🎤 Send the new <b>artist</b>:",
        "mp3_edit_album": "💿 Send the new <b>album</b>:",
        "mp3_edit_publisher": "🏷 Send the new <b>publisher</b>:",
        "mp3_edit_filename": "📄 Send the new <b>filename</b> without .mp3:",
        "mp3_edit_cover": "🖼 Send the <b>cover image</b> (photo only):",
        "mp3_field_updated": "✅ Updated",
        "mp3_cover_updated": "✅ Cover updated",
        "mp3_cover_invalid": "❌ Send a photo for the cover",
        "mp3_sending": "📤 Sending…",
        "mp3_cancelled": "❌ Edit cancelled",
        "mp3_reset_done": "↩️ Reset to defaults",
        "mp3_no_pending": "❌ No MP3 file to edit",
        "mp3_reading": "🔎 Reading MP3 metadata…",
    },
}


def bot_name_html() -> str:
    return html.escape(config.BOT_NAME)


def media_caption(title: str = "") -> str:
    name = bot_name_html()
    if title:
        return f"<b>{name}</b>\n{title}"
    return f"<b>{name}</b>"


def t(locale: str, key: str, **kwargs) -> str:
    lang = locale if locale in TEXTS else "ar"
    text = TEXTS[lang].get(key, key)
    if "{bot_name}" in text:
        kwargs.setdefault("bot_name", bot_name_html())
    if not kwargs:
        return text
    return text.format(**kwargs)


def fmt_duration(seconds: int) -> str:
    if not seconds:
        return "—"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_count(count) -> str:
    if count is None:
        return "0"
    if count >= 1_000_000:
        return f"{count/1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count/1_000:.1f}K"
    return str(count)


def fmt_views(count) -> str:
    if not count:
        return "—"
    return fmt_count(count)
