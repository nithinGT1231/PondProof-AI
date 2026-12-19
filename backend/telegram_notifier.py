"""Free 24/7 Telegram Bot API notifier for PONDPROOF AI (no 24-hour window or token expiry)."""

from __future__ import annotations

import html
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "pondproof.db"
TELEGRAM_API_BASE = "https://api.telegram.org"


class TelegramNotifier:
    """Thread-safe Telegram Bot API integration with cooldown protection."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._last_sent_ts: dict[str, float] = {}
        self.last_delivery: dict[str, Any] = {
            "status": "idle",
            "timestamp": None,
            "message_id": None,
            "error": None,
            "trigger": None,
        }
        self._init_table()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_table(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telegram_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    enabled INTEGER NOT NULL DEFAULT 0,
                    bot_token TEXT NOT NULL DEFAULT '',
                    chat_id TEXT NOT NULL DEFAULT '',
                    cooldown_sec INTEGER NOT NULL DEFAULT 60,
                    do_min REAL NOT NULL DEFAULT 5.0,
                    temp_max REAL NOT NULL DEFAULT 32.0,
                    turb_max REAL NOT NULL DEFAULT 70.0,
                    tds_max REAL NOT NULL DEFAULT 28.0
                )
                """
            )
            existing = conn.execute("SELECT id FROM telegram_config WHERE id = 1").fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO telegram_config (
                        id, enabled, bot_token, chat_id, cooldown_sec,
                        do_min, temp_max, turb_max, tds_max
                    ) VALUES (1, 0, ?, ?, 60, 5.0, 32.0, 70.0, 28.0)
                    """,
                    (
                        os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
                        os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
                    ),
                )
            conn.commit()

    def get_config(self, mask_token: bool = True) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT * FROM telegram_config WHERE id = 1").fetchone()
        token = str(row["bot_token"] or "")
        masked = ""
        if token:
            masked = f"{token[:8]}...{token[-4:]}" if len(token) > 14 else "****"
        return {
            "enabled": bool(row["enabled"]),
            "has_token": bool(token),
            "bot_token_masked": masked if mask_token else token,
            "chat_id": str(row["chat_id"] or ""),
            "cooldown_sec": int(row["cooldown_sec"] or 60),
            "thresholds": {
                "do_min": float(row["do_min"]),
                "temp_max": float(row["temp_max"]),
                "turb_max": float(row["turb_max"]),
                "tds_max": float(row["tds_max"]),
            },
            "last_delivery": dict(self.last_delivery),
        }

    def update_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT * FROM telegram_config WHERE id = 1").fetchone()
                enabled = 1 if bool(payload.get("enabled", bool(row["enabled"]))) else 0
                raw_token = str(payload.get("bot_token", "") or "").strip()
                bot_token = raw_token if raw_token else str(row["bot_token"] or "")
                chat_id = str(payload.get("chat_id", row["chat_id"]) or "").strip()
                cooldown = max(10, min(3600, int(payload.get("cooldown_sec", row["cooldown_sec"]) or 60)))

                thresholds = payload.get("thresholds") or {}
                do_min = float(thresholds.get("do_min", payload.get("do_min", row["do_min"])))
                temp_max = float(thresholds.get("temp_max", payload.get("temp_max", row["temp_max"])))
                turb_max = float(thresholds.get("turb_max", payload.get("turb_max", row["turb_max"])))
                tds_max = float(thresholds.get("tds_max", payload.get("tds_max", row["tds_max"])))

                conn.execute(
                    """
                    UPDATE telegram_config
                    SET enabled = ?, bot_token = ?, chat_id = ?, cooldown_sec = ?,
                        do_min = ?, temp_max = ?, turb_max = ?, tds_max = ?
                    WHERE id = 1
                    """,
                    (enabled, bot_token, chat_id, cooldown, do_min, temp_max, turb_max, tds_max),
                )
                conn.commit()
        return self.get_config(mask_token=True)

    def detect_chat_id(self, override_token: str = "") -> dict[str, Any]:
        """Fetch recent bot updates from Telegram getUpdates to discover the user's chat_id."""
        cfg = self.get_config(mask_token=False)
        token = override_token.strip() or cfg["bot_token_masked"]
        if not token:
            return {"ok": False, "error": "Enter your Telegram Bot Token first."}

        url = f"{TELEGRAM_API_BASE}/bot{token}/getUpdates"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(url, params={"limit": 20})
            data = resp.json() if resp.content else {}
            if not (200 <= resp.status_code < 300) or not data.get("ok"):
                err = data.get("description") or f"Telegram API HTTP {resp.status_code}"
                return {"ok": False, "error": err}

            updates = data.get("result") or []
            for upd in reversed(updates):
                msg = upd.get("message") or upd.get("edited_message") or upd.get("channel_post") or {}
                chat = msg.get("chat") or {}
                if chat.get("id") is not None:
                    chat_id = str(chat["id"])
                    username = chat.get("username") or chat.get("title") or chat.get("first_name") or ""
                    self.update_config({"bot_token": token, "chat_id": chat_id})
                    return {"ok": True, "chat_id": chat_id, "label": username}

            return {
                "ok": False,
                "error": "No messages found yet. Open your bot in Telegram, tap Start (or send 'hi'), then click Auto-Detect again.",
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _format_alert_html(self, snapshot: dict[str, Any], reasons: list[str]) -> str:
        r = snapshot.get("readings") or {}
        an = snapshot.get("analysis") or {}
        sp = snapshot.get("species_profile") or {}
        sp_name = html.escape(str(sp.get("species_name") or "Aquaculture Pond"))
        sugs = an.get("suggestions") or []
        source = html.escape(str(snapshot.get("source_type", "LIVE")))

        lines = [
            f"🚨 <b>PONDPROOF AI Alert</b> ({html.escape(str(an.get('risk_level', 'ALERT')))})",
            f"<b>Species:</b> {sp_name}",
            f"<b>Condition:</b> {html.escape(str(an.get('pond_title', 'Threshold Reached')))}",
            f"<b>Trigger:</b> {html.escape(', '.join(reasons))}",
            "",
            "<b>Live Readings:</b>",
            f"• Dissolved O₂: {float(r.get('do_mg_l', 0)):.1f} mg/L",
            f"• Temperature: {float(r.get('temp_c', 0)):.1f} °C",
            f"• pH Level: {float(r.get('ph', 0)):.2f}",
            f"• Salinity/TDS: {float(r.get('tds_ppt', 0)):.1f} ppt",
            f"• Turbidity: {float(r.get('turbidity_ntu', 0)):.1f} NTU",
        ]
        if sugs:
            lines.append("")
            lines.append("<b>Recommended Actions:</b>")
            for s in sugs[:3]:
                lines.append(f"• {html.escape(str(s))}")
        lines.append("")
        lines.append(f"<i>Source: {source}</i>")
        return "\n".join(lines)

    def send_message(self, body_html: str, trigger: str = "manual_test") -> dict[str, Any]:
        cfg = self.get_config(mask_token=False)
        token = cfg["bot_token_masked"]
        chat_id = cfg["chat_id"]

        if not token or not chat_id:
            err = "Missing Telegram Bot Token or Chat ID."
            with self._lock:
                self.last_delivery = {
                    "status": "error",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message_id": None,
                    "error": err,
                    "trigger": trigger,
                }
            return {"ok": False, "error": err}

        url = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": body_html,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, json=payload)
            data = resp.json() if resp.content else {}
            if 200 <= resp.status_code < 300 and data.get("ok"):
                msg_id = str((data.get("result") or {}).get("message_id") or "")
                with self._lock:
                    self.last_delivery = {
                        "status": "sent",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "message_id": msg_id,
                        "error": None,
                        "trigger": trigger,
                    }
                return {"ok": True, "message_id": msg_id}

            err_msg = data.get("description") or f"Telegram API HTTP {resp.status_code}"
            with self._lock:
                self.last_delivery = {
                    "status": "error",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message_id": None,
                    "error": err_msg,
                    "trigger": trigger,
                }
            return {"ok": False, "error": err_msg, "status_code": resp.status_code}
        except Exception as exc:
            err_msg = str(exc)
            with self._lock:
                self.last_delivery = {
                    "status": "error",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message_id": None,
                    "error": err_msg,
                    "trigger": trigger,
                }
            return {"ok": False, "error": err_msg}

    def maybe_notify_async(self, snapshot: dict[str, Any]) -> None:
        """Evaluate live reading against thresholds and dispatch Telegram alert in background."""
        if not snapshot or not snapshot.get("has_live_data"):
            return
        cfg = self.get_config(mask_token=False)
        if not cfg["enabled"] or not cfg["has_token"] or not cfg["chat_id"]:
            return

        r = snapshot.get("readings") or {}
        an = snapshot.get("analysis") or {}
        th = cfg["thresholds"]

        reasons: list[str] = []
        if float(r.get("do_mg_l", 99)) < th["do_min"]:
            reasons.append(f"Low DO ({float(r['do_mg_l']):.1f} < {th['do_min']:.1f})")
        if float(r.get("temp_c", 0)) > th["temp_max"]:
            reasons.append(f"High Temp ({float(r['temp_c']):.1f} > {th['temp_max']:.1f}°C)")
        if float(r.get("turbidity_ntu", 0)) > th["turb_max"]:
            reasons.append(f"High Turbidity ({float(r['turbidity_ntu']):.1f} > {th['turb_max']:.1f} NTU)")
        if float(r.get("tds_ppt", 0)) > th["tds_max"]:
            reasons.append(f"High Salinity ({float(r['tds_ppt']):.1f} > {th['tds_max']:.1f} ppt)")
        if an.get("risk_level") in ("CRITICAL", "ELEVATED", "SENSOR_FAULT") and not reasons:
            reasons.append(f"AI Risk: {an.get('risk_level')}")

        if not reasons:
            return

        alert_key = an.get("pond_nature", "threshold")
        now = time.time()
        with self._lock:
            last_ts = self._last_sent_ts.get(alert_key, 0.0)
            if now - last_ts < cfg["cooldown_sec"]:
                return
            self._last_sent_ts[alert_key] = now

        text = self._format_alert_html(snapshot, reasons)
        thread = threading.Thread(
            target=self.send_message,
            args=(text,),
            kwargs={"trigger": alert_key},
            daemon=True,
        )
        thread.start()
