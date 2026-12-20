"""PONDPROOF AI — Frontier Aquaculture Modules.

Implements:
  1. Self-Healing Virtual Soft-Sensing (ML cross-channel reconstruction + CI)
  2. Bio-Acoustic Edge AI (surface hypoxia gasping, feeding clicks, aerator vibration)
  3. Federated Pond-to-Pond Outbreak Radar (anonymized canal-linked peer alerts)
  4. Vernacular Voice-First Co-Pilot (multilingual 15s spoken advisories)
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import hashlib
import io
import json
import math
import re
import sqlite3
import sys
import threading
import warnings
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

warnings.filterwarnings("ignore", message=r".*sklearn\.utils\.parallel\.delayed.*", category=UserWarning)

import joblib
import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.gemini_calibrator import ML_BASELINE_SAFE_RANGES, PHYSICAL_CHANNEL_BOUNDS
from ml.train_soft_sensors import CHANNELS, build_soft_sensor_inputs, train_and_save

DATA_DIR = ROOT_DIR / "data"
MODELS_DIR = ROOT_DIR / "models"
DB_PATH = DATA_DIR / "pondproof.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


# ==============================================================================
# 1. SELF-HEALING VIRTUAL SOFT-SENSING
# ==============================================================================


class VirtualSoftSensor:
    """Reconstructs faulty/frozen/dry sensor channels from healthy probes + diurnal history."""

    def __init__(self) -> None:
        bundle_path = MODELS_DIR / "soft_sensor_models.joblib"
        if not bundle_path.exists():
            train_and_save()
        try:
            bundle = joblib.load(bundle_path)
        except (TypeError, ValueError, AttributeError, EOFError, FileNotFoundError, ModuleNotFoundError):
            train_and_save()
            bundle = joblib.load(bundle_path)
        self.models: dict[str, Any] = bundle["models"]
        for m in self.models.values():
            if hasattr(m, "n_jobs"):
                m.n_jobs = 1
        self.metrics: dict[str, dict[str, float]] = bundle["metrics"]

    @staticmethod
    def _to_ml_space(ch: str, val: float, channel_meta: dict[str, dict[str, Any]]) -> float:
        a_lo, a_hi = channel_meta[ch]["safe"]
        b_lo, b_hi = ML_BASELINE_SAFE_RANGES[ch]
        if abs(a_lo - b_lo) < 1e-6 and abs(a_hi - b_hi) < 1e-6:
            return float(val)
        a_span = max(0.25, a_hi - a_lo)
        norm = (float(val) - a_lo) / a_span
        return float(b_lo + norm * (b_hi - b_lo))

    @staticmethod
    def _from_ml_space(ch: str, ml_val: float, channel_meta: dict[str, dict[str, Any]]) -> float:
        a_lo, a_hi = channel_meta[ch]["safe"]
        b_lo, b_hi = ML_BASELINE_SAFE_RANGES[ch]
        if abs(a_lo - b_lo) < 1e-6 and abs(a_hi - b_hi) < 1e-6:
            p_lo, p_hi = PHYSICAL_CHANNEL_BOUNDS[ch]
            return round(_clamp(ml_val, p_lo, p_hi), 3)
        b_span = max(0.25, b_hi - b_lo)
        norm = (float(ml_val) - b_lo) / b_span
        val = a_lo + norm * (a_hi - a_lo)
        p_lo, p_hi = PHYSICAL_CHANNEL_BOUNDS[ch]
        return round(_clamp(val, p_lo, p_hi), 3)

    def reconstruct(
        self,
        readings: dict[str, float],
        channel_status: dict[str, str],
        light_lux: float,
        channel_meta: dict[str, dict[str, Any]],
        history: list[dict[str, Any]],
        submerged: bool = True,
    ) -> dict[str, Any]:
        fault_channels = [ch for ch in CHANNELS if channel_status.get(ch) == "FAULT"]
        if not fault_channels:
            return {
                "active": False,
                "healed_channels": [],
                "estimates": {},
                "effective_readings": dict(readings),
                "summary": "All physical sensors trusted — soft-sensing standing by.",
            }

        healthy_count = len(CHANNELS) - len(fault_channels)
        # Seed ML-space vector using species-midpoint for faulty channels, actual for healthy ones
        ml_row: dict[str, float] = {}
        for ch in CHANNELS:
            if channel_status.get(ch) == "FAULT":
                b_lo, b_hi = ML_BASELINE_SAFE_RANGES[ch]
                # Use recent valid history median if available
                hist_vals = [
                    float((h.get("readings") or {})[ch])
                    for h in history[-10:]
                    if (h.get("trust") or {}).get("channel_status", {}).get(ch) == "OK"
                    and h.get("readings")
                ]
                if hist_vals:
                    ml_row[ch] = self._to_ml_space(ch, float(np.median(hist_vals)), channel_meta)
                else:
                    ml_row[ch] = (b_lo + b_hi) / 2.0
            else:
                ml_row[ch] = self._to_ml_space(ch, readings[ch], channel_meta)

        estimates: dict[str, dict[str, Any]] = {}
        effective = dict(readings)

        for ch in fault_channels:
            df_in = build_soft_sensor_inputs(
                pd.DataFrame([{**ml_row, "light_lux": light_lux}]),
                ch,
            )
            pred_ml = float(self.models[ch].predict(df_in)[0])
            pred_species = self._from_ml_space(ch, pred_ml, channel_meta)

            # Blend with recent trusted history if available for temporal continuity
            hist_vals = [
                float((h.get("readings") or {})[ch])
                for h in history[-6:]
                if (h.get("trust") or {}).get("channel_status", {}).get(ch) == "OK"
                and h.get("readings")
            ]
            if hist_vals and submerged:
                blended = 0.65 * pred_species + 0.35 * float(np.mean(hist_vals))
            elif hist_vals:
                blended = 0.35 * pred_species + 0.65 * float(np.mean(hist_vals))
            else:
                blended = pred_species

            a_lo, a_hi = channel_meta[ch]["safe"]
            b_lo, b_hi = ML_BASELINE_SAFE_RANGES[ch]
            scale = max(0.3, (a_hi - a_lo) / max(0.25, b_hi - b_lo))
            hw = float(self.metrics[ch]["ci_90_halfwidth"]) * scale
            if healthy_count < 3:
                hw *= 1.65

            p_lo, p_hi = PHYSICAL_CHANNEL_BOUNDS[ch]
            est_val = round(_clamp(blended, p_lo, p_hi), 2)
            ci_low = round(_clamp(est_val - hw, p_lo, p_hi), 2)
            ci_high = round(_clamp(est_val + hw, p_lo, p_hi), 2)

            conf = max(42.0, min(94.0, 52.0 + healthy_count * 8.2))
            if not submerged:
                conf = min(conf, 58.0)

            effective[ch] = est_val
            ml_row[ch] = self._to_ml_space(ch, est_val, channel_meta)
            estimates[ch] = {
                "value": est_val,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "confidence_pct": round(conf, 1),
                "healthy_inputs_used": healthy_count,
                "method": "ML Cross-Channel + Diurnal Regressor",
            }

        desc_parts = [
            f"{channel_meta[ch]['label']} ≈ {estimates[ch]['value']} (±{round((estimates[ch]['ci_high'] - estimates[ch]['ci_low']) / 2, 2)} {channel_meta[ch]['unit']})"
            for ch in fault_channels
        ]
        return {
            "active": True,
            "healed_channels": fault_channels,
            "estimates": estimates,
            "effective_readings": effective,
            "summary": "Virtual Soft-Sensor active: " + "; ".join(desc_parts),
        }


# ==============================================================================
# 2. BIO-ACOUSTIC EDGE AI
# ==============================================================================


class BioAcousticAnalyzer:
    """Evaluates underwater/surface acoustic & aerator motor vibration telemetry."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._latest: dict[str, Any] = {
            "has_data": False,
            "timestamp": _now_iso(),
            "source": "STANDBY",
            "surface_gasp_index": 8.0,
            "feed_click_rate_hz": 44.0,
            "aerator_vib_rms": 1.6,
            "status": "NORMAL",
            "title": "Bio-Acoustic Edge AI Ready",
            "summary": "Awaiting microphone FFT or ESP32 piezo acoustic/vibration telemetry.",
            "flags": [],
            "suggestions": [
                "Tap 'Sample Pond Mic' or adjust acoustic inputs in Analytics to run bio-acoustic fusion."
            ],
        }
        self._init_table()
        self._load_latest()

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
                CREATE TABLE IF NOT EXISTS bio_acoustic_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    source TEXT NOT NULL,
                    surface_gasp_index REAL NOT NULL,
                    feed_click_rate_hz REAL NOT NULL,
                    aerator_vib_rms REAL NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _load_latest(self) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM bio_acoustic_events ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if row:
            try:
                self._latest = json.loads(row["payload_json"])
            except json.JSONDecodeError:
                pass

    def ingest(self, payload: dict[str, Any], persist: bool = True) -> dict[str, Any]:
        gasp = round(_clamp(payload.get("surface_gasp_index", 12.0), 0.0, 100.0), 1)
        clicks = round(_clamp(payload.get("feed_click_rate_hz", 42.0), 0.0, 120.0), 1)
        vib = round(_clamp(payload.get("aerator_vib_rms", 1.8), 0.0, 15.0), 2)
        source = str(payload.get("source") or "EDGE_PIEZO_SIM").strip()

        flags: list[str] = []
        suggestions: list[str] = []
        status = "NORMAL"

        if gasp >= 55.0:
            flags.append("SURFACE_HYPOXIA_GASPING")
            suggestions.append(
                f"High surface gasping energy ({gasp}/100) confirms biological hypoxia distress — run backup aerators now."
            )
            status = "CRITICAL"
        if vib >= 6.5:
            flags.append("AERATOR_BEARING_FAULT")
            suggestions.append(
                f"Aerator vibration elevated ({vib} mm/s RMS) — inspect paddlewheel shaft, coupling, and belt tension."
            )
            if status == "NORMAL":
                status = "ELEVATED"
        if clicks < 14.0:
            flags.append("LOW_FEEDING_CLICKS")
            suggestions.append(
                f"Feeding click density dropped to {clicks} Hz — pause or cut feed ration by 50% to avoid bottom sludge."
            )
            if status == "NORMAL":
                status = "WATCH"

        if not flags:
            title = "Acoustic & Mechanical Profile Healthy"
            summary = (
                f"Normal feeding activity ({clicks} Hz clicks), low surface gasping ({gasp}/100), "
                f"and smooth aerator vibration ({vib} mm/s)."
            )
            suggestions.append("Bio-acoustic second opinion aligns with healthy pond behavior.")
        else:
            title = " • ".join(f.replace("_", " ").title() for f in flags)
            summary = (
                f"Acoustic Edge AI detected {', '.join(flags)} "
                f"(Gasp {gasp}/100, Clicks {clicks} Hz, Aerator Vib {vib} mm/s)."
            )

        state = {
            "has_data": True,
            "timestamp": _now_iso(),
            "source": source,
            "surface_gasp_index": gasp,
            "feed_click_rate_hz": clicks,
            "aerator_vib_rms": vib,
            "status": status,
            "title": title,
            "summary": summary,
            "flags": flags,
            "suggestions": suggestions,
        }
        with self._lock:
            self._latest = state
            if persist:
                with self._connect() as conn:
                    conn.execute(
                        """
                        INSERT INTO bio_acoustic_events (
                            timestamp, source, surface_gasp_index, feed_click_rate_hz,
                            aerator_vib_rms, status, payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (state["timestamp"], source, gasp, clicks, vib, status, json.dumps(state)),
                    )
                    conn.commit()
        return state

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._latest)


# ==============================================================================
# 3. FEDERATED POND-TO-POND OUTBREAK RADAR
# ==============================================================================


class FederatedOutbreakRadar:
    """Privacy-preserving regional canal anomaly & outbreak sharing mesh."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_and_seed()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_and_seed(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS federated_radar_nodes (
                    node_id TEXT PRIMARY KEY,
                    node_alias TEXT NOT NULL,
                    canal_zone TEXT NOT NULL,
                    distance_km REAL NOT NULL,
                    is_upstream INTEGER NOT NULL DEFAULT 0,
                    pond_nature TEXT NOT NULL,
                    risk_score REAL NOT NULL,
                    disease_alert TEXT NOT NULL,
                    anomaly_vector_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM federated_radar_nodes").fetchone()[0]
            if count == 0:
                now = _now_iso()
                seeds = [
                    ("node_local", "Pond A (This Farm)", "Main Canal Sector B", 0.0, 0, "balanced_productive", 12.0, "NONE"),
                    ("node_up_1", "Upstream Peer #01 (Anon)", "Main Canal Intake (North)", 1.4, 1, "balanced_productive", 18.0, "NONE"),
                    ("node_up_2", "Upstream Peer #02 (Anon)", "Feeder Drain #4", 2.6, 1, "balanced_productive", 22.0, "NONE"),
                    ("node_dn_1", "Downstream Peer #03 (Anon)", "Estuary Outlet", 3.8, 0, "balanced_productive", 15.0, "NONE"),
                ]
                for nid, alias, zone, dist, up, nat, risk, dis in seeds:
                    vec_hash = hashlib.sha256(f"{nid}:{nat}:{risk}:{dis}".encode()).hexdigest()[:12]
                    conn.execute(
                        """
                        INSERT INTO federated_radar_nodes (
                            node_id, node_alias, canal_zone, distance_km, is_upstream,
                            pond_nature, risk_score, disease_alert, anomaly_vector_hash, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (nid, alias, zone, dist, up, nat, risk, dis, vec_hash, now),
                    )
            conn.commit()

    def broadcast_local(
        self,
        snapshot: dict[str, Any] | None,
        pond_doctor_latest: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        an = (snapshot or {}).get("analysis") or {}
        nat = str(an.get("pond_nature") or "balanced_productive")
        risk = float(an.get("risk_score") or 12.0)
        dis = "NONE"
        if pond_doctor_latest and pond_doctor_latest.get("primary_diagnosis") not in (None, "healthy_tissue"):
            dis = f"{pond_doctor_latest['primary_diagnosis']} ({pond_doctor_latest['fused_severity']})"
        now = _now_iso()
        vec_hash = hashlib.sha256(f"node_local:{nat}:{risk:.1f}:{dis}:{now}".encode()).hexdigest()[:12]

        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE federated_radar_nodes
                    SET pond_nature = ?, risk_score = ?, disease_alert = ?, anomaly_vector_hash = ?, updated_at = ?
                    WHERE node_id = 'node_local'
                    """,
                    (nat, round(risk, 1), dis, vec_hash, now),
                )
                conn.commit()
        return self.get_radar_state()

    def simulate_peer_outbreak(self, scenario: str = "upstream_bloom_crash") -> dict[str, Any]:
        now = _now_iso()
        if scenario == "clear":
            updates = [
                ("node_up_1", "balanced_productive", 18.0, "NONE"),
                ("node_up_2", "balanced_productive", 20.0, "NONE"),
            ]
        elif scenario == "upstream_disease":
            updates = [
                ("node_up_1", "organic_decay_bloom_crash", 76.0, "eus_ulcer_lesion (HIGH)"),
            ]
        else:
            updates = [
                ("node_up_2", "organic_decay_bloom_crash", 84.0, "columnaris_white_patch (MODERATE)"),
            ]

        with self._lock:
            with self._connect() as conn:
                for nid, nat, risk, dis in updates:
                    vec_hash = hashlib.sha256(f"{nid}:{nat}:{risk}:{dis}:{now}".encode()).hexdigest()[:12]
                    conn.execute(
                        """
                        UPDATE federated_radar_nodes
                        SET pond_nature = ?, risk_score = ?, disease_alert = ?, anomaly_vector_hash = ?, updated_at = ?
                        WHERE node_id = ?
                        """,
                        (nat, risk, dis, vec_hash, now, nid),
                    )
                conn.commit()
        return self.get_radar_state()

    def get_radar_state(self) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM federated_radar_nodes ORDER BY distance_km ASC"
                ).fetchall()

        nodes = [dict(r) for r in rows]
        peers = [n for n in nodes if n["node_id"] != "node_local"]
        upstream_alerts = [
            n for n in peers if n["is_upstream"] and (float(n["risk_score"]) >= 55.0 or n["disease_alert"] != "NONE")
        ]
        regional_risk = round(
            float(np.mean([float(n["risk_score"]) for n in peers])) if peers else 15.0,
            1,
        )

        warnings: list[str] = []
        for n in upstream_alerts:
            dis_note = f" + {n['disease_alert']}" if n["disease_alert"] != "NONE" else ""
            warnings.append(
                f"{n['node_alias']} ({n['distance_km']} km upstream in {n['canal_zone']}) flagged "
                f"{n['pond_nature'].replace('_', ' ')}{dis_note} (Risk {n['risk_score']:.0f}%). "
                f"Hold canal water intake for 24–48h & pre-aerate."
            )

        return {
            "regional_outbreak_risk_pct": regional_risk,
            "status": "WARNING" if upstream_alerts else "CLEAR",
            "upstream_alert_count": len(upstream_alerts),
            "warnings": warnings,
            "privacy_note": "Zero farm financials or personal identity shared — only hashed anomaly vectors.",
            "nodes": nodes,
        }


# ==============================================================================
# 4. VERNACULAR VOICE-FIRST FARMER CO-PILOT
# ==============================================================================


SUPPORTED_VOICE_LANGUAGES: dict[str, dict[str, str]] = {
    "en": {
        "name": "English",
        "bcp47": "en-IN",
        "neural_voice": "en-IN-NeerjaExpressiveNeural",
        "gtts_lang": "en",
        "region": "All India",
    },
    "te": {
        "name": "తెలుగు (Telugu)",
        "bcp47": "te-IN",
        "neural_voice": "te-IN-ShrutiNeural",
        "gtts_lang": "te",
        "region": "Andhra Pradesh & Telangana",
    },
    "hi": {
        "name": "हिन्दी (Hindi)",
        "bcp47": "hi-IN",
        "neural_voice": "hi-IN-SwaraNeural",
        "gtts_lang": "hi",
        "region": "North & Central India",
    },
    "ta": {
        "name": "தமிழ் (Tamil)",
        "bcp47": "ta-IN",
        "neural_voice": "ta-IN-PallaviNeural",
        "gtts_lang": "ta",
        "region": "Tamil Nadu",
    },
    "kn": {
        "name": "ಕನ್ನಡ (Kannada)",
        "bcp47": "kn-IN",
        "neural_voice": "kn-IN-SapnaNeural",
        "gtts_lang": "kn",
        "region": "Karnataka",
    },
    "ml": {
        "name": "മലയാളം (Malayalam)",
        "bcp47": "ml-IN",
        "neural_voice": "ml-IN-SobhanaNeural",
        "gtts_lang": "ml",
        "region": "Kerala",
    },
    "bn": {
        "name": "বাংলা (Bengali)",
        "bcp47": "bn-IN",
        "neural_voice": "bn-IN-TanishaaNeural",
        "gtts_lang": "bn",
        "region": "West Bengal",
    },
    "or": {
        "name": "ଓଡ଼ିଆ (Odia)",
        "bcp47": "or-IN",
        "neural_voice": "",
        "gtts_lang": "",
        "region": "Odisha",
    },
}

_TTS_CACHE_LOCK = threading.Lock()
_TTS_AUDIO_CACHE: OrderedDict[tuple[str, str, str], tuple[bytes, str]] = OrderedDict()
_TTS_CACHE_MAX_ITEMS = 64


def prepare_tts_text(text: str, lang: str = "en") -> str:
    """Normalize symbols, emojis, and aquaculture units for crisp spoken clarity."""
    clean = str(text or "").strip()
    if not clean:
        return ""
    # Remove decorative emojis & UI glyphs that cause robotic reading pauses
    clean = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf✓⚠🔊🔔❓🛡️🌾🔧]+", " ", clean)
    clean = clean.replace("—", ", ").replace("•", ", ").replace("→", ", ")
    code = lang if lang in SUPPORTED_VOICE_LANGUAGES else "en"

    if code == "en":
        clean = re.sub(r"\bDO\b", "dissolved oxygen", clean)
        clean = re.sub(r"\bpH\b", "P H", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\bTDS\b", "salinity", clean, flags=re.IGNORECASE)
        clean = clean.replace("mg/L", "milligrams per liter")
        clean = clean.replace("°C", " degrees Celsius")
        clean = re.sub(r"\bNTU\b", "N T U", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\bppt\b", "parts per thousand", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\bR2\b", "R 2", clean)
    elif code == "te":
        clean = clean.replace("AI", "ఏ ఐ").replace("pH", "పి హెచ్").replace("DO", "ఆక్సిజన్")
        clean = clean.replace("mg/L", "ఎంజీ పర్ లీటర్").replace("°C", " డిగ్రీలు")
    elif code == "hi":
        clean = clean.replace("AI", "ए आई").replace("pH", "पी एच").replace("DO", "ऑक्सीजन")
        clean = clean.replace("mg/L", "मिलीग्राम प्रति लीटर").replace("°C", " डिग्री")
    elif code == "ta":
        clean = clean.replace("AI", "ஏ ஐ").replace("pH", "பி ஹெச்").replace("DO", "ஆக்ஸிஜன்")
        clean = clean.replace("mg/L", "மில்லிகிராம்").replace("°C", " டிகிரி")
    elif code == "kn":
        clean = clean.replace("AI", "ಎ ಐ").replace("pH", "ಪಿ ಎಚ್").replace("DO", "ಆಮ್ಲಜನಕ")
        clean = clean.replace("mg/L", "ಮಿಲಿಗ್ರಾಂ").replace("°C", " ಡಿಗ್ರಿ")
    elif code == "ml":
        clean = clean.replace("AI", "എ ഐ").replace("pH", "പി എച്ച്").replace("DO", "ഓക്സിജൻ")
        clean = clean.replace("mg/L", "മില്ലിഗ്രാം").replace("°C", " ഡിഗ്രി")
    elif code == "bn":
        clean = clean.replace("AI", "এ আই").replace("pH", "পি এইচ").replace("DO", "অক্সিজেন")
        clean = clean.replace("mg/L", "মিলিগ্রাম").replace("°C", " ডিগ্রি")

    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:900]


def _synthesize_edge_tts_sync(spoken_text: str, voice_name: str) -> bytes:
    import edge_tts  # type: ignore

    async def _run() -> bytes:
        comm = edge_tts.Communicate(spoken_text, voice_name, rate="-4%")
        parts: list[bytes] = []
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                parts.append(chunk["data"])
        return b"".join(parts)

    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        audio = loop.run_until_complete(_run())
    finally:
        asyncio.set_event_loop(None)
        loop.close()
    if not audio:
        raise RuntimeError("Edge neural TTS returned empty audio.")
    return audio


def _synthesize_gtts_sync(spoken_text: str, gtts_lang: str) -> bytes:
    from gtts import gTTS  # type: ignore

    buf = io.BytesIO()
    tts = gTTS(text=spoken_text, lang=gtts_lang, tld="co.in", slow=False)
    tts.write_to_fp(buf)
    audio = buf.getvalue()
    if not audio:
        raise RuntimeError("Google TTS returned empty audio.")
    return audio


def synthesize_crisp_tts_audio(
    text: str,
    lang: str = "en",
    engine_pref: str = "auto",
) -> tuple[bytes, str]:
    """Synthesize crystal-clear MP3 audio via Neural HD (edge-tts) or Google Voice (gTTS)."""
    code = lang if lang in SUPPORTED_VOICE_LANGUAGES else "en"
    meta = SUPPORTED_VOICE_LANGUAGES[code]
    spoken_text = prepare_tts_text(text, code)
    if not spoken_text:
        raise ValueError("Text for voice synthesis cannot be empty.")

    pref = str(engine_pref or "auto").strip().lower()
    if pref not in {"auto", "neural", "google"}:
        pref = "auto"
    cache_key = (code, pref, spoken_text)
    with _TTS_CACHE_LOCK:
        cached = _TTS_AUDIO_CACHE.get(cache_key)
        if cached is not None:
            _TTS_AUDIO_CACHE.move_to_end(cache_key)
            return cached

    neural_voice = meta.get("neural_voice", "")
    gtts_lang = meta.get("gtts_lang", "")
    attempts: list[tuple[str, Any]] = []
    if pref == "neural":
        if neural_voice:
            attempts.append(("neural-hd", lambda: _synthesize_edge_tts_sync(spoken_text, neural_voice)))
        if gtts_lang:
            attempts.append(("google-tts", lambda: _synthesize_gtts_sync(spoken_text, gtts_lang)))
    else:
        # Fast Google Voice (gTTS co.in ~0.6s) primary, Neural HD automatic fallback
        if gtts_lang:
            attempts.append(("google-tts", lambda: _synthesize_gtts_sync(spoken_text, gtts_lang)))
        if neural_voice:
            attempts.append(("neural-hd", lambda: _synthesize_edge_tts_sync(spoken_text, neural_voice)))

    last_err: Exception | None = None
    for engine_label, fn in attempts:
        try:
            audio = fn()
            with _TTS_CACHE_LOCK:
                _TTS_AUDIO_CACHE[cache_key] = (audio, engine_label)
                _TTS_AUDIO_CACHE.move_to_end(cache_key)
                while len(_TTS_AUDIO_CACHE) > _TTS_CACHE_MAX_ITEMS:
                    _TTS_AUDIO_CACHE.popitem(last=False)
            return audio, engine_label
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"Crisp audio synthesis unavailable for {code}: {last_err}")


def build_voice_advisory(
    state: dict[str, Any],
    lang: str = "en",
    pond_doctor_latest: dict[str, Any] | None = None,
    radar_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a clear, natural vernacular spoken farmer briefing."""
    code = lang if lang in SUPPORTED_VOICE_LANGUAGES else "en"
    lang_meta = SUPPORTED_VOICE_LANGUAGES[code]

    latest = state.get("latest") or {}
    species_name = ((state.get("species_profile") or {}).get("species_name") or "pond").split("(")[0].strip()

    if not latest.get("has_live_data") or not latest.get("readings"):
        waiting_map = {
            "en": f"PondProof is ready for your {species_name} pond. Please connect the pond sensor to begin live monitoring.",
            "te": f"పాండ్‌ప్రూఫ్ {species_name} చెరువు కోసం సిద్ధంగా ఉంది. దయచేసి సెన్సార్‌ను కనెక్ట్ చేయండి.",
            "hi": f"पॉन्डप्रूफ {species_name} तालाब के लिए तैयार है। कृपया सेंसर कनेक्ट करें।",
            "ta": f"பாண்ட்ப்ரூஃப் {species_name} குளத்திற்கு தயாராக உள்ளது. தயவுசெய்து சென்சாரை இணைக்கவும்.",
            "kn": f"ಪಾಂಡ್‌ಪ್ರೂಫ್ {species_name} ಕೆರೆಗೆ ಸಿದ್ಧವಾಗಿದೆ. ದಯವಿಟ್ಟು ಸೆನ್ಸಾರ್ ಅನ್ನು ಸಂಪರ್ಕಿಸಿ.",
            "ml": f"പോണ്ട്പ്രൂഫ് {species_name} കുളത്തിനായി തയ്യാറാണ്. ദയവായി സെൻസർ ബന്ധിപ്പിക്കുക.",
            "bn": f"পন্ডপ্রুফ {species_name} পুকুরের জন্য প্রস্তুত। অনুগ্রহ করে সেন্সর সংযুক্ত করুন।",
            "or": f"ପଣ୍ଡପ୍ରୁଫ୍ {species_name} ପୋଖରୀ ପାଇଁ ପ୍ରସ୍ତୁତ। ଦୟାକରି ସେନ୍ସର ସଂଯୋଗ କରନ୍ତୁ।",
        }
        return {
            "lang": code,
            "language_name": lang_meta["name"],
            "speech_lang": lang_meta["bcp47"],
            "headline": "Awaiting Live Readings",
            "script": waiting_map[code],
        }

    soft = latest.get("soft_sensing") or {}
    r = soft.get("effective_readings") or latest["readings"]
    an = latest.get("analysis") or {}
    risk_level = str(an.get("risk_level") or "NORMAL")
    do_v = float(r["do_mg_l"])
    temp_v = float(r["temp_c"])
    ph_v = float(r["ph"])
    sugs = an.get("suggestions") or []
    top_action = sugs[0] if sugs else "Keep monitoring normally."

    is_healthy = risk_level == "NORMAL"
    has_disease = bool(
        pond_doctor_latest and pond_doctor_latest.get("primary_diagnosis") not in (None, "healthy_tissue")
    )
    has_radar = bool(radar_state and radar_state.get("upstream_alert_count", 0) > 0)

    if code == "te":
        status_txt = "చెరువు నీరు ఆరోగ్యంగా ఉంది" if is_healthy else "చెరువులో తక్షణ జాగ్రత్త అవసరం"
        script = (
            f"రైతు సోదరా, {species_name} చెరువు నివేదిక. {status_txt}. "
            f"కరిగిన ఆక్సిజన్ {do_v:.1f}, ఉష్ణోగ్రత {temp_v:.1f} డిగ్రీలు, పి హెచ్ {ph_v:.1f} గా ఉంది. "
        )
        if not is_healthy:
            script += "దయచేసి వెంటనే ఏరేటర్లు ఆన్ చేయండి, మరియు తదుపరి మేతను తగ్గించండి. "
        else:
            script += "సాధారణ మేత మరియు ఏరేషన్ కొనసాగించండి. "
        if has_disease:
            script += "పాండ్ డాక్టర్ చేపలో వ్యాధి లక్షణాలు గుర్తించింది, చికిత్స చూడండి. "
        if has_radar:
            script += "సమీప కాలువ నుండి హెచ్చరిక ఉంది, కొత్త నీరు తీసుకోవద్దు."
    elif code == "hi":
        status_txt = "तालाब का पानी स्वस्थ है" if is_healthy else "तालाब में तुरंत ध्यान देने की जरूरत है"
        script = (
            f"किसान भाई, {species_name} तालाब की रिपोर्ट। {status_txt}। "
            f"घुलित ऑक्सीजन {do_v:.1f}, तापमान {temp_v:.1f} डिग्री, और पी एच {ph_v:.1f} है। "
        )
        if not is_healthy:
            script += "तुरंत एरेटर चालू करें, और अगली खुराक कम करें। "
        else:
            script += "सामान्य चारा और एरेशन जारी रखें। "
        if has_disease:
            script += "पॉन्ड डॉक्टर ने मछली में रोग के संकेत पाए हैं, उपचार देखें। "
        if has_radar:
            script += "ऊपरी नहर से अलर्ट मिला है, अभी नया पानी न भरें।"
    elif code == "ta":
        status_txt = "குளம் ஆரோக்கியமாக உள்ளது" if is_healthy else "குளத்திற்கு உடனடி கவனம் தேவை"
        script = (
            f"விவசாயி நண்பரே, {species_name} குளம் தகவல். {status_txt}. "
            f"ஆக்ஸிஜன் {do_v:.1f}, வெப்பநிலை {temp_v:.1f} டிகிரி, பி ஹெச் {ph_v:.1f} ஆக உள்ளது. "
        )
        script += "உடனே ஏரேட்டரை இயக்கவும், தீவனத்தை குறைக்கவும். " if not is_healthy else "வழக்கமான தீவனம் தொடரலாம். "
        if has_disease:
            script += "பாண்ட் டாக்டர் நோய் அறிகுறிகளை கண்டறிந்துள்ளது, சிகிச்சையை பார்க்கவும். "
        if has_radar:
            script += "கால்வாய் எச்சரிக்கை உள்ளது, புதிய தண்ணீர் எடுக்க வேண்டாம்."
    elif code == "kn":
        status_txt = "ಕೆರೆಯ ನೀರು ಆರೋಗ್ಯಕರವಾಗಿದೆ" if is_healthy else "ಕೆರೆಯಲ್ಲಿ ತಕ್ಷಣ ಗಮನ ಅಗತ್ಯವಿದೆ"
        script = (
            f"ರೈತ ಮಿತ್ರರೇ, {species_name} ಕೆರೆಯ ವರದಿ. {status_txt}. "
            f"ಆಮ್ಲಜನಕ {do_v:.1f}, ಉಷ್ಣಾಂಶ {temp_v:.1f} ಡಿಗ್ರಿ, ಮತ್ತು ಪಿ ಎಚ್ {ph_v:.1f} ಇದೆ. "
        )
        script += "ತಕ್ಷಣ ಏರೇಟರ್‌ಗಳನ್ನು ಆನ್ ಮಾಡಿ, ಮತ್ತು ಆಹಾರವನ್ನು ಕಡಿಮೆ ಮಾಡಿ. " if not is_healthy else "ಸಾಮಾನ್ಯ ಆಹಾರ ಮತ್ತು ಏರೇಶನ್ ಮುಂದುವರಿಸಿ. "
        if has_disease:
            script += "ಪಾಂಡ್ ಡಾಕ್ಟರ್ ರೋಗದ ಲಕ್ಷಣಗಳನ್ನು ಪತ್ತೆಹಚ್ಚಿದೆ, ಚಿಕಿತ್ಸೆಯನ್ನು ಪರಿಶೀಲಿಸಿ. "
        if has_radar:
            script += "ಹತ್ತಿರದ ಕಾಲುವೆಯಿಂದ ಎಚ್ಚರಿಕೆ ಇದೆ, ಹೊಸ ನೀರು ತುಂಬಿಸಬೇಡಿ."
    elif code == "ml":
        status_txt = "കുളത്തിലെ വെള്ളം സുരക്ഷിതമാണ്" if is_healthy else "കുളത്തിൽ അടിയന്തര ശ്രദ്ധ ആവശ്യമാണ്"
        script = (
            f"കർഷക സുഹൃത്തേ, {species_name} കുളത്തിന്റെ വിവരങ്ങൾ. {status_txt}. "
            f"ഓക്സിജൻ {do_v:.1f}, താപനില {temp_v:.1f} ഡിഗ്രി, പി എച്ച് {ph_v:.1f} ആണ്. "
        )
        script += "ഉടൻ എയറേറ്ററുകൾ പ്രവർത്തിപ്പിക്കുക, തീറ്റ കുറയ്ക്കുക. " if not is_healthy else "സാധാരണ തീറ്റയും എയറേഷനും തുടരാം. "
        if has_disease:
            script += "പോണ്ട് ഡോക്ടർ രോഗലക്ഷണങ്ങൾ കണ്ടെത്തി, ചികിത്സ പരിശോധിക്കുക. "
        if has_radar:
            script += "അടുത്ത കനാലിൽ നിന്ന് മുന്നറിയിപ്പുണ്ട്, പുതിയ വെള്ളം എടുക്കരുത്."
    elif code == "bn":
        status_txt = "পুকুরের জল সুস্থ আছে" if is_healthy else "পুকুরে জরুরি ব্যবস্থা প্রয়োজন"
        script = (
            f"চাষী ভাই, {species_name} পুকুরের খবর। {status_txt}। "
            f"অক্সিজেন {do_v:.1f}, তাপমাত্রা {temp_v:.1f} ডিগ্রি, এবং পি এইচ {ph_v:.1f} আছে। "
        )
        script += "এখনই এরেটর চালু করুন এবং খাবার কম দিন। " if not is_healthy else "স্বাভাবিক খাবার ও এরেশন চালিয়ে যান। "
        if has_disease:
            script += "পন্ড ডক্টর মাছের রোগের লক্ষণ পেয়েছে, চিকিৎসা দেখুন। "
        if has_radar:
            script += "পাশের খাল থেকে সতর্কতা এসেছে, এখন নতুন জল নেবেন না।"
    elif code == "or":
        status_txt = "ପୋଖରୀ ସୁସ୍ଥ ଅଛି" if is_healthy else "ପୋଖରୀରେ ସତର୍କତା ଆବଶ୍ୟକ"
        script = (
            f"ଚାଷୀ ଭାଇ, {species_name} ପୋଖରୀ ସୂଚନା। {status_txt}। "
            f"ଅମ୍ଳଜାନ {do_v:.1f}, ତାପମାତ୍ରା {temp_v:.1f} ଡିଗ୍ରୀ, ପିଏଚ୍ {ph_v:.1f}। "
        )
        script += "ତୁରନ୍ତ ଏରେଟର ଚାଲୁ କରନ୍ତୁ।" if not is_healthy else "ସାଧାରଣ ଖାଦ୍ୟ ଦିଅନ୍ତୁ।"
    else:
        status_txt = "Pond conditions are healthy" if is_healthy else f"Alert: {an.get('pond_title', risk_level)}"
        script = (
            f"{species_name} pond update. {status_txt}. "
            f"Dissolved oxygen is {do_v:.1f} milligrams per liter, temperature {temp_v:.1f} degrees, P H {ph_v:.1f}. "
            f"Action: {top_action}"
        )
        if has_disease and pond_doctor_latest:
            script += f" Pond Doctor detected {pond_doctor_latest.get('diagnosis_label')}."
        if has_radar:
            script += " Upstream canal radar warning active: hold intake water."

    return {
        "lang": code,
        "language_name": lang_meta["name"],
        "speech_lang": lang_meta["bcp47"],
        "headline": an.get("pond_title") or risk_level,
        "script": script.strip(),
    }
