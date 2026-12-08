"""Authentication, RBAC, and JWT token management."""

import hashlib
import hmac
import os
import sqlite3
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import jwt

from storage.exceptions import StorageError


VALID_ROLES = {"admin", "operator", "viewer"}
PBKDF2_ITERS = 390_000


class AuthError(StorageError):
    """Raised on authentication or authorization failure."""


@dataclass
class UserPrincipal:
    """Authenticated user identity."""
    username: str
    role: str
    jti: Optional[str] = None


class AuthManager:
    """SQLite-backed user store with PBKDF2 password hashing and signed tokens."""

    def __init__(self, db_path: Path, token_ttl_minutes: int = 60):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_ttl_seconds = token_ttl_minutes * 60
        self._secret = self._load_or_create_jwt_secret()
        self._init_db()

    def _load_or_create_jwt_secret(self) -> bytes:
        env_secret = os.environ.get("RAID_JWT_SECRET")
        if env_secret:
            return hashlib.sha256(env_secret.encode("utf-8")).digest()
        secret_file = self.db_path.parent / ".jwt.secret"
        if secret_file.exists():
            return bytes.fromhex(secret_file.read_text(encoding="utf-8").strip())
        secret = os.urandom(32)
        secret_file.write_text(secret.hex(), encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return secret

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    disabled INTEGER NOT NULL DEFAULT 0,
                    token_version INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "disabled" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0")
            if "token_version" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS revoked_tokens (
                    jti TEXT PRIMARY KEY,
                    expires_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def user_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM users").fetchone()
            return int(row[0]) if row else 0

    def list_users(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT username, role, disabled, created_at FROM users ORDER BY created_at ASC"
            ).fetchall()
        return [
            {
                "username": r[0],
                "role": r[1],
                "disabled": bool(r[2]),
                "created_at": r[3],
            }
            for r in rows
        ]

    @staticmethod
    def _hash_password(password: str, salt: bytes) -> str:
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, PBKDF2_ITERS
        )
        return dk.hex()

    def create_user(self, username: str, password: str, role: str = "operator") -> None:
        if not username or len(username) < 3 or not username.replace("_", "").replace("-", "").isalnum():
            raise AuthError("Username must be at least 3 alphanumeric characters.")
        if len(password) < 8:
            raise AuthError("Password must be at least 8 characters.")
        if role not in VALID_ROLES:
            raise AuthError(f"Invalid role: {role}")

        salt = os.urandom(16)
        pw_hash = self._hash_password(password, salt)
        created_at = datetime.now(timezone.utc).isoformat()

        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users (username, role, salt, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (username, role, salt.hex(), pw_hash, created_at),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise AuthError(f"User already exists: {username}") from exc

    def authenticate(self, username: str, password: str) -> UserPrincipal:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT username, role, salt, password_hash, disabled FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if not row:
            raise AuthError("Invalid username or password.")

        db_user, role, salt_hex, expected_hash, disabled = row
        if disabled:
            raise AuthError("Account is disabled.")
        actual_hash = self._hash_password(password, bytes.fromhex(salt_hex))
        if not hmac.compare_digest(actual_hash, expected_hash):
            raise AuthError("Invalid username or password.")
        return UserPrincipal(username=db_user, role=role)

    def set_user_disabled(self, username: str, disabled: bool) -> None:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE users SET disabled = ?, token_version = token_version + 1 WHERE username = ?",
                (1 if disabled else 0, username),
            )
            if cur.rowcount == 0:
                raise AuthError(f"User not found: {username}")
            conn.commit()

    def change_password(self, username: str, new_password: str) -> None:
        if len(new_password) < 8:
            raise AuthError("Password must be at least 8 characters.")
        salt = os.urandom(16)
        pw_hash = hashlib.pbkdf2_hmac("sha256", new_password.encode("utf-8"), salt, 200_000)
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE users SET salt = ?, password_hash = ?, token_version = token_version + 1 WHERE username = ?",
                (salt.hex(), pw_hash.hex(), username),
            )
            if cur.rowcount == 0:
                raise AuthError(f"User not found: {username}")
            conn.commit()

    def change_role(self, username: str, new_role: str) -> None:
        if new_role not in VALID_ROLES:
            raise AuthError(f"Invalid role: {new_role}")
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE users SET role = ?, token_version = token_version + 1 WHERE username = ?",
                (new_role, username),
            )
            if cur.rowcount == 0:
                raise AuthError(f"User not found: {username}")
            conn.commit()

    def issue_token(self, principal: UserPrincipal) -> str:
        now = int(time.time())
        with self._connect() as conn:
            row = conn.execute(
                "SELECT token_version, disabled FROM users WHERE username = ?",
                (principal.username,),
            ).fetchone()
        if not row:
            raise AuthError("User not found.")
        token_version, disabled = row
        if disabled:
            raise AuthError("Account is disabled.")

        payload = {
            "iss": "raid-secure-vault",
            "aud": "raid-secure-vault-api",
            "typ": "access",
            "sub": principal.username,
            "role": principal.role,
            "ver": int(token_version),
            "iat": now,
            "exp": now + self.token_ttl_seconds,
            "jti": str(uuid.uuid4()),
        }
        return jwt.encode(payload, self._secret, algorithm="HS256")

    def verify_token(self, token: str) -> UserPrincipal:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer="raid-secure-vault",
                audience="raid-secure-vault-api",
                options={"require": ["exp", "iat", "sub", "jti", "iss", "aud", "typ", "ver"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("Token expired.") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthError(f"Invalid token: {exc}") from exc

        if payload.get("typ") != "access":
            raise AuthError("Invalid token type.")

        jti = payload["jti"]
        username = payload["sub"]
        with self._connect() as conn:
            revoked = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)
            ).fetchone()
            if revoked:
                raise AuthError("Token has been revoked.")
            user_row = conn.execute(
                "SELECT role, disabled, token_version FROM users WHERE username = ?",
                (username,),
            ).fetchone()

        if not user_row:
            raise AuthError("User not found.")
        db_role, disabled, db_ver = user_row
        if disabled:
            raise AuthError("Account is disabled.")
        if int(payload["ver"]) != int(db_ver):
            raise AuthError("Token invalidated by account update.")

        return UserPrincipal(
            username=username,
            role=db_role,
            jti=jti,
        )

    def revoke_token(self, jti: Optional[str], expires_at: Optional[int] = None) -> None:
        if not jti:
            return
        exp = expires_at if expires_at is not None else int(time.time()) + self.token_ttl_seconds
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
                (jti, exp),
            )
            conn.commit()
