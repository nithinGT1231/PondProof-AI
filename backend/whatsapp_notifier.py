"""WhatsApp alert notifier for PONDPROOF AI (Official Meta Cloud API + Free CallMeBot 24/7)."""

from __future__ import annotations

import os
import re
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
GRAPH_API_VERSION = "v21.0"
CALLMEBOT_API_URL = "https://api.callmebot.com/whatsapp.php"


def _normalize_phone(raw: str) -> str:
    return re.sub(r"[^0-9]", "", str(raw or ""))


class MetaWhatsAppNotifier:
    """Thread-safe Meta WhatsApp Cloud API integration with cooldown protection."""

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
                CREATE TABLE IF NOT EXISTS whatsapp_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    enabled INTEGER NOT NULL DEFAULT 0,
                    provider TEXT NOT NULL DEFAULT 'meta',
                    phone_number_id TEXT NOT NULL DEFAULT '',
                    access_token TEXT NOT NULL DEFAULT '',
                    callmebot_apikey TEXT NOT NULL DEFAULT '',
                    recipient_phone TEXT NOT NULL DEFAULT '',
                    message_mode TEXT NOT NULL DEFAULT 'text',
                    cooldown_sec INTEGER NOT NULL DEFAULT 60,
                    do_min REAL NOT NULL DEFAULT 5.0,
                    temp_max REAL NOT NULL DEFAULT 32.0,
                    turb_max REAL NOT NULL DEFAULT 70.0,
                    tds_max REAL NOT NULL DEFAULT 28.0
                )
                """
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(whatsapp_config)").fetchall()}
            if "provider" not in cols:
                conn.execute("ALTER TABLE whatsapp_config ADD COLUMN provider TEXT NOT NULL DEFAULT 'meta'")
            if "callmebot_apikey" not in cols:
                conn.execute("ALTER TABLE whatsapp_config ADD COLUMN callmebot_apikey TEXT NOT NULL DEFAULT ''")
            existing = conn.execute("SELECT id FROM whatsapp_config WHERE id = 1").fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO whatsapp_config (
                        id, enabled, provider, phone_number_id, access_token, callmebot_apikey,
                        recipient_phone, message_mode, cooldown_sec, do_min, temp_max, turb_max, tds_max
                    ) VALUES (1, 0, 'meta', ?, ?, ?, ?, 'text', 60, 5.0, 32.0, 70.0, 28.0)
                    """,
                    (
                        os.environ.get("WHATSAPP_PHONE_NUMBER_ID", ""),
                        os.environ.get("WHATSAPP_ACCESS_TOKEN", ""),
                        os.environ.get("CALLMEBOT_APIKEY", ""),
                        _normalize_phone(os.environ.get("WHATSAPP_RECIPIENT", "")),
                    ),
                )
            conn.commit()

    def get_config(self, mask_token: bool = True) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT * FROM whatsapp_config WHERE id = 1").fetchone()
            token = str(row["access_token"] or "")
            masked = ""
            if token:
                masked = f"{token[:6]}...{token[-4:]}" if len(token) > 12 else "****"
            cmb_key = str(row["callmebot_apikey"] or "")
            cmb_masked = ""
            if cmb_key:
                cmb_masked = f"{cmb_key[:3]}...{cmb_key[-2:]}" if len(cmb_key) > 6 else "****"
            provider = str(row["provider"] or "meta").strip().lower()
            if provider not in ("meta", "callmebot"):
                provider = "meta"
            return {
                "enabled": bool(row["enabled"]),
                "provider": provider,
                "phone_number_id": str(row["phone_number_id"] or ""),
                "has_token": bool(token),
                "access_token_masked": masked if mask_token else token,
                "has_callmebot_key": bool(cmb_key),
                "callmebot_apikey_masked": cmb_masked if mask_token else cmb_key,
                "recipient_phone": str(row["recipient_phone"] or ""),
                "message_mode": str(row["message_mode"] or "text"),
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
                row = conn.execute("SELECT * FROM whatsapp_config WHERE id = 1").fetchone()
                enabled = 1 if bool(payload.get("enabled", bool(row["enabled"]))) else 0
                provider = str(payload.get("provider", row["provider"]) or "meta").strip().lower()
                if provider not in ("meta", "callmebot"):
                    provider = "meta"
                phone_id = str(payload.get("phone_number_id", row["phone_number_id"]) or "").strip()
                raw_token = str(payload.get("access_token", "") or "").strip()
                access_token = raw_token if raw_token else str(row["access_token"] or "")
                raw_cmb = str(payload.get("callmebot_apikey", "") or "").strip()
                callmebot_apikey = raw_cmb if raw_cmb else str(row["callmebot_apikey"] or "")
                recipient = _normalize_phone(payload.get("recipient_phone", row["recipient_phone"]))
                mode = str(payload.get("message_mode", row["message_mode"]) or "text")
                if mode not in ("text", "hello_world"):
                    mode = "text"
                cooldown = max(10, min(3600, int(payload.get("cooldown_sec", row["cooldown_sec"]) or 60)))

                thresholds = payload.get("thresholds") or {}
                do_min = float(thresholds.get("do_min", payload.get("do_min", row["do_min"])))
                temp_max = float(thresholds.get("temp_max", payload.get("temp_max", row["temp_max"])))
                turb_max = float(thresholds.get("turb_max", payload.get("turb_max", row["turb_max"])))
                tds_max = float(thresholds.get("tds_max", payload.get("tds_max", row["tds_max"])))

                conn.execute(
                    """
                    UPDATE whatsapp_config
                    SET enabled = ?, provider = ?, phone_number_id = ?, access_token = ?,
                        callmebot_apikey = ?, recipient_phone = ?, message_mode = ?, cooldown_sec = ?,
                        do_min = ?, temp_max = ?, turb_max = ?, tds_max = ?
                    WHERE id = 1
                    """,
                    (
                        enabled,
                        provider,
                        phone_id,
                        access_token,
                        callmebot_apikey,
                        recipient,
                        mode,
                        cooldown,
                        do_min,
                        temp_max,
                        turb_max,
                        tds_max,
                    ),
                )
                conn.commit()
        return self.get_config(mask_token=True)

    def _format_alert_text(self, snapshot: dict[str, Any], reasons: list[str]) -> str:
        r = snapshot.get("readings") or {}
        an = snapshot.get("analysis") or {}
        sp = snapshot.get("species_profile") or {}
        sp_name = sp.get("species_name") or "Aquaculture Pond"
        sugs = an.get("suggestions") or []
        source = snapshot.get("source_type", "LIVE")

        lines = [
            f"🚨 *PONDPROOF AI Alert* ({an.get('risk_level', 'ALERT')})",
            f"*Species:* {sp_name}",
            f"*Condition:* {an.get('pond_title', 'Threshold Reached')}",
            f"*Trigger:* {', '.join(reasons)}",
            "",
            "*Live Readings:*",
            f"• Dissolved O2: {float(r.get('do_mg_l', 0)):.1f} mg/L",
            f"• Temperature: {float(r.get('temp_c', 0)):.1f} °C",
            f"• pH Level: {float(r.get('ph', 0)):.2f}",
            f"• Salinity/TDS: {float(r.get('tds_ppt', 0)):.1f} ppt",
            f"• Turbidity: {float(r.get('turbidity_ntu', 0)):.1f} NTU",
        ]
        if sugs:
            lines.append("")
            lines.append("*Recommended Actions:*")
            for s in sugs[:2]:
                lines.append(f"- {s}")
        lines.append("")
        lines.append(f"Source: {source}")
        return "\n".join(lines)

    def _send_via_callmebot(self, body_text: str, recipient: str, api_key: str, trigger: str) -> dict[str, Any]:
        if not recipient or not api_key:
            err = "Missing Recipient WhatsApp number or CallMeBot API Key."
            with self._lock:
                self.last_delivery = {
                    "status": "error",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message_id": None,
                    "error": err,
                    "trigger": trigger,
                }
            return {"ok": False, "error": err}

        phone_param = f"+{recipient}" if not recipient.startswith("+") else recipient
        try:
            with httpx.Client(timeout=12.0) as client:
                resp = client.get(
                    CALLMEBOT_API_URL,
                    params={"phone": phone_param, "text": body_text, "apikey": api_key},
                )
            text_body = (resp.text or "").strip()
            lower_body = text_body.lower()
            has_err = (
                not (200 <= resp.status_code < 300)
                or "error" in lower_body
                or "invalid" in lower_body
                or "not registered" in lower_body
                or "not activated" in lower_body
            )
            if not has_err:
                with self._lock:
                    self.last_delivery = {
                        "status": "sent",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "message_id": "callmebot",
                        "error": None,
                        "trigger": trigger,
                    }
                return {"ok": True, "message_id": "callmebot", "provider": "callmebot"}

            err_msg = re.sub(r"<[^>]+>", " ", text_body).strip() or f"CallMeBot HTTP {resp.status_code}"
            err_msg = err_msg[:180]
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

    def send_message(self, body_text: str, trigger: str = "manual_test", force_mode: str | None = None) -> dict[str, Any]:
        cfg = self.get_config(mask_token=False)
        provider = cfg.get("provider", "meta")
        recipient = cfg["recipient_phone"]

        if provider == "callmebot":
            return self._send_via_callmebot(
                body_text=body_text,
                recipient=recipient,
                api_key=cfg.get("callmebot_apikey_masked", ""),
                trigger=trigger,
            )

        phone_id = cfg["phone_number_id"]
        token = cfg["access_token_masked"]
        mode = force_mode or cfg["message_mode"]

        if not phone_id or not token or not recipient:
            result = {
                "ok": False,
                "error": "Missing Meta Phone Number ID, Access Token, or Recipient WhatsApp number.",
            }
            with self._lock:
                self.last_delivery = {
                    "status": "error",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "message_id": None,
                    "error": result["error"],
                    "trigger": trigger,
                }
            return result

        url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{phone_id}/messages"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        if mode == "hello_world":
            payload: dict[str, Any] = {
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "template",
                "template": {"name": "hello_world", "language": {"code": "en_US"}},
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "text",
                "text": {"preview_url": False, "body": body_text},
            }

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url, headers=headers, json=payload)
            data = resp.json() if resp.content else {}
            if 200 <= resp.status_code < 300:
                msg_id = (data.get("messages") or [{}])[0].get("id")
                result = {"ok": True, "message_id": msg_id, "mode": mode}
                with self._lock:
                    self.last_delivery = {
                        "status": "sent",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "message_id": msg_id,
                        "error": None,
                        "trigger": trigger,
                    }
                return result

            err_msg = (data.get("error") or {}).get("message") or f"Meta API HTTP {resp.status_code}"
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
        """Evaluate live reading against thresholds and dispatch WhatsApp alert in background."""
        if not snapshot or not snapshot.get("has_live_data"):
            return
        cfg = self.get_config(mask_token=False)
        if not cfg["enabled"] or not cfg["recipient_phone"]:
            return
        if cfg.get("provider") == "callmebot":
            if not cfg.get("has_callmebot_key"):
                return
        elif not cfg["phone_number_id"] or not cfg["access_token_masked"]:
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

        text = self._format_alert_text(snapshot, reasons)
        thread = threading.Thread(
            target=self.send_message,
            args=(text,),
            kwargs={"trigger": alert_key},
            daemon=True,
        )
        thread.start()
