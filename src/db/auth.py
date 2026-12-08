# -*- coding: utf-8 -*-
"""
Module: Portal Authentication & User Management (SQLite + PBKDF2-SHA256 + Secure Sessions)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System
"""

import hashlib
import hmac
import secrets
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.core.logger import get_logger
from src.db.database import Database, db

logger = get_logger("db.auth")

SESSION_TTL_SECONDS = 7 * 24 * 3600  # 7 days
SESSION_COOKIE_NAME = "vquant_session"


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


class AuthService:
    """Handles Portal login, sessions, password changes, and user management in SQLite."""

    def __init__(self, database: Database = db):
        self.db = database
        self._ensure_default_admin()

    def _ensure_default_admin(self) -> None:
        with self.db.connect() as conn:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            if cnt == 0:
                conn.execute(
                    """
                    INSERT INTO users (id, username, display_name, password_hash, role, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "user-admin",
                        "admin",
                        "VQuant Admin",
                        hash_password("admin123"),
                        "ADMIN",
                        1,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
                logger.info("Seeded default portal admin account (admin / admin123) in SQLite.")

    def authenticate(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        uname = username.strip().lower()
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE lower(username) = ? AND is_active = 1", (uname,)
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None

            token = secrets.token_urlsafe(36)
            now = time.time()
            expires = now + SESSION_TTL_SECONDS
            conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (token, row["id"], expires, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            # Cleanup expired sessions lazily
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))

        return {
            "token": token,
            "user": {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
                "role": row["role"],
            },
        }

    def get_user_by_token(self, token: Optional[str]) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        now = time.time()
        with self.db.connect() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.role
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ? AND s.expires_at > ? AND u.is_active = 1
                """,
                (token, now),
            ).fetchone()
            return dict(row) if row else None

    def logout(self, token: Optional[str]) -> None:
        if not token:
            return
        with self.db.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def change_password(self, user_id: str, old_password: str, new_password: str) -> None:
        if len(new_password) < 6:
            raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự.")
        with self.db.connect() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row or not verify_password(old_password, row["password_hash"]):
                raise ValueError("Mật khẩu hiện tại không đúng.")
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), user_id),
            )

    def create_user(self, username: str, password: str, display_name: str = "", role: str = "USER") -> Dict[str, Any]:
        uname = username.strip()
        if len(uname) < 3:
            raise ValueError("Username phải có ít nhất 3 ký tự.")
        if len(password) < 6:
            raise ValueError("Password phải có ít nhất 6 ký tự.")
        role_u = "ADMIN" if role.upper() == "ADMIN" else "VIEWER"
        uid = f"user-{uuid.uuid4().hex[:8]}"
        try:
            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (id, username, display_name, password_hash, role, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (uid, uname, display_name.strip() or uname, hash_password(password), role_u,
                     datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                )
        except Exception:
            raise ValueError(f"Username '{uname}' đã tồn tại.")
        return {"id": uid, "username": uname, "display_name": display_name.strip() or uname, "role": role_u}

    def list_users(self) -> List[Dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, username, display_name, role, is_active, created_at FROM users ORDER BY created_at ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_user(self, user_id: str, actor_id: str) -> bool:
        if user_id == actor_id:
            raise ValueError("Không thể tự xóa tài khoản đang đăng nhập.")
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            return cur.rowcount > 0


auth_service = AuthService(db)
