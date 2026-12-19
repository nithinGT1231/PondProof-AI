"""PONDPROOF AI — R4 Role-Based Access Control (RBAC), Rate Limiting, Input Validation & Audit Trail."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "pondproof.db"

SENSITIVE_KEY_RE = re.compile(r"(password|pass_hash|secret|token|api_?key|authorization)", re.IGNORECASE)
SAFE_TEXT_RE = re.compile(r"[<>`]")

ROLE_PERMISSIONS: dict[str, dict[str, Any]] = {
    "farmer": {
        "label": "Farmer",
        "can": [
            "View live pond telemetry, charts & alerts",
            "Acknowledge critical pond alarms",
            "Log R3 guided checklist actions & run Pond Doctor scans",
        ],
        "cannot": [
            "Modify hardware overrides, R2 fault injection, or sensor reset",
            "Change species thresholds, notification secrets, or view Admin Audit Log",
        ],
    },
    "technician": {
        "label": "Technician",
        "can": [
            "All Farmer capabilities",
            "Control manual/sensor overrides, scenarios, R2 fault injection & benchmarks",
            "Record +30m R3 follow-ups & trigger test emergency siren",
        ],
        "cannot": [
            "Modify global farm species thresholds or Telegram/WhatsApp secrets",
            "View Admin-only Security Audit Log or reset rate limiters",
        ],
    },
    "admin": {
        "label": "Admin",
        "can": [
            "Full system permissions across Farmer & Technician capabilities",
            "Configure species safe thresholds & notification credentials (.env / masked)",
            "Inspect full R4 Security Audit Trail & manage rate limits",
        ],
        "cannot": [],
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_dotenv_if_present(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env without overriding already exported environment variables."""
    target = env_path or (ROOT_DIR / ".env")
    if not target.exists():
        return
    try:
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_EPHEMERAL_SECRET: str | None = None


def get_auth_secret() -> bytes:
    """Read HMAC signing secret strictly from environment / .env (never hardcoded)."""
    global _EPHEMERAL_SECRET
    load_dotenv_if_present()
    env_sec = os.environ.get("PONDPROOF_AUTH_SECRET", "").strip()
    if env_sec:
        return env_sec.encode("utf-8")
    if _EPHEMERAL_SECRET is None:
        _EPHEMERAL_SECRET = secrets.token_hex(32)
    return _EPHEMERAL_SECRET.encode("utf-8")


def hash_password(password: str, iterations: int = 240_000) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a 16-byte CSPRNG salt."""
    if not isinstance(password, str) or len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a candidate password against stored PBKDF2-HMAC-SHA256 hash in constant time."""
    if not isinstance(password, str) or not isinstance(stored_hash, str):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def create_jwt_token(username: str, role: str, display_name: str, ttl_sec: int = 43_200) -> str:
    """Issue an HS256-signed JWT session token."""
    now = int(time.time())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": username,
                "role": role,
                "display_name": display_name,
                "iat": now,
                "exp": now + int(ttl_sec),
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(get_auth_secret(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_jwt_token(token: str) -> dict[str, Any] | None:
    """Verify an HS256 JWT token signature and expiration."""
    if not token or not isinstance(token, str):
        return None
    parts = token.strip().split(".")
    if len(parts) != 3:
        return None
    header_b64, payload_b64, sig_b64 = parts
    try:
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(get_auth_secret(), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        role = str(payload.get("role") or "")
        if role not in ROLE_PERMISSIONS:
            return None
        return {
            "username": str(payload.get("sub") or ""),
            "role": role,
            "display_name": str(payload.get("display_name") or role.title()),
        }
    except Exception:
        return None


def redact_sensitive(obj: Any) -> Any:
    """Recursively mask sensitive keys before storing or returning structured details."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if SENSITIVE_KEY_RE.search(str(k)):
                out[k] = "[REDACTED]" if v else ""
            else:
                out[k] = redact_sensitive(v)
        return out
    if isinstance(obj, list):
        return [redact_sensitive(x) for x in obj]
    return obj


def sanitize_text(val: Any, max_len: int = 240, field_name: str = "text") -> str:
    if not isinstance(val, str):
        raise ValueError(f"{field_name} must be a string.")
    cleaned = val.strip()
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds maximum length of {max_len} characters.")
    if SAFE_TEXT_RE.search(cleaned):
        raise ValueError(f"{field_name} contains disallowed characters (<, >, or `).")
    return cleaned


def _validate_finite_float(val: Any, lo: float, hi: float, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a numeric value.")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be a finite number.")
    if fval < lo or fval > hi:
        raise ValueError(f"{name} ({fval}) must be between {lo} and {hi}.")
    return fval


def validate_login_payload(payload: Any) -> tuple[str, str]:
    if not isinstance(payload, dict):
        raise ValueError("Login payload must be a JSON object.")
    raw_user = payload.get("username") if "username" in payload else payload.get("email")
    username = sanitize_text(raw_user or "", max_len=120, field_name="username").lower()
    password = payload.get("password")
    if not isinstance(password, str) or not password or len(password) > 128:
        raise ValueError("Password must be a non-empty string up to 128 characters.")
    if not username:
        raise ValueError("Username or email is required.")
    return username, password


def validate_telemetry_payload(payload: Any) -> dict[str, Any]:
    """Validate incoming telemetry JSON strictly so malformed/hostile payloads return 400 cleanly."""
    if not isinstance(payload, dict):
        raise ValueError("Telemetry payload must be a JSON object.")
    bounds = {
        "do_mg_l": (0.0, 25.0),
        "temp_c": (-2.0, 55.0),
        "ph": (0.0, 14.0),
        "tds_ppt": (0.0, 80.0),
        "turbidity_ntu": (0.0, 1200.0),
    }
    for ch, (lo, hi) in bounds.items():
        if ch in payload:
            _validate_finite_float(payload[ch], lo, hi, ch)
    if "source_type" in payload and payload["source_type"] is not None:
        sanitize_text(str(payload["source_type"]), max_len=64, field_name="source_type")
    if "light_lux" in payload and payload["light_lux"] is not None:
        _validate_finite_float(payload["light_lux"], 0.0, 150000.0, "light_lux")
    return payload


def validate_thresholds_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Thresholds payload must be a JSON object.")
    th = payload.get("thresholds") if isinstance(payload.get("thresholds"), dict) else payload
    if not isinstance(th, dict) or not th:
        raise ValueError("At least one numeric threshold field is required.")
    limits = {
        "do_min": (1.0, 12.0),
        "temp_max": (18.0, 42.0),
        "turb_max": (5.0, 500.0),
        "tds_max": (0.5, 60.0),
    }
    for key, val in th.items():
        if key in limits:
            lo, hi = limits[key]
            _validate_finite_float(val, lo, hi, key)
    return payload


def validate_controls_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Controls payload must be a JSON object.")
    if "light_lux" in payload:
        _validate_finite_float(payload["light_lux"], 0.0, 150000.0, "light_lux")
    if "light_preset" in payload:
        preset = sanitize_text(str(payload["light_preset"]), max_len=32, field_name="light_preset")
        if preset not in ("night", "dusk", "cloudy", "daylight", "peak_sun"):
            raise ValueError(f"Unsupported light_preset: {preset}")
    for bkey in ("submerged", "aerator_running", "drop_packets"):
        if bkey in payload and not isinstance(payload[bkey], bool):
            raise ValueError(f"{bkey} must be a boolean.")
    if "frozen_channels" in payload:
        fc = payload["frozen_channels"]
        if not isinstance(fc, list) or len(fc) > 10:
            raise ValueError("frozen_channels must be a list of sensor names.")
        for ch in fc:
            sanitize_text(str(ch), max_len=32, field_name="frozen_channel")
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe per-(client_ip, bucket) sliding-window rate limiter returning HTTP 429 on excess."""

    DEFAULT_RULES: dict[str, tuple[int, int]] = {
        "auth": (12, 60),
        "action": (18, 30),
        "admin": (20, 30),
        "telemetry": (150, 60),
        "read": (240, 60),
        "r4_burst_test": (6, 30),
    }

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[tuple[str, str], deque[float]] = {}
        self.rules: dict[str, tuple[int, int]] = dict(self.DEFAULT_RULES)

    def check(self, client_ip: str, bucket: str) -> tuple[bool, int, int, int]:
        """Return (allowed, remaining, retry_after_sec, limit)."""
        limit, window_sec = self.rules.get(bucket, (60, 60))
        now = time.monotonic()
        cutoff = now - window_sec
        key = (str(client_ip or "127.0.0.1"), str(bucket))
        with self._lock:
            dq = self._windows.setdefault(key, deque())
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(math.ceil(window_sec - (now - dq[0]))))
                return False, 0, retry_after, limit
            dq.append(now)
            remaining = max(0, limit - len(dq))
            return True, remaining, 0, limit

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()

    def summary(self) -> dict[str, Any]:
        return {
            bucket: {"max_requests": lim, "window_seconds": win}
            for bucket, (lim, win) in self.rules.items()
        }


class SecurityManager:
    """Manages SQLite hashed user accounts, role checks, rate limiter, and immutable audit log."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        load_dotenv_if_present()
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.rate_limiter = SlidingWindowRateLimiter()
        self._init_tables()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self) -> None:
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE NOT NULL,
                        email TEXT UNIQUE NOT NULL,
                        role TEXT NOT NULL,
                        display_name TEXT NOT NULL,
                        password_hash TEXT NOT NULL,
                        active INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        username TEXT NOT NULL,
                        role TEXT NOT NULL,
                        action TEXT NOT NULL,
                        endpoint TEXT NOT NULL,
                        method TEXT NOT NULL,
                        status_code INTEGER NOT NULL,
                        client_ip TEXT NOT NULL,
                        detail TEXT NOT NULL
                    )
                    """
                )
                seed_accounts = [
                    (
                        "farmer",
                        "farmer@pondproof.ai",
                        "farmer",
                        "Farmer Account",
                        os.environ.get("PONDPROOF_FARMER_PASS", "farmer123"),
                    ),
                    (
                        "technician",
                        "tech@pondproof.ai",
                        "technician",
                        "Field Technician",
                        os.environ.get("PONDPROOF_TECH_PASS", "tech123"),
                    ),
                    (
                        "admin",
                        "admin@pondproof.ai",
                        "admin",
                        "Farm Admin",
                        os.environ.get("PONDPROOF_ADMIN_PASS", "admin123"),
                    ),
                ]
                for uname, email, role, dname, raw_pw in seed_accounts:
                    existing = conn.execute(
                        "SELECT id FROM users WHERE username = ?", (uname,)
                    ).fetchone()
                    if existing is None:
                        conn.execute(
                            """
                            INSERT INTO users (username, email, role, display_name, password_hash, active, created_at)
                            VALUES (?, ?, ?, ?, ?, 1, ?)
                            """,
                            (uname, email, role, dname, hash_password(raw_pw), _now_iso()),
                        )
                conn.commit()

    def authenticate(self, login_id: str, password: str) -> dict[str, Any] | None:
        key = login_id.strip().lower()
        alias_map = {"tech": "technician"}
        key = alias_map.get(key, key)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT username, email, role, display_name, password_hash, active FROM users WHERE username = ? OR email = ?",
                (key, key),
            ).fetchone()
        if row is None or not int(row["active"]):
            return None
        if not verify_password(password, str(row["password_hash"])):
            return None
        return {
            "username": str(row["username"]),
            "email": str(row["email"]),
            "role": str(row["role"]),
            "display_name": str(row["display_name"]),
        }

    def log_audit(
        self,
        *,
        username: str,
        role: str,
        action: str,
        endpoint: str,
        method: str,
        status_code: int,
        client_ip: str = "127.0.0.1",
        detail: str | dict[str, Any] = "",
    ) -> None:
        if isinstance(detail, dict):
            detail_str = json.dumps(redact_sensitive(detail))[:500]
        else:
            detail_str = str(detail)[:500]
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO audit_logs (timestamp, username, role, action, endpoint, method, status_code, client_ip, detail)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        _now_iso(),
                        str(username or "anonymous"),
                        str(role or "anonymous"),
                        str(action),
                        str(endpoint),
                        str(method),
                        int(status_code),
                        str(client_ip or "127.0.0.1"),
                        detail_str,
                    ),
                )
                conn.commit()

    def get_audit_logs(self, limit: int = 40) -> list[dict[str, Any]]:
        safe_limit = max(1, min(200, int(limit)))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, timestamp, username, role, action, endpoint, method, status_code, client_ip, detail "
                "FROM audit_logs ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_security_overview(self) -> dict[str, Any]:
        """Return safe non-secret summary of accounts (hash prefix only, never plaintext) and policies."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT username, email, role, display_name, password_hash, active, created_at FROM users ORDER BY id ASC"
            ).fetchall()
        accounts = []
        for r in rows:
            ph = str(r["password_hash"])
            alg = ph.split("$")[0] if "$" in ph else "hashed"
            accounts.append(
                {
                    "username": str(r["username"]),
                    "email": str(r["email"]),
                    "role": str(r["role"]),
                    "display_name": str(r["display_name"]),
                    "password_storage": f"{alg} (salted, 240k rounds — plaintext never stored)",
                    "active": bool(r["active"]),
                }
            )
        return {
            "auth_scheme": "HS256 Signed JWT (HttpOnly Cookie + Bearer Header)",
            "secret_source": ".env / environment (PONDPROOF_AUTH_SECRET) or CSPRNG fallback",
            "accounts": accounts,
            "role_permissions": ROLE_PERMISSIONS,
            "rate_limits": self.rate_limiter.summary(),
        }
