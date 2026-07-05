import sqlite3
import time
from contextlib import contextmanager

import config


class Store:
    def __init__(self) -> None:
        self.path = str(config.DATABASE_PATH)
        self._init()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    locale TEXT DEFAULT 'ar',
                    first_seen INTEGER NOT NULL,
                    last_seen INTEGER NOT NULL,
                    downloads INTEGER DEFAULT 0,
                    blocked INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS downloads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    platform TEXT NOT NULL,
                    url TEXT,
                    title TEXT,
                    success INTEGER NOT NULL,
                    file_size INTEGER DEFAULT 0,
                    duration_ms INTEGER DEFAULT 0,
                    error TEXT,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    req_type TEXT NOT NULL,
                    content TEXT,
                    platform TEXT,
                    title TEXT,
                    success INTEGER,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    enabled INTEGER DEFAULT 1,
                    is_super INTEGER DEFAULT 0,
                    added_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS broadcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    sent_count INTEGER DEFAULT 0,
                    fail_count INTEGER DEFAULT 0,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS forward_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    admin_id INTEGER NOT NULL,
                    mirror_msg_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_forward_mirror ON forward_log(admin_id, mirror_msg_id);
                CREATE INDEX IF NOT EXISTS idx_downloads_created ON downloads(created_at);
                CREATE INDEX IF NOT EXISTS idx_downloads_platform ON downloads(platform);
                CREATE INDEX IF NOT EXISTS idx_downloads_user ON downloads(user_id);
                CREATE INDEX IF NOT EXISTS idx_requests_created ON requests(created_at);
                CREATE INDEX IF NOT EXISTS idx_requests_user ON requests(user_id);
                """
            )
            now = int(time.time())
            for uid in config.ADMIN_USER_IDS:
                row = conn.execute("SELECT user_id FROM admins WHERE user_id=?", (uid,)).fetchone()
                if not row:
                    conn.execute(
                        "INSERT INTO admins (user_id, enabled, is_super, added_at) VALUES (?,?,1,?)",
                        (uid, 1, now),
                    )
                else:
                    conn.execute(
                        "UPDATE admins SET enabled=1, is_super=1 WHERE user_id=?",
                        (uid,),
                    )

                    conn.execute(
                        "UPDATE admins SET enabled=1, is_super=1 WHERE user_id=?",
                        (uid,),
                    )
            if not conn.execute("SELECT key FROM settings WHERE key='forward_enabled'").fetchone():
                conn.execute("INSERT INTO settings (key, value) VALUES ('forward_enabled', '0')")

    def get_setting(self, key: str, default: str = "") -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def is_forward_enabled(self) -> bool:
        return self.get_setting("forward_enabled", "0") == "1"

    def set_forward_enabled(self, enabled: bool) -> None:
        self.set_setting("forward_enabled", "1" if enabled else "0")

    def save_forward_mirror(self, user_id: int, admin_id: int, mirror_msg_id: int) -> None:
        now = int(time.time())
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO forward_log (user_id, admin_id, mirror_msg_id, created_at) VALUES (?,?,?,?)",
                (user_id, admin_id, mirror_msg_id, now),
            )

    def get_forward_user(self, admin_id: int, mirror_msg_id: int) -> int | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT user_id FROM forward_log WHERE admin_id=? AND mirror_msg_id=? ORDER BY id DESC LIMIT 1",
                (admin_id, mirror_msg_id),
            ).fetchone()
            return row["user_id"] if row else None

    def list_enabled_admin_ids(self) -> list[int]:
        with self._conn() as conn:
            rows = conn.execute("SELECT user_id FROM admins WHERE enabled=1").fetchall()
            return [r["user_id"] for r in rows]

    def is_admin(self, user_id: int) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT user_id FROM admins WHERE user_id=? AND enabled=1",
                (user_id,),
            ).fetchone()
            return row is not None

    def touch_admin(self, user: dict) -> None:
        uid = user.get("id")
        if not uid or not self.is_admin(uid):
            return
        with self._conn() as conn:
            conn.execute(
                "UPDATE admins SET username=?, first_name=? WHERE user_id=?",
                (user.get("username"), user.get("first_name"), uid),
            )

    def touch_user(self, user: dict, locale: str | None = None) -> None:
        uid = user.get("id")
        if not uid:
            return
        now = int(time.time())
        with self._conn() as conn:
            row = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE users SET username=?, first_name=?, last_seen=?, locale=COALESCE(?, locale) WHERE user_id=?",
                    (user.get("username"), user.get("first_name"), now, locale, uid),
                )
            else:
                conn.execute(
                    "INSERT INTO users (user_id, username, first_name, locale, first_seen, last_seen) VALUES (?,?,?,?,?,?)",
                    (uid, user.get("username"), user.get("first_name"), locale or "ar", now, now),
                )

    def get_locale(self, user_id: int) -> str:
        with self._conn() as conn:
            row = conn.execute("SELECT locale FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return row["locale"] if row else "ar"

    def set_locale(self, user_id: int, locale: str) -> None:
        with self._conn() as conn:
            conn.execute("UPDATE users SET locale=? WHERE user_id=?", (locale, user_id))

    def log_request(
        self,
        *,
        user_id: int,
        req_type: str,
        content: str = "",
        platform: str = "",
        title: str = "",
        success: bool | None = None,
    ) -> None:
        now = int(time.time())
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO requests (user_id, req_type, content, platform, title, success, created_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                (
                    user_id,
                    req_type,
                    (content or "")[:1000],
                    platform,
                    (title or "")[:300],
                    int(success) if success is not None else None,
                    now,
                ),
            )

    def log_download(
        self,
        *,
        user_id: int,
        platform: str,
        url: str,
        title: str,
        success: bool,
        file_size: int = 0,
        duration_ms: int = 0,
        error: str = "",
    ) -> None:
        now = int(time.time())
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO downloads (user_id, platform, url, title, success, file_size, duration_ms, error, created_at)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (user_id, platform, url, title, int(success), file_size, duration_ms, error[:500], now),
            )
            if success:
                conn.execute("UPDATE users SET downloads = downloads + 1 WHERE user_id = ?", (user_id,))
        self.log_request(
            user_id=user_id,
            req_type="download",
            content=url,
            platform=platform,
            title=title,
            success=success,
        )

    def stats_summary(self) -> dict:
        now = int(time.time())
        day_ago = now - 86400
        with self._conn() as conn:
            total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
            total_downloads = conn.execute("SELECT COUNT(*) c FROM downloads WHERE success=1").fetchone()["c"]
            today_downloads = conn.execute(
                "SELECT COUNT(*) c FROM downloads WHERE success=1 AND created_at >= ?", (day_ago,)
            ).fetchone()["c"]
            failed = conn.execute("SELECT COUNT(*) c FROM downloads WHERE success=0").fetchone()["c"]
            total_requests = conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]
            active_admins = conn.execute("SELECT COUNT(*) c FROM admins WHERE enabled=1").fetchone()["c"]
            by_platform = conn.execute(
                "SELECT platform, COUNT(*) c FROM downloads WHERE success=1 GROUP BY platform ORDER BY c DESC"
            ).fetchall()
            recent = conn.execute(
                """
                SELECT d.*, u.username, u.first_name
                FROM downloads d
                LEFT JOIN users u ON u.user_id = d.user_id
                ORDER BY d.id DESC LIMIT 30
                """
            ).fetchall()
        success_rate = 0
        total_attempts = total_downloads + failed
        if total_attempts:
            success_rate = round(total_downloads * 100 / total_attempts, 1)
        return {
            "total_users": total_users,
            "total_downloads": total_downloads,
            "today_downloads": today_downloads,
            "failed_downloads": failed,
            "total_requests": total_requests,
            "active_admins": active_admins,
            "success_rate": success_rate,
            "by_platform": [dict(r) for r in by_platform],
            "recent": [dict(r) for r in recent],
        }

    def list_users(self, limit: int = 50, offset: int = 0) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT u.*,
                    (SELECT COUNT(*) FROM downloads d WHERE d.user_id=u.user_id AND d.success=1) ok_dl,
                    (SELECT COUNT(*) FROM requests r WHERE r.user_id=u.user_id) req_count
                FROM users u
                ORDER BY u.last_seen DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_requests(self, limit: int = 50, offset: int = 0, user_id: int | None = None) -> list[dict]:
        with self._conn() as conn:
            if user_id:
                rows = conn.execute(
                    """
                    SELECT r.*, u.username, u.first_name
                    FROM requests r
                    LEFT JOIN users u ON u.user_id = r.user_id
                    WHERE r.user_id=?
                    ORDER BY r.id DESC LIMIT ? OFFSET ?
                    """,
                    (user_id, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT r.*, u.username, u.first_name
                    FROM requests r
                    LEFT JOIN users u ON u.user_id = r.user_id
                    ORDER BY r.id DESC LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
            return [dict(r) for r in rows]

    def list_downloads(self, limit: int = 50, offset: int = 0) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT d.*, u.username, u.first_name
                FROM downloads d
                LEFT JOIN users u ON u.user_id = d.user_id
                ORDER BY d.id DESC LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_admins(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM admins ORDER BY is_super DESC, added_at ASC").fetchall()
            return [dict(r) for r in rows]

    def add_admin(self, user_id: int, username: str = "", first_name: str = "") -> bool:
        now = int(time.time())
        with self._conn() as conn:
            row = conn.execute("SELECT user_id FROM admins WHERE user_id=?", (user_id,)).fetchone()
            if row:
                conn.execute(
                    "UPDATE admins SET enabled=1, username=?, first_name=? WHERE user_id=?",
                    (username, first_name, user_id),
                )
            else:
                conn.execute(
                    "INSERT INTO admins (user_id, username, first_name, enabled, is_super, added_at) VALUES (?,?,?,1,0,?)",
                    (user_id, username, first_name, now),
                )
        return True

    def set_admin_enabled(self, user_id: int, enabled: bool) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT is_super FROM admins WHERE user_id=?", (user_id,)).fetchone()
            if not row:
                return False
            if row["is_super"] and not enabled:
                return False
            conn.execute("UPDATE admins SET enabled=? WHERE user_id=?", (int(enabled), user_id))
        return True

    def remove_admin(self, user_id: int) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT is_super FROM admins WHERE user_id=?", (user_id,)).fetchone()
            if not row or row["is_super"]:
                return False
            conn.execute("DELETE FROM admins WHERE user_id=?", (user_id,))
        return True

    def all_user_ids(self) -> list[int]:
        with self._conn() as conn:
            rows = conn.execute("SELECT user_id FROM users").fetchall()
            return [r["user_id"] for r in rows]

    def log_broadcast(self, admin_id: int, message: str, sent: int, failed: int) -> int:
        now = int(time.time())
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO broadcasts (admin_id, message, sent_count, fail_count, created_at) VALUES (?,?,?,?,?)",
                (admin_id, message[:4000], sent, failed, now),
            )
            return cur.lastrowid

    def list_broadcasts(self, limit: int = 20) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT b.*, a.username admin_username, a.first_name admin_name
                FROM broadcasts b
                LEFT JOIN admins a ON a.user_id = b.admin_id
                ORDER BY b.id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def count_users(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]

    def count_requests(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]

    def count_downloads(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) c FROM downloads").fetchone()["c"]

    def get_admin(self, user_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM admins WHERE user_id=?", (user_id,)).fetchone()
            return dict(row) if row else None

    def user_summary_text(self, limit: int = 10) -> str:
        users = self.list_users(limit=limit)
        lines = []
        for u in users:
            name = u.get("first_name") or u.get("username") or str(u["user_id"])
            uname = f"@{u['username']}" if u.get("username") else "—"
            lines.append(f"• {name} ({uname}) — {u.get('ok_dl', 0)} تحميل")
        return "\n".join(lines) if lines else "لا يوجد مستخدمون"

    def requests_summary_text(self, limit: int = 10) -> str:
        reqs = self.list_requests(limit=limit)
        lines = []
        for r in reqs:
            name = r.get("first_name") or r.get("username") or str(r["user_id"])
            content = (r.get("content") or r.get("title") or "—")[:50]
            ok = "✅" if r.get("success") else ("❌" if r.get("success") == 0 else "⏳")
            lines.append(f"{ok} {name}: [{r['req_type']}] {content}")
        return "\n".join(lines) if lines else "لا توجد طلبات"
