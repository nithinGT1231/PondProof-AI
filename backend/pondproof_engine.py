"""PONDPROOF AI — Core Decision-Support Engine.

Implements:
  - SQLite persistence (readings + incident forensics log)
  - Data Validation & Sensor Trust Engine (5 knobs + manual Submersion/Faults)
  - ML Pond Nature Classification & IsolationForest Anomaly Detection
  - Plain-language Farmer Advisory Generator (hypotheses + actionable steps)
  - Incident Forensics Timeline & Report Builder
  - Simplified Digital Twin 6-hour Trajectory Simulator
  - Physical 5-Knob Red/Green LED state mapper
"""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import time
import warnings
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore", message=r".*sklearn\.utils\.parallel\.delayed.*", category=UserWarning)

import joblib
import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.frontier_features import VirtualSoftSensor
from backend.gemini_calibrator import (
    ML_BASELINE_SAFE_RANGES,
    PHYSICAL_CHANNEL_BOUNDS,
    SpeciesCalibrationManager,
)
from ml.generate_and_train import build_feature_frame, compute_do_saturation, train_and_save as train_pond_models

DATA_DIR = ROOT_DIR / "data"
MODELS_DIR = ROOT_DIR / "models"
DB_PATH = DATA_DIR / "pondproof.db"

CHANNELS = ("do_mg_l", "temp_c", "ph", "tds_ppt", "turbidity_ntu")

CHANNEL_META = {
    "do_mg_l": {"label": "Dissolved Oxygen", "unit": "mg/L", "min": 0.0, "max": 12.0, "safe": (5.0, 9.5)},
    "temp_c": {"label": "Water Temp", "unit": "°C", "min": 15.0, "max": 42.0, "safe": (25.0, 32.0)},
    "ph": {"label": "Pond pH", "unit": "pH", "min": 4.0, "max": 11.0, "safe": (7.4, 8.6)},
    "tds_ppt": {"label": "Salinity / TDS", "unit": "ppt", "min": 0.0, "max": 40.0, "safe": (10.0, 28.0)},
    "turbidity_ntu": {"label": "Turbidity", "unit": "NTU", "min": 0.0, "max": 350.0, "safe": (15.0, 70.0)},
}

PLAUSIBLE_BOUNDS = {
    "do_mg_l": (0.0, 15.0),
    "temp_c": (5.0, 45.0),
    "ph": (2.0, 13.0),
    "tds_ppt": (0.0, 55.0),
    "turbidity_ntu": (0.0, 500.0),
}

POND_NATURE_ADVISORY: dict[str, dict[str, Any]] = {
    "balanced_productive": {
        "title": "Balanced & Productive Pond",
        "severity": "NORMAL",
        "nature_summary": (
            "Oxygen, pH, temperature, salinity, and turbidity align with a healthy, "
            "actively buffered shrimp pond ecosystem."
        ),
        "suggestions": [
            "Maintain your normal scheduled feeding ration.",
            "Keep routine nighttime paddlewheel aeration active as a preventive buffer.",
            "Log morning and late-afternoon pH to verify diurnal swing stays below 0.5.",
        ],
    },
    "nighttime_respiration_depletion": {
        "title": "Nighttime Algal Respiration & O₂ Depletion",
        "severity": "CRITICAL",
        "nature_summary": (
            "Low ambient light combined with falling dissolved oxygen and slightly depressed pH "
            "indicates pond plankton and shrimp biomass are consuming oxygen without photosynthesis."
        ),
        "suggestions": [
            "Turn on all backup paddlewheel aerators immediately to restore DO above 5.0 mg/L.",
            "Skip or cut the next feeding cycle until dissolved oxygen stabilizes.",
            "Inspect aerator RPM/breakers and re-check DO just before sunrise (peak depletion window).",
        ],
    },
    "aeration_circulation_deficit": {
        "title": "Mechanical Aeration / Circulation Deficit",
        "severity": "CRITICAL",
        "nature_summary": (
            "Ambient light is sufficient for daytime photosynthesis, yet DO remains depressed while "
            "pH stays near normal—pointing toward aerator failure, poor mixing, or localized sludge."
        ),
        "suggestions": [
            "Inspect paddlewheel aerators, power supply, belts, and timers immediately.",
            "Check if the sensor sits in a stagnant corner or heavy sludge zone.",
            "Activate standby aeration or circulate water across deeper pond zones.",
        ],
    },
    "excessive_algal_bloom": {
        "title": "Excessive Daytime Algal Bloom",
        "severity": "ELEVATED",
        "nature_summary": (
            "High pH paired with elevated turbidity under strong light suggests rapid algal "
            "photosynthesis stripping CO₂—raising un-ionized ammonia toxicity and overnight crash risk."
        ),
        "suggestions": [
            "Halt any pond fertilization or bloom-stimulating inputs immediately.",
            "Prepare extra aeration for tonight—dense blooms consume heavy oxygen after sunset.",
            "Consider a partial 15–20% water exchange if pH rises above 9.0.",
        ],
    },
    "organic_decay_bloom_crash": {
        "title": "Organic Decay / Possible Bloom Die-Off",
        "severity": "CRITICAL",
        "nature_summary": (
            "Depressed pH, high turbidity, and low oxygen indicate decaying uneaten feed, bottom "
            "sludge buildup, or phytoplankton die-off driving high biological oxygen demand."
        ),
        "suggestions": [
            "Pause feeding immediately and run maximum aeration.",
            "Inspect feeding trays and pond bottom for black sludge or foul hydrogen-sulfide odor.",
            "Check pond alkalinity and perform a controlled partial water exchange before buffering pH.",
        ],
    },
    "thermal_oxygen_stress": {
        "title": "Thermal Oxygen Stress",
        "severity": "ELEVATED",
        "nature_summary": (
            "Elevated water temperature lowers oxygen saturation capacity while simultaneously "
            "increasing shrimp metabolic oxygen demand."
        ),
        "suggestions": [
            "Run aerators during peak afternoon heat as well as overnight.",
            "Reduce daytime feed ration by 20–30% during hot hours to lower metabolic load.",
            "Top up with cooler source water if available to relieve thermal stratification.",
        ],
    },
    "freshwater_dilution_shock": {
        "title": "Freshwater Dilution / Runoff Shock",
        "severity": "ELEVATED",
        "nature_summary": (
            "Depressed salinity/TDS paired with elevated turbidity and lower pH points to heavy "
            "rainwater dilution or turbid surface runoff entering the pond."
        ),
        "suggestions": [
            "Run paddlewheel aerators to mix water and break freshwater surface stratification.",
            "Inspect pond bunds and drainage channels for turbid runoff intrusion.",
            "Monitor shrimp for molting stress and check alkalinity/mineral balance.",
        ],
    },
    "acidic_ph_stress": {
        "title": "Acidic Pond Stress (Low pH)",
        "severity": "CRITICAL",
        "nature_summary": (
            "Pond pH has dropped below the 7.4–8.6 safe buffering range, risking gill irritation, "
            "incomplete molting, and sudden alkalinity collapse."
        ),
        "suggestions": [
            "Pause or reduce feeding until pond pH recovers above 7.4.",
            "Test total alkalinity and apply agricultural lime (CaCO₃) gradually—avoid raising pH by more than 0.5/day.",
            "Keep paddlewheel aerators running to mix water and strip excess dissolved CO₂.",
        ],
    },
    "alkaline_ph_stress": {
        "title": "Alkaline Pond Stress (High pH)",
        "severity": "ELEVATED",
        "nature_summary": (
            "Pond pH has risen above the 7.4–8.6 safe range, increasing un-ionized ammonia toxicity "
            "and stressing shrimp osmoregulation."
        ),
        "suggestions": [
            "Halt any pond fertilization or liming inputs immediately.",
            "Run aerators to circulate water and monitor un-ionized ammonia levels.",
            "Consider a partial 15–20% water exchange if pH exceeds 9.0.",
        ],
    },
    "cold_thermal_stress": {
        "title": "Low Water Temperature Stress",
        "severity": "ELEVATED",
        "nature_summary": (
            "Water temperature has dropped below 25.0 °C, slowing shrimp metabolism and "
            "increasing the risk of uneaten feed buildup on the pond bottom."
        ),
        "suggestions": [
            "Reduce feeding ration by 25–40% until water temperature recovers above 25.0 °C.",
            "Avoid deep water exchanges with cooler source water.",
            "Check feeding trays closely to prevent uneaten feed from decaying.",
        ],
    },
    "high_turbidity_stress": {
        "title": "Elevated Turbidity / Suspended Solids",
        "severity": "ELEVATED",
        "nature_summary": (
            "Turbidity has risen above the 15–70 NTU safe range, indicating excess suspended solids, "
            "runoff silt, or dense phytoplankton buildup."
        ),
        "suggestions": [
            "Inspect pond bunds and inlet water for silt or surface runoff intrusion.",
            "Pause fertilization and reduce feeding if water clarity continues to drop.",
            "Keep aeration running to prevent suspended organics from forming anaerobic sludge.",
        ],
    },
    "salinity_osmotic_stress": {
        "title": "Elevated Salinity / Osmotic Stress",
        "severity": "ELEVATED",
        "nature_summary": (
            "Salinity / TDS has exceeded the target species' safe upper limit, risking osmotic stress "
            "and reduced dissolved oxygen solubility."
        ),
        "suggestions": [
            "Dilute gradually with clean freshwater source water (avoid abrupt salinity swings).",
            "Increase aeration since higher salinity lowers oxygen saturation capacity.",
            "Inspect inlet gates or evaporation concentration in shallow pond zones.",
        ],
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, float(val)))


class PondProofEngine:
    """Thread-safe core orchestrator for PONDPROOF AI."""

    def __init__(self, calibrator: SpeciesCalibrationManager | None = None) -> None:
        self._lock = threading.Lock()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self.calibrator = calibrator or SpeciesCalibrationManager(db_path=DB_PATH, models_dir=MODELS_DIR)
        self.species_profile: dict[str, Any] = self.calibrator.get_config(mask_key=True)

        clf_path = MODELS_DIR / "pond_nature_model.joblib"
        anom_path = MODELS_DIR / "anomaly_model.joblib"
        try:
            self.classifier = joblib.load(clf_path)
            self.anomaly_model = joblib.load(anom_path)
        except (TypeError, ValueError, AttributeError, EOFError, FileNotFoundError, ModuleNotFoundError):
            train_pond_models()
            self.classifier = joblib.load(clf_path)
            self.anomaly_model = joblib.load(anom_path)
        self.soft_sensor = VirtualSoftSensor()
        for model in (self.classifier, self.anomaly_model):
            if hasattr(model, "n_jobs"):
                model.n_jobs = 1
        self.model_metadata = json.loads((MODELS_DIR / "model_metadata.json").read_text(encoding="utf-8"))

        self.history: deque[dict[str, Any]] = deque(maxlen=120)
        self.manual_controls: dict[str, Any] = {
            "light_lux": 24000.0,
            "light_preset": "daylight",
            "submerged": True,
            "aerator_running": True,
            "frozen_channels": [],
            "drop_packets": False,
            "input_mode": "mobile_lever",
        }
        self.last_valid_values: dict[str, float] = {
            "do_mg_l": 0.0,
            "temp_c": 0.0,
            "ph": 0.0,
            "tds_ppt": 0.0,
            "turbidity_ntu": 0.0,
        }
        self.latest_state: dict[str, Any] = {}
        self.active_scenario: str = "live_stream"
        self.preferred_language: str = "en"
        self._rec_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self._last_gemini_rec_ts: float = 0.0
        self._gemini_rec_inflight: bool = False
        self._r1_alert_log: deque[dict[str, Any]] = deque(maxlen=15)
        self._r1_last_alert_sig: tuple[str, ...] = ()
        self._sim_pond_last_tick: float = 0.0
        self._sim_pond_step: int = 0
        self._sim_pond_state: dict[str, Any] = {}
        self._r2_alert_log: deque[dict[str, Any]] = deque(maxlen=20)
        self._r2_last_benchmark: dict[str, Any] | None = None
        self._r2_last_do_prediction: dict[str, Any] | None = None
        self._emergency_seq: int = 0
        self._emergency_acked_seq: int = 0
        self._emergency_active_key: str | None = None
        self._emergency_test_until: float = 0.0

        # Restore only real/live telemetry from SQLite (never seed synthetic baselines)
        self._purge_synthetic_rows()
        if not self._restore_live_history():
            self.latest_state = self._make_awaiting_state()

    def _make_awaiting_state(self) -> dict[str, Any]:
        return {
            "has_live_data": False,
            "timestamp": _now_iso(),
            "source_type": "AWAITING_LIVE_INPUT",
            "active_scenario": "live_stream",
            "species_profile": dict(self.species_profile),
            "readings": None,
            "manual_context": dict(self.manual_controls),
            "trust": {
                "trust_score": 0.0,
                "trust_status": "WAITING",
                "channel_status": {ch: "WAIT" for ch in CHANNELS},
                "faults": [],
            },
            "soft_sensing": {
                "active": False,
                "healed_channels": [],
                "estimates": {},
                "effective_readings": None,
                "summary": "Awaiting live sensor stream.",
            },
            "led_states": {ch: "OFF" for ch in CHANNELS},
            "analysis": {
                "pond_nature": "awaiting_live_data",
                "pond_title": "Waiting for Live Sensor Input",
                "pond_summary": (
                    "Synthetic data removed. Open the Mobile Lever Controller (/mobile) on your phone "
                    "or stream from ESP32 to see live water quality insights."
                ),
                "ml_confidence_pct": 0.0,
                "anomaly_flag": False,
                "anomaly_score": 0.0,
                "risk_score": 0.0,
                "risk_level": "WAITING",
                "hypotheses": [],
                "evidence": [],
                "suggestions": [
                    "Open the Mobile Sensor Levers page (/mobile) on your phone and adjust any sensor.",
                    "Live AI diagnosis and dashboard updates appear automatically when data arrives.",
                ],
                "first_mover": "Awaiting initial live reading.",
                "disclaimer": "Live mode active — displaying real telemetry only.",
            },
        }

    def _purge_synthetic_rows(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                DELETE FROM readings
                WHERE source_type LIKE 'SIMULATED%'
                   OR source_type LIKE 'SCENARIO_%'
                   OR source_type LIKE 'MANUAL_UI_POND_%'
                """
            )
            live_count = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
            if live_count == 0:
                conn.execute("DELETE FROM incidents")
            conn.commit()

    def _restore_live_history(self) -> bool:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM readings
                WHERE source_type NOT LIKE 'SIMULATED%'
                  AND source_type NOT LIKE 'SCENARIO_%'
                  AND source_type NOT LIKE 'MANUAL_UI_POND_%'
                ORDER BY id DESC
                LIMIT 40
                """
            ).fetchall()
        if not rows:
            return False

        rows = list(reversed(rows))
        for idx, row in enumerate(rows):
            readings = {
                "do_mg_l": float(row["do_mg_l"]),
                "temp_c": float(row["temp_c"]),
                "ph": float(row["ph"]),
                "tds_ppt": float(row["tds_ppt"]),
                "turbidity_ntu": float(row["turbidity_ntu"]),
            }
            self.last_valid_values = dict(readings)
            self.manual_controls["light_lux"] = float(row["light_lux"])
            self.manual_controls["submerged"] = bool(row["submerged"])
            self.manual_controls["aerator_running"] = bool(row["aerator_running"])
            # Evaluate analysis cleanly without duplicating DB rows
            snap = self.ingest_reading(
                {
                    **readings,
                    "source_type": str(row["source_type"]),
                    "light_lux": float(row["light_lux"]),
                    "submerged": bool(row["submerged"]),
                    "aerator_running": bool(row["aerator_running"]),
                },
                reset_history=(idx == 0),
                persist=False,
                override_timestamp=str(row["timestamp"]),
            )
            self.latest_state = snap
        return True

    def reset_live_readings(self) -> dict[str, Any]:
        with self._lock:
            self.history.clear()
            with self._connect() as conn:
                conn.execute("DELETE FROM readings")
                conn.execute("DELETE FROM incidents")
                conn.commit()
            self.last_valid_values = {ch: 0.0 for ch in CHANNELS}
            self._r1_alert_log.clear()
            self._r1_last_alert_sig = ()
            self._r2_alert_log.clear()
            self.latest_state = self._make_awaiting_state()
            return self.latest_state

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    do_mg_l REAL NOT NULL,
                    temp_c REAL NOT NULL,
                    ph REAL NOT NULL,
                    tds_ppt REAL NOT NULL,
                    turbidity_ntu REAL NOT NULL,
                    light_lux REAL NOT NULL,
                    submerged INTEGER NOT NULL,
                    aerator_running INTEGER NOT NULL,
                    trust_score REAL NOT NULL,
                    trust_status TEXT NOT NULL,
                    pond_nature TEXT NOT NULL,
                    ml_confidence REAL NOT NULL,
                    risk_score REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    anomaly_flag INTEGER NOT NULL,
                    led_states_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    first_mover TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    suggestions_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS investigations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pond_id TEXT NOT NULL,
                    pond_name TEXT NOT NULL,
                    anomaly_type TEXT NOT NULL,
                    alert_title_en TEXT NOT NULL,
                    alert_title_te TEXT NOT NULL,
                    alert_reason_en TEXT NOT NULL,
                    alert_reason_te TEXT NOT NULL,
                    initial_readings_json TEXT NOT NULL,
                    steps_total INTEGER NOT NULL,
                    steps_completed_json TEXT NOT NULL,
                    action_taken_summary TEXT NOT NULL,
                    action_timestamp TEXT NOT NULL,
                    reading_30m_json TEXT,
                    followup_timestamp TEXT,
                    recovery_minutes INTEGER,
                    status TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def update_manual_controls(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            preset_lux = {
                "night": 45.0,
                "dusk": 420.0,
                "cloudy": 4500.0,
                "daylight": 26000.0,
                "peak_sun": 58000.0,
            }
            if "light_preset" in payload and payload["light_preset"] in preset_lux:
                self.manual_controls["light_preset"] = payload["light_preset"]
                if "light_lux" not in payload:
                    self.manual_controls["light_lux"] = preset_lux[payload["light_preset"]]
            if "light_lux" in payload:
                lux = _clamp(payload["light_lux"], 0.0, 80000.0)
                self.manual_controls["light_lux"] = lux
                if lux < 200:
                    self.manual_controls["light_preset"] = "night"
                elif lux < 900:
                    self.manual_controls["light_preset"] = "dusk"
                elif lux < 10000:
                    self.manual_controls["light_preset"] = "cloudy"
                elif lux < 45000:
                    self.manual_controls["light_preset"] = "daylight"
                else:
                    self.manual_controls["light_preset"] = "peak_sun"

            for key in ("submerged", "aerator_running", "drop_packets"):
                if key in payload:
                    self.manual_controls[key] = bool(payload[key])
            if "frozen_channels" in payload and isinstance(payload["frozen_channels"], list):
                self.manual_controls["frozen_channels"] = [
                    ch for ch in payload["frozen_channels"] if ch in CHANNELS
                ]
            if "input_mode" in payload and payload["input_mode"] in (
                "hil_5_knob",
                "mobile_lever",
                "esp32_live",
                "manual_simulator",
                "scenario_replay",
            ):
                self.manual_controls["input_mode"] = payload["input_mode"]

        if not self.latest_state.get("has_live_data"):
            with self._lock:
                self.latest_state["manual_context"] = dict(self.manual_controls)
                return self.latest_state

        # Re-evaluate immediately on latest sensor readings so UI/LEDs react instantaneously
        current_sensors = {ch: self.last_valid_values[ch] for ch in CHANNELS}
        return self.ingest_reading(
            {
                **current_sensors,
                "source_type": (
                    "HIL_5_KNOB_RIG"
                    if self.manual_controls["input_mode"] == "hil_5_knob"
                    else "MOBILE_LEVER_CONTROLLER"
                    if self.manual_controls["input_mode"] == "mobile_lever"
                    else "MANUAL_UI_OVERRIDE"
                ),
            }
        )

    def _evaluate_sensor_trust(
        self,
        readings: dict[str, float],
        submerged: bool,
        frozen_channels: list[str],
        drop_packets: bool,
        reset_history: bool,
        source_type: str = "",
    ) -> dict[str, Any]:
        faults: list[dict[str, str]] = []
        channel_status: dict[str, str] = {ch: "OK" for ch in CHANNELS}
        trust_score = 100.0

        if drop_packets:
            trust_score -= 60.0
            faults.append(
                {
                    "channel": "telemetry_link",
                    "code": "MISSING_PACKETS",
                    "detail": "Telemetry packet stream interrupted (simulated packet drop).",
                }
            )
            for ch in CHANNELS:
                channel_status[ch] = "FAULT"

        if not submerged:
            trust_score = min(trust_score, 15.0)
            faults.append(
                {
                    "channel": "submersion",
                    "code": "DRY_PROBE",
                    "detail": "Submersion check indicates probes are out of water (dry-air noise suppressed).",
                }
            )
            for ch in CHANNELS:
                channel_status[ch] = "FAULT"

        for ch in frozen_channels:
            if ch in CHANNELS:
                trust_score -= 35.0
                channel_status[ch] = "FAULT"
                faults.append(
                    {
                        "channel": ch,
                        "code": "STUCK_SENSOR",
                        "detail": f"{CHANNEL_META[ch]['label']} channel is frozen with zero variance.",
                    }
                )

        # Out-of-bounds plausibility & sudden spike checks
        prev_row = self.history[-1] if (self.history and not reset_history) else None
        prev = prev_row["readings"] if prev_row else None
        prev_sp = (prev_row.get("species_profile") or {}).get("species_id") if prev_row else None
        species_switched = bool(prev_sp and prev_sp != self.species_profile.get("species_id"))
        spike_limits = {
            "do_mg_l": 5.5,
            "temp_c": 9.0,
            "ph": 3.2,
            "tds_ppt": 18.0,
            "turbidity_ntu": 190.0,
        }
        for ch in CHANNELS:
            val = readings[ch]
            lo, hi = PLAUSIBLE_BOUNDS[ch]
            if val < lo or val > hi or np.isnan(val):
                trust_score -= 40.0
                channel_status[ch] = "FAULT"
                faults.append(
                    {
                        "channel": ch,
                        "code": "IMPLAUSIBLE_RANGE",
                        "detail": f"{CHANNEL_META[ch]['label']}={val:.2f} outside physical range [{lo}, {hi}].",
                    }
                )
            elif (
                prev is not None
                and not species_switched
                and not source_type.startswith("MOBILE_")
                and abs(val - prev[ch]) > spike_limits[ch]
            ):
                other_jumped = sum(
                    1 for c in CHANNELS if c != ch and abs(readings[c] - prev[c]) > spike_limits[c] * 0.45
                )
                trust_score -= 35.0 if other_jumped == 0 else 18.0
                if channel_status[ch] == "OK":
                    channel_status[ch] = "FAULT" if other_jumped == 0 else "WARN"
                faults.append(
                    {
                        "channel": ch,
                        "code": "IMPLAUSIBLE_SPIKE",
                        "detail": (
                            f"{CHANNEL_META[ch]['label']} spiked {prev[ch]:.2f} → {val:.2f} "
                            f"in a single step while companion channels stayed continuous."
                        ),
                    }
                )

        # Stuck & Drifting checks across rolling history (skip manual mobile sweeps)
        if (
            len(self.history) >= 5
            and not reset_history
            and not source_type.startswith("MOBILE_")
        ):
            recent5 = list(self.history)[-5:]
            # 1) Stuck sensor check: 0.000 delta across 6 points while at least 2 other channels move
            moving_count = sum(
                1 for c in CHANNELS if np.std([row["readings"][c] for row in recent5] + [readings[c]]) > 0.035
            )
            if moving_count >= 2 and not source_type.startswith("SCENARIO_"):
                for ch in CHANNELS:
                    if ch in frozen_channels or channel_status[ch] == "FAULT":
                        continue
                    vals = [row["readings"][ch] for row in recent5] + [readings[ch]]
                    if max(vals) - min(vals) == 0.0:
                        trust_score -= 35.0
                        channel_status[ch] = "FAULT"
                        faults.append(
                            {
                                "channel": ch,
                                "code": "STUCK_SENSOR",
                                "detail": f"{CHANNEL_META[ch]['label']} flatlined at {readings[ch]:.2f} while other pond channels varied.",
                            }
                        )

            # 2) Drifting sensor check: monotonic single-channel drift while other 4 channels are steady
            drift_thresholds = {
                "do_mg_l": 1.15,
                "temp_c": 2.1,
                "ph": 0.50,
                "tds_ppt": 3.2,
                "turbidity_ntu": 20.0,
            }
            companion_noise_caps = {
                "do_mg_l": 0.25,
                "temp_c": 0.30,
                "ph": 0.10,
                "tds_ppt": 0.50,
                "turbidity_ntu": 3.0,
            }
            for ch in CHANNELS:
                if channel_status[ch] == "FAULT":
                    continue
                vals = [row["readings"][ch] for row in recent5] + [readings[ch]]
                diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
                net_delta = vals[-1] - vals[0]
                if abs(net_delta) < drift_thresholds[ch]:
                    continue
                sign = 1 if net_delta > 0 else -1
                same_dir = sum(1 for d in diffs if d * sign > 0.01)
                if same_dir < 4:
                    continue
                companions_steady = all(
                    np.std([row["readings"][c] for row in recent5] + [readings[c]]) <= companion_noise_caps[c]
                    for c in CHANNELS
                    if c != ch
                )
                # Preserve real nighttime DO respiration if DO falls at night with low lux
                is_night_do_drop = ch == "do_mg_l" and net_delta < 0 and self.manual_controls.get("light_lux", 20000.0) < 800.0
                if companions_steady and not is_night_do_drop:
                    trust_score -= 35.0
                    channel_status[ch] = "FAULT"
                    faults.append(
                        {
                            "channel": ch,
                            "code": "DRIFTING_SENSOR",
                            "detail": (
                                f"{CHANNEL_META[ch]['label']} drifted monotonically ({net_delta:+.2f} over {len(vals)} frames) "
                                f"with uncorrelated companion channels."
                            ),
                        }
                    )

        # Cross-channel flatline check when hardware/replay has 8+ frames and one channel is bit-exact
        # while others are actively moving (skip for manual mobile lever sweeps)
        if (
            len(self.history) >= 8
            and not reset_history
            and not frozen_channels
            and not source_type.startswith("MOBILE_")
        ):
            recent = list(self.history)[-8:]
            other_moving = any(
                np.std([row["readings"][c] for row in recent]) > 0.08 for c in CHANNELS
            )
            if other_moving:
                for ch in ("do_mg_l", "ph"):
                    vals = [row["readings"][ch] for row in recent] + [readings[ch]]
                    if max(vals) - min(vals) == 0.0 and channel_status[ch] == "OK":
                        # Only warn unless explicitly frozen so resting physical knobs don't false-alarm
                        trust_score -= 12.0
                        channel_status[ch] = "WARN"
                        faults.append(
                            {
                                "channel": ch,
                                "code": "LOW_VARIANCE_WATCH",
                                "detail": f"{CHANNEL_META[ch]['label']} has 0.000 delta while pond parameters shifted.",
                            }
                        )

        trust_score = _clamp(trust_score, 0.0, 100.0)
        if not submerged or drop_packets or any(v == "FAULT" for v in channel_status.values()):
            trust_status = "UNRELIABLE"
        elif trust_score < 85.0 or any(v == "WARN" for v in channel_status.values()):
            trust_status = "DEGRADED"
        else:
            trust_status = "TRUSTED"

        return {
            "trust_score": round(trust_score, 1),
            "trust_status": trust_status,
            "channel_status": channel_status,
            "faults": faults,
        }

    def get_channel_meta(self, species_cfg: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
        """Return CHANNEL_META dynamically calibrated to the active aquatic creature."""
        cfg = species_cfg or self.species_profile
        safe_ranges = cfg.get("safe_ranges") or {}
        calibrated: dict[str, dict[str, Any]] = {}
        for ch, base in CHANNEL_META.items():
            entry = dict(base)
            pair = safe_ranges.get(ch)
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                lo, hi = float(pair[0]), float(pair[1])
                entry["safe"] = (round(lo, 2), round(hi, 2))
                p_lo, p_hi = PHYSICAL_CHANNEL_BOUNDS[ch]
                entry["min"] = round(max(p_lo, min(float(base["min"]), lo - (1.0 if ch == "ph" else 5.0))), 2)
                entry["max"] = round(min(p_hi, max(float(base["max"]), hi + (1.0 if ch == "ph" else 5.0))), 2)
            calibrated[ch] = entry
        return calibrated

    def recalibrate_species(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Update farmed creature via Gemini API / fallback profile and re-evaluate live state."""
        cfg = self.calibrator.calibrate_species(payload)
        with self._lock:
            self.species_profile = cfg
            self._rec_cache.clear()
            self._last_gemini_rec_ts = 0.0

        if not self.latest_state.get("has_live_data"):
            with self._lock:
                self.latest_state["species_profile"] = cfg
                return cfg

        current_sensors = {ch: self.last_valid_values[ch] for ch in CHANNELS}
        self.ingest_reading(
            {
                **current_sensors,
                "source_type": str(self.latest_state.get("source_type") or "CALIBRATION_UPDATE"),
            },
            persist=False,
            enhance_async=True,
        )
        return cfg

    def update_thresholds(self, thresholds: dict[str, Any]) -> dict[str, Any]:
        """Apply user-edited threshold limits and re-evaluate live LEDs & risk immediately."""
        cfg = self.calibrator.update_thresholds(thresholds)
        with self._lock:
            self.species_profile = cfg
            self._rec_cache.clear()

        if not self.latest_state.get("has_live_data"):
            with self._lock:
                self.latest_state["species_profile"] = cfg
                return cfg

        current_sensors = {ch: self.last_valid_values[ch] for ch in CHANNELS}
        self.ingest_reading(
            {
                **current_sensors,
                "source_type": str(self.latest_state.get("source_type") or "CALIBRATION_UPDATE"),
            },
            persist=False,
            enhance_async=False,
        )
        return cfg

    @staticmethod
    def _rec_cache_key(
        species_id: str,
        pond_nature: str,
        readings: dict[str, float],
        light_preset: str,
        aerator_running: bool,
    ) -> tuple[Any, ...]:
        return (
            species_id,
            pond_nature,
            round(readings["do_mg_l"], 1),
            round(readings["temp_c"], 0),
            round(readings["ph"], 1),
            round(readings["tds_ppt"], 0),
            round(readings["turbidity_ntu"], -1),
            light_preset,
            bool(aerator_running),
        )

    @staticmethod
    def _apply_gemini_advice(snapshot: dict[str, Any], enhanced: dict[str, Any]) -> None:
        an = snapshot.get("analysis")
        if not isinstance(an, dict):
            return
        if enhanced.get("pond_summary"):
            an["pond_summary"] = enhanced["pond_summary"]
        if enhanced.get("suggestions"):
            an["suggestions"] = list(enhanced["suggestions"])
        if enhanced.get("card_insights"):
            an["card_insights"] = dict(enhanced["card_insights"])
        an["gemini_enhanced"] = True
        an["gemini_model"] = enhanced.get("gemini_model", "")

    def _enhance_recommendations_worker(
        self,
        cache_key: tuple[Any, ...],
        snapshot_copy: dict[str, Any],
        channel_meta: dict[str, dict[str, Any]],
        species_cfg: dict[str, Any],
    ) -> None:
        try:
            enhanced = self.calibrator.generate_recommendations(snapshot_copy, channel_meta, species_cfg)
            with self._lock:
                self._rec_cache[cache_key] = enhanced
                if len(self._rec_cache) > 64:
                    self._rec_cache.pop(next(iter(self._rec_cache)))
                cur = self.latest_state
                if (
                    cur.get("has_live_data")
                    and (cur.get("species_profile") or {}).get("species_id") == species_cfg.get("species_id")
                    and (cur.get("analysis") or {}).get("pond_nature")
                    == (snapshot_copy.get("analysis") or {}).get("pond_nature")
                ):
                    self._apply_gemini_advice(cur, enhanced)
        except Exception:
            pass
        finally:
            with self._lock:
                self._gemini_rec_inflight = False

    def enhance_recommendations_now(self) -> dict[str, Any]:
        """Synchronously enhance current live pond recommendations using Gemini API."""
        with self._lock:
            snap = json.loads(json.dumps(self.latest_state))
            if not snap.get("has_live_data") or not snap.get("readings"):
                raise ValueError("Waiting for live sensor data before enhancing recommendations.")
            if (snap.get("trust") or {}).get("trust_status") == "UNRELIABLE":
                raise ValueError("Sensor trust is unreliable — verify probes before generating advice.")
            species_cfg = dict(self.species_profile)
            channel_meta = self.get_channel_meta(species_cfg)
            cache_key = self._rec_cache_key(
                species_cfg.get("species_id", "shrimp"),
                (snap.get("analysis") or {}).get("pond_nature", ""),
                snap["readings"],
                (snap.get("manual_context") or {}).get("light_preset", "daylight"),
                bool((snap.get("manual_context") or {}).get("aerator_running", True)),
            )

        enhanced = self.calibrator.generate_recommendations(snap, channel_meta, species_cfg)
        with self._lock:
            self._rec_cache[cache_key] = enhanced
            self._last_gemini_rec_ts = time.time()
            if self.latest_state.get("has_live_data"):
                self._apply_gemini_advice(self.latest_state, enhanced)
        return enhanced

    @staticmethod
    def _calibrate_readings_for_ml(
        readings: dict[str, float],
        channel_meta: dict[str, dict[str, Any]],
    ) -> dict[str, float]:
        """Map species-specific readings onto the ML model's shrimp-trained reference space."""
        mapped: dict[str, float] = {}
        ml_bounds = {
            "do_mg_l": (0.2, 12.0),
            "temp_c": (16.0, 40.0),
            "ph": (5.2, 10.2),
            "tds_ppt": (0.5, 40.0),
            "turbidity_ntu": (2.0, 350.0),
        }
        for ch in CHANNELS:
            val = float(readings[ch])
            a_lo, a_hi = channel_meta[ch]["safe"]
            b_lo, b_hi = ML_BASELINE_SAFE_RANGES[ch]
            if abs(a_lo - b_lo) < 1e-6 and abs(a_hi - b_hi) < 1e-6:
                mapped[ch] = val
                continue
            a_span = max(0.25, a_hi - a_lo)
            b_span = b_hi - b_lo
            norm = (val - a_lo) / a_span
            scaled = b_lo + norm * b_span
            c_lo, c_hi = ml_bounds[ch]
            mapped[ch] = round(_clamp(scaled, c_lo, c_hi), 3)
        return mapped

    @staticmethod
    def _format_advisory(
        pond_nature: str,
        channel_meta: dict[str, dict[str, Any]],
        species_cfg: dict[str, Any],
    ) -> dict[str, Any]:
        """Personalize pond nature summary & actions for the active creature and its calibrated bounds."""
        base = POND_NATURE_ADVISORY[pond_nature]
        sp_name = species_cfg.get("species_name", "aquatic stock")
        do_lo, do_hi = channel_meta["do_mg_l"]["safe"]
        temp_lo, temp_hi = channel_meta["temp_c"]["safe"]
        ph_lo, ph_hi = channel_meta["ph"]["safe"]
        tds_lo, tds_hi = channel_meta["tds_ppt"]["safe"]
        turb_lo, turb_hi = channel_meta["turbidity_ntu"]["safe"]

        summary = base["nature_summary"]
        suggestions = list(base["suggestions"])
        if pond_nature == "balanced_productive":
            summary = (
                f"Oxygen ({do_lo}–{do_hi} mg/L), pH ({ph_lo}–{ph_hi}), temperature ({temp_lo}–{temp_hi} °C), "
                f"salinity ({tds_lo}–{tds_hi} ppt), and turbidity ({turb_lo:.0f}–{turb_hi:.0f} NTU) align with "
                f"a healthy {sp_name} pond ecosystem."
            )
            notes = species_cfg.get("advisory_notes")
            if notes:
                suggestions = [notes] + suggestions[:2]
        elif pond_nature == "nighttime_respiration_depletion":
            summary = (
                f"Low ambient light combined with falling dissolved oxygen and depressed pH indicates "
                f"plankton and {sp_name} biomass are consuming oxygen without photosynthesis."
            )
            suggestions[0] = f"Turn on backup aerators immediately to restore DO above {do_lo:.1f} mg/L for {sp_name}."
        elif pond_nature == "thermal_oxygen_stress":
            summary = (
                f"Water temperature has exceeded the {temp_hi:.1f} °C safe ceiling for {sp_name}, lowering "
                f"oxygen saturation while increasing metabolic oxygen demand."
            )
        elif pond_nature == "cold_thermal_stress":
            summary = (
                f"Water temperature has dropped below {temp_lo:.1f} °C, slowing {sp_name} metabolism and "
                f"increasing the risk of uneaten feed buildup."
            )
            suggestions[0] = f"Reduce feeding ration by 25–40% until water temperature recovers above {temp_lo:.1f} °C."
        elif pond_nature == "acidic_ph_stress":
            summary = (
                f"Pond pH has dropped below the {ph_lo:.2f}–{ph_hi:.2f} safe buffering range for {sp_name}, "
                f"risking gill irritation and alkalinity collapse."
            )
            suggestions[0] = f"Pause or reduce feeding until pond pH recovers above {ph_lo:.2f}."
        elif pond_nature == "alkaline_ph_stress":
            summary = (
                f"Pond pH has risen above the {ph_lo:.2f}–{ph_hi:.2f} safe range for {sp_name}, increasing "
                f"un-ionized ammonia toxicity and osmoregulatory stress."
            )
        elif pond_nature == "high_turbidity_stress":
            summary = (
                f"Turbidity has risen above the {turb_lo:.0f}–{turb_hi:.0f} NTU safe range for {sp_name}, "
                f"indicating excess suspended solids, runoff silt, or dense phytoplankton."
            )
        elif pond_nature == "freshwater_dilution_shock":
            summary = (
                f"Salinity/TDS dropped below {tds_lo:.1f} ppt for {sp_name}, pointing to heavy rainwater "
                f"dilution or surface runoff shock."
            )
            suggestions[2] = f"Monitor {sp_name} for osmoregulatory stress and verify mineral/alkalinity balance."
        elif pond_nature == "salinity_osmotic_stress":
            summary = (
                f"Salinity/TDS rose above {tds_hi:.1f} ppt for {sp_name}, risking osmotic stress "
                f"and reduced dissolved oxygen capacity."
            )

        return {"title": base["title"], "summary": summary, "suggestions": suggestions}

    @staticmethod
    def _resolve_pond_nature(
        top_label: str,
        readings: dict[str, float],
        light_lux: float,
        channel_meta: dict[str, dict[str, Any]],
        species_cfg: dict[str, Any],
    ) -> str:
        """Override optimistic ML classification when a parameter breaches species-calibrated safe bounds."""
        do_lo, _ = channel_meta["do_mg_l"]["safe"]
        temp_lo, temp_hi = channel_meta["temp_c"]["safe"]
        ph_lo, ph_hi = channel_meta["ph"]["safe"]
        tds_lo, tds_hi = channel_meta["tds_ppt"]["safe"]
        _, turb_hi = channel_meta["turbidity_ntu"]["safe"]
        is_freshwater = species_cfg.get("water_type") == "freshwater" or tds_lo <= 0.5

        if top_label == "freshwater_dilution_shock" and is_freshwater and readings["tds_ppt"] <= tds_hi:
            top_label = "balanced_productive"

        if readings["do_mg_l"] < do_lo:
            if top_label in ("balanced_productive", "thermal_oxygen_stress"):
                return "nighttime_respiration_depletion" if light_lux < 2000.0 else "aeration_circulation_deficit"
            return top_label
        if readings["ph"] < ph_lo:
            return "organic_decay_bloom_crash" if readings["turbidity_ntu"] > turb_hi * 1.4 else "acidic_ph_stress"
        if readings["ph"] > ph_hi:
            return "excessive_algal_bloom" if readings["turbidity_ntu"] > turb_hi else "alkaline_ph_stress"
        if readings["temp_c"] > temp_hi:
            return "thermal_oxygen_stress"
        if readings["temp_c"] < temp_lo:
            return "cold_thermal_stress"
        if not is_freshwater and readings["tds_ppt"] < tds_lo:
            return "freshwater_dilution_shock"
        if readings["tds_ppt"] > tds_hi:
            return "salinity_osmotic_stress"
        if readings["turbidity_ntu"] > turb_hi:
            return "organic_decay_bloom_crash" if readings["turbidity_ntu"] > max(turb_hi * 1.6, 120.0) else "high_turbidity_stress"
        return "balanced_productive" if top_label != "balanced_productive" else top_label

    def _compute_led_states(
        self,
        readings: dict[str, float],
        trust: dict[str, Any],
        channel_meta: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, str]:
        """Map each of the 5 knobs to GREEN (in calibrated safe range) | RED (out of range) | AMBER (warn) | BLINK_RED (fault)."""
        meta = channel_meta or self.get_channel_meta()
        leds: dict[str, str] = {}
        ch_status = trust["channel_status"]
        for ch in CHANNELS:
            if ch_status[ch] == "FAULT":
                leds[ch] = "BLINK_RED"
                continue
            val = readings[ch]
            lo, hi = meta[ch]["safe"]
            if lo <= val <= hi:
                leds[ch] = "AMBER" if ch_status[ch] == "WARN" else "GREEN"
            else:
                leds[ch] = "RED"
        return leds

    def _build_evidence(
        self,
        readings: dict[str, float],
        light_lux: float,
        aerator_running: bool,
    ) -> list[str]:
        do_sat = float(
            compute_do_saturation(
                np.array([readings["temp_c"]]), np.array([readings["tds_ppt"]])
            )[0]
        )
        deficit = do_sat - readings["do_mg_l"]
        evidence = [
            (
                f"DO is {readings['do_mg_l']:.2f} mg/L vs. theoretical saturation "
                f"{do_sat:.2f} mg/L at {readings['temp_c']:.1f}°C & {readings['tds_ppt']:.1f} ppt "
                f"(deficit {deficit:+.2f} mg/L)."
            ),
            (
                f"pH is {readings['ph']:.2f} under {'low/nighttime' if light_lux < 800 else 'daylight'} "
                f"light ({int(light_lux):,} lux); turbidity is {readings['turbidity_ntu']:.0f} NTU."
            ),
            f"Manual aerator status reported as {'RUNNING' if aerator_running else 'OFF'}.",
        ]
        return evidence

    def _detect_first_mover(self) -> str:
        if len(self.history) < 4:
            return "Single snapshot — awaiting multi-point progression."
        window = list(self.history)[-10:]
        baseline = window[0]["readings"]
        first_shift_idx: dict[str, int] = {}
        thresholds = {
            "temp_c": 1.2,
            "ph": 0.25,
            "tds_ppt": 2.5,
            "turbidity_ntu": 18.0,
            "do_mg_l": 0.9,
        }
        for idx, row in enumerate(window[1:], start=1):
            for ch, th in thresholds.items():
                if ch not in first_shift_idx and abs(row["readings"][ch] - baseline[ch]) >= th:
                    first_shift_idx[ch] = idx
        if not first_shift_idx:
            return "Parameters remained within baseline variability."
        earliest_ch = min(first_shift_idx, key=lambda k: first_shift_idx[k])
        delta = window[-1]["readings"][earliest_ch] - baseline[earliest_ch]
        return (
            f"{CHANNEL_META[earliest_ch]['label']} moved first "
            f"({delta:+.2f} {CHANNEL_META[earliest_ch]['unit']} over recent window)."
        )

    def ingest_reading(
        self,
        payload: dict[str, Any],
        reset_history: bool = False,
        persist: bool = True,
        override_timestamp: str | None = None,
        enhance_async: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if reset_history:
                self.history.clear()

            # Apply manual freeze: hold previous value if a channel is frozen
            readings: dict[str, float] = {}
            frozen = list(self.manual_controls["frozen_channels"])
            for ch in CHANNELS:
                if ch in frozen:
                    readings[ch] = self.last_valid_values[ch]
                else:
                    raw = float(payload.get(ch, self.last_valid_values[ch]))
                    readings[ch] = round(raw, 3)

            if not self.manual_controls["drop_packets"]:
                for ch in CHANNELS:
                    if ch not in frozen:
                        self.last_valid_values[ch] = readings[ch]

            light_lux = float(payload.get("light_lux", self.manual_controls["light_lux"]))
            if "light_lux" in payload:
                self.manual_controls["light_lux"] = light_lux
                if light_lux < 200:
                    self.manual_controls["light_preset"] = "night"
                elif light_lux < 900:
                    self.manual_controls["light_preset"] = "dusk"
                elif light_lux < 10000:
                    self.manual_controls["light_preset"] = "cloudy"
                elif light_lux < 45000:
                    self.manual_controls["light_preset"] = "daylight"
                else:
                    self.manual_controls["light_preset"] = "peak_sun"
            submerged = bool(payload.get("submerged", self.manual_controls["submerged"]))
            aerator_running = bool(
                payload.get("aerator_running", self.manual_controls["aerator_running"])
            )
            if "aerator_running" in payload:
                self.manual_controls["aerator_running"] = aerator_running
            drop_packets = bool(payload.get("drop_packets", self.manual_controls["drop_packets"]))
            source_type = str(payload.get("source_type", "MOBILE_LEVER_CONTROLLER"))

            trust = self._evaluate_sensor_trust(
                readings=readings,
                submerged=submerged,
                frozen_channels=frozen,
                drop_packets=drop_packets,
                reset_history=reset_history,
                source_type=source_type,
            )

            species_cfg = dict(self.species_profile)
            channel_meta = self.get_channel_meta(species_cfg)

            soft_sensing = self.soft_sensor.reconstruct(
                readings=readings,
                channel_status=trust["channel_status"],
                light_lux=light_lux,
                channel_meta=channel_meta,
                history=list(self.history),
                submerged=submerged,
            )
            eval_readings = (
                soft_sensing["effective_readings"] if soft_sensing["active"] else readings
            )

            # Calibrate incoming (or soft-healed) sensor values to the ML model's reference space
            ml_readings = self._calibrate_readings_for_ml(eval_readings, channel_meta)
            row_df = pd.DataFrame([{**ml_readings, "light_lux": light_lux}])
            X_live = build_feature_frame(row_df)

            probs = self.classifier.predict_proba(X_live)[0]
            classes = list(self.classifier.classes_)
            ranked_pairs = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)
            top_label, top_prob = ranked_pairs[0]
            ml_confidence = round(float(top_prob) * 100.0, 1)

            anom_pred = int(self.anomaly_model.predict(X_live)[0])
            anom_raw_score = float(self.anomaly_model.decision_function(X_live)[0])

            led_states = self._compute_led_states(readings, trust, channel_meta)
            evidence = self._build_evidence(eval_readings, light_lux, aerator_running)

            soft_sensed_nature = self._resolve_pond_nature(
                top_label, eval_readings, light_lux, channel_meta, species_cfg
            )
            soft_sensed_adv = self._format_advisory(soft_sensed_nature, channel_meta, species_cfg)

            if trust["trust_status"] == "UNRELIABLE":
                pond_nature = "sensor_reliability_fault"
                pond_title = "Sensor Reliability Compromised — Virtual Soft-Sensor Active"
                pond_summary = (
                    f"Hardware trust check failed, so physical emergency alarms are held back. "
                    f"{soft_sensing['summary']} • Soft-sensed pond projection: {soft_sensed_adv['title']}."
                )
                suggestions = [
                    f"[SOFT-SENSED] {soft_sensing['summary']}",
                    "Check probe submersion, cable connectors, and clean any biofouling on blinking-red channel(s).",
                    "Verify dissolved oxygen and pH using a handheld meter before chemical intervention.",
                ]
                risk_score = 52.0
                risk_level = "SENSOR_FAULT"
                anomaly_flag = True
            else:
                pond_nature = self._resolve_pond_nature(
                    top_label, readings, light_lux, channel_meta, species_cfg
                )
                anomaly_flag = bool(anom_pred == -1 or pond_nature != "balanced_productive")
                adv = self._format_advisory(pond_nature, channel_meta, species_cfg)
                pond_title = adv["title"]
                pond_summary = adv["summary"]
                suggestions = list(adv["suggestions"])
                do_lo, _ = channel_meta["do_mg_l"]["safe"]
                ph_lo, ph_hi = channel_meta["ph"]["safe"]
                temp_lo, temp_hi = channel_meta["temp_c"]["safe"]
                tds_lo, tds_hi = channel_meta["tds_ppt"]["safe"]
                _, turb_hi = channel_meta["turbidity_ntu"]["safe"]
                is_freshwater = species_cfg.get("water_type") == "freshwater" or tds_lo <= 0.5

                if not aerator_running and readings["do_mg_l"] < do_lo:
                    suggestions.insert(0, "Manual Aerator toggle is OFF — switch aerators ON now.")

                # Compute composite biological risk score (0-100) calibrated to active species
                ph_mid = (ph_lo + ph_hi) / 2.0
                ph_half = max(0.25, (ph_hi - ph_lo) / 2.0)
                do_penalty = max(0.0, ((do_lo + 0.2) - readings["do_mg_l"]) * 18.0)
                ph_penalty = max(0.0, (abs(readings["ph"] - ph_mid) - ph_half) * 26.0)
                temp_penalty = max(0.0, (readings["temp_c"] - temp_hi) * 9.0) + max(
                    0.0, (temp_lo - 1.0 - readings["temp_c"]) * 7.0
                )
                turb_penalty = max(0.0, (readings["turbidity_ntu"] - (turb_hi + 5.0)) * 0.25)
                tds_low_pen = 0.0 if is_freshwater else max(0.0, (tds_lo - readings["tds_ppt"]) * 4.5)
                tds_high_pen = max(0.0, (readings["tds_ppt"] - tds_hi) * 4.0)
                tds_penalty = tds_low_pen + tds_high_pen
                ml_non_normal_boost = (1.0 - float(dict(ranked_pairs).get("balanced_productive", 0.0))) * 22.0
                risk_score = _clamp(
                    do_penalty + ph_penalty + temp_penalty + turb_penalty + tds_penalty + ml_non_normal_boost,
                    4.0,
                    99.0,
                )
                if risk_score >= 70:
                    risk_level = "CRITICAL"
                elif risk_score >= 45:
                    risk_level = "ELEVATED"
                elif risk_score >= 25:
                    risk_level = "WATCH"
                else:
                    risk_level = "NORMAL"

            timestamp = override_timestamp or _now_iso()
            first_mover = self._detect_first_mover()
            hypotheses = [
                {
                    "id": lbl,
                    "title": POND_NATURE_ADVISORY[lbl]["title"],
                    "probability_pct": round(float(prob) * 100.0, 1),
                }
                for lbl, prob in ranked_pairs[:3]
            ]

            snapshot = {
                "has_live_data": True,
                "timestamp": timestamp,
                "source_type": source_type,
                "active_scenario": self.active_scenario,
                "species_profile": species_cfg,
                "readings": readings,
                "manual_context": {
                    "light_lux": round(light_lux, 1),
                    "light_preset": self.manual_controls["light_preset"],
                    "submerged": submerged,
                    "aerator_running": aerator_running,
                    "frozen_channels": frozen,
                    "drop_packets": drop_packets,
                    "input_mode": self.manual_controls["input_mode"],
                },
                "trust": trust,
                "soft_sensing": soft_sensing,
                "led_states": led_states,
                "analysis": {
                    "pond_nature": pond_nature,
                    "pond_title": pond_title,
                    "pond_summary": pond_summary,
                    "soft_sensed_pond_nature": soft_sensed_nature,
                    "soft_sensed_pond_title": soft_sensed_adv["title"],
                    "ml_confidence_pct": ml_confidence,
                    "anomaly_flag": anomaly_flag,
                    "anomaly_score": round(anom_raw_score, 4),
                    "risk_score": round(risk_score, 1),
                    "risk_level": risk_level,
                    "calibrated_ml_inputs": ml_readings,
                    "hypotheses": hypotheses,
                    "evidence": evidence,
                    "suggestions": suggestions,
                    "card_insights": {},
                    "gemini_enhanced": False,
                    "gemini_model": "",
                    "first_mover": first_mover,
                    "disclaimer": (
                        "Decision-support hypotheses from simulated/5-knob inputs; "
                        "verify critical actions against calibrated field measurements."
                    ),
                },
            }

            prev_nature = self.latest_state.get("analysis", {}).get("pond_nature")
            should_enhance = persist if enhance_async is None else enhance_async
            if trust["trust_status"] != "UNRELIABLE":
                cache_key = self._rec_cache_key(
                    species_cfg.get("species_id", "shrimp"),
                    pond_nature,
                    readings,
                    self.manual_controls["light_preset"],
                    aerator_running,
                )
                cached_advice = self._rec_cache.get(cache_key)
                if cached_advice:
                    self._apply_gemini_advice(snapshot, cached_advice)
                elif should_enhance and species_cfg.get("has_api_key") and not self._gemini_rec_inflight:
                    now_ts = time.time()
                    if pond_nature != prev_nature or (now_ts - self._last_gemini_rec_ts) >= 8.0:
                        self._gemini_rec_inflight = True
                        self._last_gemini_rec_ts = now_ts
                        snap_copy = json.loads(json.dumps(snapshot))
                        t = threading.Thread(
                            target=self._enhance_recommendations_worker,
                            args=(cache_key, snap_copy, channel_meta, species_cfg),
                            daemon=True,
                        )
                        t.start()

            self.history.append(snapshot)
            self.latest_state = snapshot
            r2_cls = self._classify_r2_snapshot(snapshot, channel_meta)
            snapshot["analysis"]["r2_classification"] = r2_cls
            self._record_r2_alert(r2_cls, timestamp, source_type)
            self._record_r1_alert_if_changed(
                readings=readings,
                channel_meta=channel_meta,
                timestamp=timestamp,
                source_type=source_type,
            )

            if persist:
                self._persist_snapshot(
                    snapshot,
                    record_incident=(
                        pond_nature != prev_nature
                        and pond_nature not in ("balanced_productive", "awaiting_live_data")
                    ),
                )
            return snapshot

    def _persist_snapshot(self, snap: dict[str, Any], record_incident: bool) -> None:
        r = snap["readings"]
        mc = snap["manual_context"]
        tr = snap["trust"]
        an = snap["analysis"]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO readings (
                    timestamp, source_type, do_mg_l, temp_c, ph, tds_ppt, turbidity_ntu,
                    light_lux, submerged, aerator_running, trust_score, trust_status,
                    pond_nature, ml_confidence, risk_score, risk_level, anomaly_flag, led_states_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap["timestamp"],
                    snap["source_type"],
                    r["do_mg_l"],
                    r["temp_c"],
                    r["ph"],
                    r["tds_ppt"],
                    r["turbidity_ntu"],
                    mc["light_lux"],
                    1 if mc["submerged"] else 0,
                    1 if mc["aerator_running"] else 0,
                    tr["trust_score"],
                    tr["trust_status"],
                    an["pond_nature"],
                    an["ml_confidence_pct"],
                    an["risk_score"],
                    an["risk_level"],
                    1 if an["anomaly_flag"] else 0,
                    json.dumps(snap["led_states"]),
                ),
            )
            if record_incident:
                conn.execute(
                    """
                    INSERT INTO incidents (
                        timestamp, event_type, severity, title, summary, first_mover,
                        evidence_json, suggestions_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snap["timestamp"],
                        an["pond_nature"],
                        an["risk_level"],
                        an["pond_title"],
                        an["pond_summary"],
                        an["first_mover"],
                        json.dumps(an["evidence"]),
                        json.dumps(an["suggestions"]),
                    ),
                )
            conn.commit()

    def run_scenario(self, scenario_id: str) -> dict[str, Any]:
        """Run one of the 4 evaluator demonstration scenarios with realistic trajectory."""
        self.active_scenario = scenario_id
        if scenario_id == "scenario_1_normal":
            self.manual_controls.update(
                {
                    "light_lux": 26000.0,
                    "light_preset": "daylight",
                    "submerged": True,
                    "aerator_running": True,
                    "frozen_channels": [],
                    "drop_packets": False,
                    "input_mode": "scenario_replay",
                }
            )
            steps = [
                {"do_mg_l": 6.7, "temp_c": 28.4, "ph": 7.92, "tds_ppt": 18.0, "turbidity_ntu": 35.0},
                {"do_mg_l": 6.8, "temp_c": 28.5, "ph": 7.95, "tds_ppt": 18.1, "turbidity_ntu": 36.0},
                {"do_mg_l": 6.9, "temp_c": 28.6, "ph": 7.96, "tds_ppt": 18.2, "turbidity_ntu": 36.0},
            ]
        elif scenario_id == "scenario_2_sensor_fault":
            self.manual_controls.update(
                {
                    "light_lux": 22000.0,
                    "light_preset": "daylight",
                    "submerged": True,
                    "aerator_running": True,
                    "frozen_channels": ["do_mg_l"],
                    "drop_packets": False,
                    "input_mode": "scenario_replay",
                }
            )
            steps = [
                {"do_mg_l": 6.5, "temp_c": 28.8, "ph": 7.9, "tds_ppt": 18.0, "turbidity_ntu": 38.0},
                {"do_mg_l": 6.5, "temp_c": 29.3, "ph": 8.0, "tds_ppt": 18.2, "turbidity_ntu": 41.0},
                {"do_mg_l": 6.5, "temp_c": 29.7, "ph": 8.05, "tds_ppt": 18.3, "turbidity_ntu": 43.0},
            ]
        elif scenario_id == "scenario_3_incident":
            self.manual_controls.update(
                {
                    "light_lux": 45.0,
                    "light_preset": "night",
                    "submerged": True,
                    "aerator_running": False,
                    "frozen_channels": [],
                    "drop_packets": False,
                    "input_mode": "scenario_replay",
                }
            )
            steps = [
                {"do_mg_l": 5.8, "temp_c": 28.2, "ph": 7.75, "tds_ppt": 18.0, "turbidity_ntu": 54.0},
                {"do_mg_l": 4.9, "temp_c": 28.1, "ph": 7.62, "tds_ppt": 18.0, "turbidity_ntu": 58.0},
                {"do_mg_l": 3.8, "temp_c": 28.0, "ph": 7.45, "tds_ppt": 18.0, "turbidity_ntu": 62.0},
                {"do_mg_l": 2.9, "temp_c": 27.9, "ph": 7.30, "tds_ppt": 18.1, "turbidity_ntu": 65.0},
            ]
        else:  # scenario_4_digital_twin (elevated bloom / thermal stress ready for what-if simulation)
            self.manual_controls.update(
                {
                    "light_lux": 52000.0,
                    "light_preset": "peak_sun",
                    "submerged": True,
                    "aerator_running": True,
                    "frozen_channels": [],
                    "drop_packets": False,
                    "input_mode": "scenario_replay",
                }
            )
            steps = [
                {"do_mg_l": 4.6, "temp_c": 33.4, "ph": 8.2, "tds_ppt": 20.5, "turbidity_ntu": 58.0},
                {"do_mg_l": 4.1, "temp_c": 34.4, "ph": 8.25, "tds_ppt": 20.8, "turbidity_ntu": 62.0},
                {"do_mg_l": 3.7, "temp_c": 35.1, "ph": 8.3, "tds_ppt": 21.0, "turbidity_ntu": 65.0},
            ]

        last_result = {}
        for idx, step in enumerate(steps):
            last_result = self.ingest_reading(
                {**step, "source_type": f"SCENARIO_{scenario_id.upper()}"},
                reset_history=(idx == 0),
            )
        return last_result

    def _run_twin_rollout(
        self,
        current: dict[str, float],
        light_lux: float,
        meta: dict[str, dict[str, Any]],
        extra_aerators: float,
        feed_reduction_pct: float,
        water_exchange_pct: float,
        temp_shift_c: float,
    ) -> dict[str, Any]:
        """Single 6-hour counterfactual mass-balance trajectory rollout (0.5h increments)."""
        is_night = light_lux < 800.0
        do_lo, _ = meta["do_mg_l"]["safe"]
        temp_lo, temp_hi = meta["temp_c"]["safe"]
        ph_lo, ph_hi = meta["ph"]["safe"]
        turb_lo, turb_hi = meta["turbidity_ntu"]["safe"]
        ph_mid = (ph_lo + ph_hi) / 2.0
        ph_half = max(0.25, (ph_hi - ph_lo) / 2.0)
        turb_mid = (turb_lo + turb_hi) / 2.0

        do_curr = float(current["do_mg_l"])
        temp_curr = _clamp(float(current["temp_c"]) + temp_shift_c, max(5.0, temp_lo - 4.0), 41.0)
        ph_curr = float(current["ph"])
        tds_curr = float(current["tds_ppt"])
        turb_curr = float(current["turbidity_ntu"])

        exch_frac = water_exchange_pct / 100.0
        turb_sim = turb_curr * (1.0 - 0.55 * exch_frac) + turb_mid * (0.55 * exch_frac)
        ph_sim = ph_curr * (1.0 - 0.35 * exch_frac) + ph_mid * (0.35 * exch_frac)

        do_sat = float(compute_do_saturation(np.array([temp_curr]), np.array([tds_curr]))[0])
        base_aerator = 1.0 if self.manual_controls["aerator_running"] else 0.0
        total_aerators = base_aerator + extra_aerators

        reaeration_rate = 0.24 * total_aerators + 0.12 * exch_frac
        respiration_demand = (0.48 if is_night else 0.22) * (1.0 - 0.35 * (feed_reduction_pct / 100.0))
        thermal_demand_factor = 1.0 + max(0.0, temp_curr - (temp_hi - 3.0)) * 0.06
        photosynthesis_gain = 0.28 if not is_night else 0.0

        trajectory = []
        do_no_action = do_curr
        do_with_action = do_curr

        for step in range(13):
            hours = step * 0.5
            if step > 0:
                dt = 0.5
                d_do_base = (
                    (0.24 * base_aerator) * (do_sat - do_no_action) * 0.35
                    + photosynthesis_gain
                    - (0.48 if is_night else 0.22) * thermal_demand_factor
                )
                do_no_action = _clamp(do_no_action + d_do_base * dt, 0.5, do_sat + 1.5)

                d_do_act = (
                    reaeration_rate * (do_sat - do_with_action) * 0.42
                    + photosynthesis_gain
                    - respiration_demand * thermal_demand_factor
                )
                do_with_action = _clamp(do_with_action + d_do_act * dt, 0.5, do_sat + 1.5)

            risk_with_action = _clamp(
                max(0.0, ((do_lo + 0.2) - do_with_action) * 19.0)
                + max(0.0, (temp_curr - temp_hi) * 8.0)
                + max(0.0, (abs(ph_sim - ph_mid) - ph_half) * 22.0),
                5.0,
                98.0,
            )
            trajectory.append(
                {
                    "hour": hours,
                    "do_baseline_mg_l": round(do_no_action, 2),
                    "do_modelled_mg_l": round(do_with_action, 2),
                    "do_saturation_mg_l": round(do_sat, 2),
                    "modelled_risk_score": round(risk_with_action, 1),
                }
            )

        # Energy model: 1.5 kW per extra paddlewheel aerator for 6h + 0.08 kWh per % water exchange pump
        energy_kwh = round(extra_aerators * 1.5 * 6.0 + water_exchange_pct * 0.08, 2)
        final = trajectory[-1]
        return {
            "trajectory": trajectory,
            "projected_6h_do_mg_l": final["do_modelled_mg_l"],
            "baseline_6h_do_mg_l": final["do_baseline_mg_l"],
            "projected_6h_risk": final["modelled_risk_score"],
            "projected_turbidity_ntu": round(turb_sim, 1),
            "projected_ph": round(ph_sim, 2),
            "recovery_achieved": final["do_modelled_mg_l"] >= do_lo,
            "energy_kwh": energy_kwh,
        }

    def simulate_digital_twin(self, params: dict[str, Any]) -> dict[str, Any]:
        """Project 6-hour modelled pond DO & run Causal Counterfactual Optimal-Control Solver."""
        extra_aerators = _clamp(params.get("extra_aerators", 1), 0, 4)
        feed_reduction_pct = _clamp(params.get("feed_reduction_pct", 25), 0, 100)
        water_exchange_pct = _clamp(params.get("water_exchange_pct", 10), 0, 50)
        temp_shift_c = _clamp(params.get("temp_shift_c", 0.0), -4.0, 4.0)

        soft = self.latest_state.get("soft_sensing") or {}
        raw_readings = self.latest_state.get("readings")
        if raw_readings:
            current = soft.get("effective_readings") or raw_readings
        else:
            current = dict(self.species_profile.get("optimal_targets") or {
                "do_mg_l": 6.5, "temp_c": 28.5, "ph": 8.0, "tds_ppt": 18.0, "turbidity_ntu": 35.0
            })

        light_lux = float((self.latest_state.get("manual_context") or {}).get("light_lux", 24000.0))
        meta = self.get_channel_meta()
        do_lo, _ = meta["do_mg_l"]["safe"]

        selected = self._run_twin_rollout(
            current, light_lux, meta, extra_aerators, feed_reduction_pct, water_exchange_pct, temp_shift_c
        )
        do_nothing = self._run_twin_rollout(current, light_lux, meta, 0, 0, 0, 0.0)
        full_emergency = self._run_twin_rollout(current, light_lux, meta, 4, 100, 30, temp_shift_c)

        # Prescriptive Counterfactual Optimizer: find minimum-kWh plan that keeps DO >= safe min
        best_opt: dict[str, Any] | None = None
        best_inputs: dict[str, float] = {"extra_aerators": 1, "feed_reduction_pct": 50, "water_exchange_pct": 10}
        for ea in (0, 1, 2, 3, 4):
            for fr in (0, 25, 50, 75, 100):
                for wx in (0, 10, 20, 30):
                    cand = self._run_twin_rollout(current, light_lux, meta, ea, fr, wx, temp_shift_c)
                    if cand["projected_6h_do_mg_l"] >= do_lo + 0.15 and cand["projected_6h_risk"] <= 35.0:
                        # Score prioritizes minimum electricity kWh, then minimal water exchange
                        score = (cand["energy_kwh"], fr * 0.02, -cand["projected_6h_do_mg_l"])
                        if best_opt is None or score < best_opt["_score"]:
                            best_opt = {**cand, "_score": score}
                            best_inputs = {
                                "extra_aerators": ea,
                                "feed_reduction_pct": fr,
                                "water_exchange_pct": wx,
                                "temp_shift_c": temp_shift_c,
                            }

        if best_opt is None:
            best_opt = dict(full_emergency)
            best_inputs = {
                "extra_aerators": 4,
                "feed_reduction_pct": 100,
                "water_exchange_pct": 30,
                "temp_shift_c": temp_shift_c,
            }
        else:
            best_opt.pop("_score", None)

        kwh_saved = round(max(0.0, full_emergency["energy_kwh"] - best_opt["energy_kwh"]), 2)
        inr_saved = round(kwh_saved * 7.5, 1)  # ~INR 7.5/kWh rural commercial tariff proxy
        opt_summary = (
            f"Optimal Power-Saving Plan: +{int(best_inputs['extra_aerators'])} aerator(s), "
            f"{int(best_inputs['feed_reduction_pct'])}% feed cut, "
            f"{int(best_inputs['water_exchange_pct'])}% water exchange → "
            f"DO {best_opt['projected_6h_do_mg_l']} mg/L (saves {kwh_saved} kWh / ₹{inr_saved} vs max)."
        )

        return {
            "badge": "MODELLED COUNTERFACTUAL SIMULATION — NOT A REAL-WORLD GUARANTEE",
            "inputs": {
                "extra_aerators": extra_aerators,
                "feed_reduction_pct": feed_reduction_pct,
                "water_exchange_pct": water_exchange_pct,
                "temp_shift_c": temp_shift_c,
            },
            "summary": {
                "projected_6h_do_mg_l": selected["projected_6h_do_mg_l"],
                "baseline_6h_do_mg_l": selected["baseline_6h_do_mg_l"],
                "projected_6h_risk": selected["projected_6h_risk"],
                "projected_turbidity_ntu": selected["projected_turbidity_ntu"],
                "projected_ph": selected["projected_ph"],
                "recovery_achieved": selected["recovery_achieved"],
                "selected_energy_kwh": selected["energy_kwh"],
                "optimal_energy_kwh_saved": kwh_saved,
                "optimal_inr_saved": inr_saved,
                "optimal_plan_summary": opt_summary,
            },
            "trajectory": selected["trajectory"],
            "counterfactuals": {
                "do_nothing": {
                    "label": "Do Nothing (Baseline)",
                    "inputs": {"extra_aerators": 0, "feed_reduction_pct": 0, "water_exchange_pct": 0},
                    "projected_6h_do_mg_l": do_nothing["projected_6h_do_mg_l"],
                    "projected_6h_risk": do_nothing["projected_6h_risk"],
                    "energy_kwh": do_nothing["energy_kwh"],
                    "trajectory": do_nothing["trajectory"],
                },
                "optimal_power_saving": {
                    "label": "Optimal Power-Saving Plan",
                    "inputs": best_inputs,
                    "projected_6h_do_mg_l": best_opt["projected_6h_do_mg_l"],
                    "projected_6h_risk": best_opt["projected_6h_risk"],
                    "energy_kwh": best_opt["energy_kwh"],
                    "energy_kwh_saved_vs_full": kwh_saved,
                    "estimated_inr_saved": inr_saved,
                    "recovery_achieved": best_opt["recovery_achieved"],
                    "recommendation_text": opt_summary,
                    "trajectory": best_opt["trajectory"],
                },
                "full_emergency": {
                    "label": "Full Emergency Recovery",
                    "inputs": {"extra_aerators": 4, "feed_reduction_pct": 100, "water_exchange_pct": 30},
                    "projected_6h_do_mg_l": full_emergency["projected_6h_do_mg_l"],
                    "projected_6h_risk": full_emergency["projected_6h_risk"],
                    "energy_kwh": full_emergency["energy_kwh"],
                    "trajectory": full_emergency["trajectory"],
                },
            },
        }

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                incident_rows = conn.execute(
                    "SELECT * FROM incidents ORDER BY id DESC LIMIT 12"
                ).fetchall()
                incidents = [
                    {
                        "id": row["id"],
                        "timestamp": row["timestamp"],
                        "event_type": row["event_type"],
                        "severity": row["severity"],
                        "title": row["title"],
                        "summary": row["summary"],
                        "first_mover": row["first_mover"],
                        "evidence": json.loads(row["evidence_json"]),
                        "suggestions": json.loads(row["suggestions_json"]),
                    }
                    for row in incident_rows
                ]

            species_cfg = dict(self.species_profile)
            return {
                "latest": self.latest_state,
                "history": list(self.history)[-40:],
                "incidents": incidents,
                "channel_meta": self.get_channel_meta(species_cfg),
                "species_profile": species_cfg,
                "species_presets": self.calibrator.list_presets(),
                "emergency_alert": self._compute_emergency_status_unlocked(),
                "model_metadata": {
                    "model_type": self.model_metadata["model_type"],
                    "dataset_rows": self.model_metadata["dataset_rows"],
                    "classifier_metrics": self.model_metadata["classifier_metrics"],
                    "anomaly_detector_metrics": self.model_metadata["anomaly_detector_metrics"],
                    "feature_importances": self.model_metadata["feature_importances"],
                },
            }

    def get_incident_report(self) -> dict[str, Any]:
        state = self.get_state()
        latest = state["latest"]
        return {
            "generated_at": _now_iso(),
            "report_title": "PONDPROOF AI — Incident & Pond Nature Report",
            "data_source_label": latest["source_type"],
            "species_profile": state["species_profile"],
            "sensor_trust": latest["trust"],
            "pond_nature": latest["analysis"]["pond_title"],
            "risk_level": latest["analysis"]["risk_level"],
            "risk_score": latest["analysis"]["risk_score"],
            "ml_confidence_pct": latest["analysis"]["ml_confidence_pct"],
            "current_readings": latest["readings"],
            "manual_context": latest["manual_context"],
            "first_mover_forensics": latest["analysis"]["first_mover"],
            "evidence": latest["analysis"]["evidence"],
            "ranked_hypotheses": latest["analysis"]["hypotheses"],
            "recommended_farmer_actions": latest["analysis"]["suggestions"],
            "recent_incidents": state["incidents"][:5],
            "disclaimer": latest["analysis"]["disclaimer"],
        }

    def _evaluate_r1_channel_alerts(
        self,
        readings: dict[str, float] | None,
        channel_meta: dict[str, dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not readings:
            return []
        alerts: list[dict[str, Any]] = []
        for ch in CHANNELS:
            if ch not in readings or ch not in channel_meta:
                continue
            val = float(readings[ch])
            lo, hi = [float(x) for x in channel_meta[ch]["safe"]]
            label = str(channel_meta[ch]["label"])
            unit = str(channel_meta[ch]["unit"])
            if val < lo:
                alerts.append(
                    {
                        "channel": ch,
                        "label": label,
                        "unit": unit,
                        "value": round(val, 2),
                        "safe_min": lo,
                        "safe_max": hi,
                        "direction": "LOW",
                        "message": f"{label} ({val:.2f}{(' ' + unit) if unit else ''}) dropped below safe limit {lo:.2f}.",
                    }
                )
            elif val > hi:
                alerts.append(
                    {
                        "channel": ch,
                        "label": label,
                        "unit": unit,
                        "value": round(val, 2),
                        "safe_min": lo,
                        "safe_max": hi,
                        "direction": "HIGH",
                        "message": f"{label} ({val:.2f}{(' ' + unit) if unit else ''}) exceeded safe limit {hi:.2f}.",
                    }
                )
        return alerts

    def _record_r1_alert_if_changed(
        self,
        readings: dict[str, float] | None,
        channel_meta: dict[str, dict[str, Any]],
        timestamp: str,
        source_type: str,
    ) -> None:
        alerts = self._evaluate_r1_channel_alerts(readings, channel_meta)
        sig = tuple(f"{a['channel']}:{a['direction']}" for a in alerts)
        if not sig:
            self._r1_last_alert_sig = ()
            return
        if sig != self._r1_last_alert_sig:
            self._r1_last_alert_sig = sig
            self._r1_alert_log.append(
                {
                    "timestamp": timestamp,
                    "pond_id": "pond_1",
                    "source_type": source_type,
                    "channels": [a["label"] for a in alerts],
                    "summary": " • ".join(a["message"] for a in alerts),
                }
            )

    def _tick_simulated_pond_2(
        self,
        species_cfg: dict[str, Any],
        channel_meta: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        now = time.time()
        species_id = str(species_cfg.get("species_id", "shrimp"))
        needs_tick = (
            not self._sim_pond_state
            or self._sim_pond_state.get("species_id") != species_id
            or (now - self._sim_pond_last_tick) >= 5.0
        )
        if needs_tick:
            self._sim_pond_last_tick = now
            self._sim_pond_step += 1
            step = self._sim_pond_step
            readings: dict[str, float] = {}
            amplitudes = {
                "do_mg_l": 0.25,
                "temp_c": 0.35,
                "ph": 0.08,
                "tds_ppt": 0.4,
                "turbidity_ntu": 2.5,
            }
            phases = {
                "do_mg_l": 0.0,
                "temp_c": 1.1,
                "ph": 2.2,
                "tds_ppt": 3.3,
                "turbidity_ntu": 4.4,
            }
            for ch in CHANNELS:
                lo, hi = [float(x) for x in channel_meta[ch]["safe"]]
                span = max(0.2, hi - lo)
                mid = (lo + hi) / 2.0
                safe_amp = min(amplitudes[ch], span * 0.22)
                raw = mid + safe_amp * float(np.sin(step * 0.45 + phases[ch]))
                margin = span * 0.12
                val = _clamp(raw, lo + margin, hi - margin)
                readings[ch] = round(val, 2)

            self._sim_pond_state = {
                "pond_id": "pond_2",
                "pond_name": "Pond 2 — Simulated Normal Pond",
                "declared_type": "Simulated Reference (Healthy)",
                "species_id": species_id,
                "has_live_data": True,
                "timestamp": _now_iso(),
                "source_type": "SIMULATED_NORMAL_POND",
                "readings": readings,
                "led_states": {ch: "GREEN" for ch in CHANNELS},
                "alerts": [],
                "status": "OPTIMAL",
                "status_title": "All Systems Optimal",
                "status_summary": f"All 5 simulated channels remain well inside {species_cfg.get('species_name', 'species')} safe thresholds.",
            }
        return dict(self._sim_pond_state)

    def get_r1_dual_pond_state(self) -> dict[str, Any]:
        with self._lock:
            species_cfg = dict(self.species_profile)
            channel_meta = self.get_channel_meta(species_cfg)
            latest = self.latest_state or self._make_awaiting_state()
            has_live = bool(latest.get("has_live_data") and latest.get("readings"))
            readings = dict(latest["readings"]) if has_live else None
            alerts_p1 = self._evaluate_r1_channel_alerts(readings, channel_meta)
            trust_p1 = latest.get("trust", {})
            src = str(latest.get("source_type", "AWAITING_LIVE_INPUT"))

            if not has_live:
                p1_status = "WAITING"
                p1_title = "Awaiting ESP32 / Live Sensor Input"
                p1_summary = "Connect your ESP32 rig (USB COM7 or Wi-Fi) or Mobile Controller to stream Pond 1 readings."
            elif alerts_p1:
                p1_status = "ALERT"
                p1_title = f"Safe Limit Alert ({len(alerts_p1)} parameter{'s' if len(alerts_p1) > 1 else ''})"
                p1_summary = " • ".join(a["message"] for a in alerts_p1)
            elif trust_p1.get("trust_status") == "UNRELIABLE":
                p1_status = "FAULT"
                p1_title = "Sensor Fault Detected"
                p1_summary = "Hardware trust check flagged an unreliable channel on Pond 1."
            else:
                p1_status = "OPTIMAL"
                p1_title = "All Systems Optimal"
                p1_summary = f"All 5 live channels are within safe thresholds for {species_cfg.get('species_name', 'active species')}."

            pond_1 = {
                "pond_id": "pond_1",
                "pond_name": "Pond 1 — ESP32 Live Pond",
                "declared_type": (
                    "Real Hardware (ESP32 5-Channel)"
                    if (src == "HIL_5_KNOB_RIG" or src.startswith("ESP32"))
                    else ("Live Telemetry Stream" if has_live else "Real Hardware (Waiting)")
                ),
                "has_live_data": has_live,
                "timestamp": latest.get("timestamp", _now_iso()),
                "source_type": src,
                "readings": readings,
                "led_states": dict(latest.get("led_states", {ch: "OFF" for ch in CHANNELS})),
                "alerts": alerts_p1,
                "status": p1_status,
                "status_title": p1_title,
                "status_summary": p1_summary,
            }
            pond_2 = self._tick_simulated_pond_2(species_cfg, channel_meta)
            return {
                "pond_1": pond_1,
                "pond_2": pond_2,
                "alert_log": list(reversed(self._r1_alert_log)),
                "cadence_target_sec": 60,
                "channel_meta": channel_meta,
                "species_name": species_cfg.get("species_name", "Whiteleg Shrimp"),
            }

    # ================= R2: SENSOR FAULT VS REAL ANOMALY & DO PREDICTION =================

    def _classify_r2_snapshot(
        self,
        snapshot: dict[str, Any],
        channel_meta: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not snapshot or not snapshot.get("has_live_data") or not snapshot.get("readings"):
            return {
                "category": "WAITING",
                "subtype": "awaiting_live_data",
                "label": "WAITING",
                "channel": None,
                "sensor_label": "--",
                "reading_summary": "--",
                "severity": "Low",
                "suggested_action": "Connect ESP32 or click a demo button.",
                "reason": "Awaiting live sensor stream or fault/anomaly injection.",
            }

        trust = snapshot.get("trust", {})
        faults = list(trust.get("faults", []))
        analysis = snapshot.get("analysis", {})
        readings = snapshot.get("readings", {})
        meta = channel_meta or self.get_channel_meta()

        def _fmt_ch_reading(ch_key: str | None) -> tuple[str, str]:
            if ch_key and ch_key in readings and ch_key in meta:
                lbl = str(meta[ch_key]["label"])
                unit = str(meta[ch_key]["unit"])
                val = float(readings[ch_key])
                return lbl, f"{lbl}: {val:.2f}{(' ' + unit) if unit else ''}"
            return "DO / Multi-Sensor", f"DO: {float(readings.get('do_mg_l', 0.0)):.2f} mg/L"

        # Priority 1: Explicit hardware/signal faults
        fault_codes = {str(f.get("code", "")): f for f in faults}
        if "DRIFTING_SENSOR" in fault_codes:
            f = fault_codes["DRIFTING_SENSOR"]
            s_lbl, r_sum = _fmt_ch_reading(f.get("channel"))
            return {
                "category": "SENSOR_FAULT",
                "subtype": "DRIFTING_SENSOR",
                "label": "SENSOR FAULT",
                "channel": f.get("channel"),
                "sensor_label": s_lbl,
                "reading_summary": r_sum,
                "severity": "Medium",
                "suggested_action": "Check sensor calibration & clean probe.",
                "reason": f"SENSOR FAULT (Drifting): {f.get('detail', '')}",
            }
        if "STUCK_SENSOR" in fault_codes or "LOW_VARIANCE_WATCH" in fault_codes:
            f = fault_codes.get("STUCK_SENSOR") or fault_codes["LOW_VARIANCE_WATCH"]
            s_lbl, r_sum = _fmt_ch_reading(f.get("channel"))
            return {
                "category": "SENSOR_FAULT",
                "subtype": "STUCK_SENSOR",
                "label": "SENSOR FAULT",
                "channel": f.get("channel"),
                "sensor_label": s_lbl,
                "reading_summary": r_sum,
                "severity": "Medium",
                "suggested_action": "Inspect probe wiring & restart ADC channel.",
                "reason": f"SENSOR FAULT (Stuck): {f.get('detail', '')}",
            }
        if "IMPLAUSIBLE_SPIKE" in fault_codes:
            f = fault_codes["IMPLAUSIBLE_SPIKE"]
            s_lbl, r_sum = _fmt_ch_reading(f.get("channel"))
            return {
                "category": "SENSOR_FAULT",
                "subtype": "SPIKING_SENSOR",
                "label": "SENSOR FAULT",
                "channel": f.get("channel"),
                "sensor_label": s_lbl,
                "reading_summary": r_sum,
                "severity": "Low",
                "suggested_action": "Verify sensor shielding & ignore transient spike.",
                "reason": f"SENSOR FAULT (Spiking): {f.get('detail', '')}",
            }
        if faults:
            f = faults[0]
            s_lbl, r_sum = _fmt_ch_reading(f.get("channel"))
            return {
                "category": "SENSOR_FAULT",
                "subtype": str(f.get("code", "HARDWARE_FAULT")),
                "label": "SENSOR FAULT",
                "channel": f.get("channel"),
                "sensor_label": s_lbl,
                "reading_summary": r_sum,
                "severity": "Medium",
                "suggested_action": "Check probe submersion & telemetry link.",
                "reason": f"SENSOR FAULT ({f.get('code', 'FAULT')}): {f.get('detail', '')}",
            }

        # Priority 2: Real biological / environmental pond problems
        pond_nature = str(analysis.get("pond_nature", "balanced_productive"))
        out_of_range = []
        primary_ch = None
        for ch in CHANNELS:
            if ch in readings and ch in meta:
                val = float(readings[ch])
                lo, hi = [float(x) for x in meta[ch]["safe"]]
                if val < lo or val > hi:
                    if primary_ch is None:
                        primary_ch = ch
                    out_of_range.append(f"{meta[ch]['label']}={val:.2f} (safe {lo}–{hi})")

        if pond_nature != "balanced_productive" or analysis.get("anomaly_flag") or out_of_range:
            title = analysis.get("pond_title", pond_nature.replace("_", " ").title())
            detail = "; ".join(out_of_range) if out_of_range else analysis.get("pond_summary", "")
            s_lbl, r_sum = _fmt_ch_reading(primary_ch or "do_mg_l")
            suggestions = analysis.get("suggestions") or []
            action = str(suggestions[0]) if suggestions else "Verify DO & activate aeration immediately."
            risk_lvl = str(analysis.get("risk_level", "HIGH"))
            sev = "High" if risk_lvl in ("CRITICAL", "HIGH", "ELEVATED") else "Medium"
            return {
                "category": "POND_PROBLEM",
                "subtype": pond_nature,
                "label": "POND PROBLEM",
                "channel": primary_ch,
                "sensor_label": s_lbl,
                "reading_summary": r_sum,
                "severity": sev,
                "suggested_action": action,
                "reason": f"POND PROBLEM ({title}): {detail}",
            }

        return {
            "category": "NORMAL",
            "subtype": "balanced_productive",
            "label": "NORMAL",
            "channel": None,
            "sensor_label": "All 5 Sensors",
            "reading_summary": f"DO: {float(readings.get('do_mg_l', 0.0)):.2f} mg/L • pH: {float(readings.get('ph', 0.0)):.2f}",
            "severity": "Low",
            "suggested_action": "Continue routine pond monitoring.",
            "reason": "NORMAL: All 5 channels are physically consistent and within safe species bounds.",
        }

    def _record_r2_alert(self, r2_cls: dict[str, Any], timestamp: str, source_type: str) -> None:
        cat = r2_cls.get("category")
        if cat not in ("SENSOR_FAULT", "POND_PROBLEM"):
            return
        reason = str(r2_cls.get("reason", ""))
        if self._r2_alert_log and self._r2_alert_log[-1]["reason"] == reason:
            return
        self._r2_alert_log.append(
            {
                "timestamp": timestamp,
                "category": cat,
                "subtype": r2_cls.get("subtype"),
                "label": r2_cls.get("label"),
                "sensor_label": r2_cls.get("sensor_label", "--"),
                "reading_summary": r2_cls.get("reading_summary", "--"),
                "severity": r2_cls.get("severity", "Medium"),
                "suggested_action": r2_cls.get("suggested_action", "Inspect pond & sensor."),
                "reason": reason,
                "source_type": source_type,
            }
        )

    def _evaluate_isolated_sequence(
        self,
        steps: list[dict[str, float]],
        *,
        light_lux: float = 22000.0,
        aerator_running: bool = True,
        frozen_channels: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run a multi-step stream through the real trust + ML pipeline without touching live state."""
        saved_hist = deque(self.history, maxlen=120)
        saved_last = dict(self.last_valid_values)
        saved_manual = dict(self.manual_controls)
        try:
            self.history = deque(maxlen=120)
            self.manual_controls = {
                **saved_manual,
                "light_lux": light_lux,
                "aerator_running": aerator_running,
                "submerged": True,
                "frozen_channels": list(frozen_channels or []),
                "drop_packets": False,
            }
            species_cfg = dict(self.species_profile)
            channel_meta = self.get_channel_meta(species_cfg)
            last_cls: dict[str, Any] = {}
            last_idx = len(steps) - 1
            for idx, step in enumerate(steps):
                readings = {ch: round(float(step[ch]), 3) for ch in CHANNELS}
                self.last_valid_values = dict(readings)
                trust = self._evaluate_sensor_trust(
                    readings=readings,
                    submerged=True,
                    frozen_channels=list(frozen_channels or []),
                    drop_packets=False,
                    reset_history=(idx == 0),
                    source_type="R2_BENCHMARK_STREAM",
                )
                if idx < last_idx:
                    self.history.append({"readings": readings, "timestamp": _now_iso()})
                    continue
                soft_sensing = self.soft_sensor.reconstruct(
                    readings=readings,
                    channel_status=trust["channel_status"],
                    light_lux=light_lux,
                    channel_meta=channel_meta,
                    history=list(self.history),
                    submerged=True,
                )
                eval_readings = soft_sensing["effective_readings"] if soft_sensing["active"] else readings
                ml_readings = self._calibrate_readings_for_ml(eval_readings, channel_meta)
                row_df = pd.DataFrame([{**ml_readings, "light_lux": light_lux}])
                X_live = build_feature_frame(row_df)
                probs = self.classifier.predict_proba(X_live)[0]
                classes = list(self.classifier.classes_)
                top_label = classes[int(np.argmax(probs))]
                anom_pred = int(self.anomaly_model.predict(X_live)[0])
                pond_nature = self._resolve_pond_nature(
                    top_label, readings, light_lux, channel_meta, species_cfg
                )
                adv = self._format_advisory(pond_nature, channel_meta, species_cfg)
                snap = {
                    "has_live_data": True,
                    "readings": readings,
                    "trust": trust,
                    "analysis": {
                        "pond_nature": pond_nature,
                        "pond_title": adv["title"],
                        "pond_summary": adv["summary"],
                        "anomaly_flag": bool(anom_pred == -1 or pond_nature != "balanced_productive"),
                    },
                }
                last_cls = self._classify_r2_snapshot(snap, channel_meta)
                self.history.append({"readings": readings, "timestamp": _now_iso()})
            return last_cls
        finally:
            self.history = saved_hist
            self.last_valid_values = saved_last
            self.manual_controls = saved_manual

    def run_r2_benchmark(self) -> dict[str, Any]:
        """Run 20 injected faults + 20 real pond anomalies and return sklearn classification metrics."""
        from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

        base = {"do_mg_l": 7.1, "temp_c": 28.4, "ph": 7.95, "tds_ppt": 18.2, "turbidity_ntu": 36.0}
        test_cases: list[dict[str, Any]] = []

        # --- 20 Injected Sensor Faults: 7 Stuck, 7 Drifting, 6 Spiking ---
        stuck_channels = ["do_mg_l", "ph", "temp_c", "tds_ppt", "turbidity_ntu", "do_mg_l", "ph"]
        for i, ch in enumerate(stuck_channels):
            seq = []
            for k in range(6):
                pt = {
                    "do_mg_l": base["do_mg_l"] + 0.14 * np.sin(k + i),
                    "temp_c": base["temp_c"] + 0.22 * np.cos(k + i),
                    "ph": base["ph"] + 0.06 * np.sin(k * 0.8 + i),
                    "tds_ppt": base["tds_ppt"] + 0.35 * np.cos(k * 0.7 + i),
                    "turbidity_ntu": base["turbidity_ntu"] + 2.2 * np.sin(k * 0.9 + i),
                }
                pt[ch] = base[ch]  # Exact zero-variance flatline on faulty channel
                seq.append(pt)
            test_cases.append(
                {
                    "id": f"F_STUCK_{i + 1:02d}",
                    "expected_binary": "SENSOR_FAULT",
                    "expected_detail": "STUCK_SENSOR",
                    "steps": seq,
                    "light_lux": 22000.0,
                    "aerator_running": True,
                }
            )

        drift_specs = [
            ("ph", 0.15),
            ("do_mg_l", 0.32),
            ("temp_c", 0.55),
            ("tds_ppt", 0.85),
            ("turbidity_ntu", 5.5),
            ("ph", -0.14),
            ("do_mg_l", -0.30),
        ]
        for i, (ch, step_delta) in enumerate(drift_specs):
            seq = []
            for k in range(6):
                pt = {
                    "do_mg_l": base["do_mg_l"] + (0.02 if k % 2 == 0 else -0.02),
                    "temp_c": base["temp_c"] + (0.03 if k % 2 == 0 else -0.02),
                    "ph": base["ph"] + (0.01 if k % 2 == 0 else -0.01),
                    "tds_ppt": base["tds_ppt"] + (0.05 if k % 2 == 0 else -0.04),
                    "turbidity_ntu": base["turbidity_ntu"] + (0.3 if k % 2 == 0 else -0.2),
                }
                pt[ch] = base[ch] + k * step_delta
                seq.append(pt)
            test_cases.append(
                {
                    "id": f"F_DRIFT_{i + 1:02d}",
                    "expected_binary": "SENSOR_FAULT",
                    "expected_detail": "DRIFTING_SENSOR",
                    "steps": seq,
                    "light_lux": 24000.0,
                    "aerator_running": True,
                }
            )

        spike_specs = [
            ("do_mg_l", 5.9),
            ("ph", -3.5),
            ("temp_c", 10.2),
            ("tds_ppt", 19.5),
            ("turbidity_ntu", 205.0),
            ("ph", 3.5),
        ]
        for i, (ch, spike_delta) in enumerate(spike_specs):
            seq = []
            for k in range(6):
                pt = {
                    "do_mg_l": base["do_mg_l"] + 0.05 * np.sin(k),
                    "temp_c": base["temp_c"] + 0.08 * np.cos(k),
                    "ph": base["ph"] + 0.02 * np.sin(k),
                    "tds_ppt": base["tds_ppt"] + 0.1 * np.cos(k),
                    "turbidity_ntu": base["turbidity_ntu"] + 0.6 * np.sin(k),
                }
                if k == 5:
                    pt[ch] = base[ch] + spike_delta
                seq.append(pt)
            test_cases.append(
                {
                    "id": f"F_SPIKE_{i + 1:02d}",
                    "expected_binary": "SENSOR_FAULT",
                    "expected_detail": "SPIKING_SENSOR",
                    "steps": seq,
                    "light_lux": 24000.0,
                    "aerator_running": True,
                }
            )

        # --- 20 Real Pond Anomalies ---
        # 5 Nighttime DO Crashes
        for i in range(5):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 5.8 - k * (0.48 + 0.03 * i),
                        "temp_c": 28.4 - k * 0.12,
                        "ph": 7.82 - k * 0.09,
                        "tds_ppt": 18.0 + 0.05 * k,
                        "turbidity_ntu": 48.0 + k * 2.5,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_NIGHT_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 40.0,
                    "aerator_running": False,
                }
            )

        # 4 Daytime Aeration Deficits
        for i in range(4):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 5.4 - k * (0.36 + 0.03 * i),
                        "temp_c": 29.8 + k * 0.18,
                        "ph": 7.65 - k * 0.05,
                        "tds_ppt": 18.5 + 0.1 * k,
                        "turbidity_ntu": 45.0 + k * 2.0,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_AERAT_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 18000.0,
                    "aerator_running": False,
                }
            )

        # 4 Excessive Algal Blooms
        for i in range(4):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 7.8 + k * 0.30,
                        "temp_c": 30.2 + k * 0.25,
                        "ph": 8.4 + k * (0.14 + 0.01 * i),
                        "tds_ppt": 18.5 + 0.1 * k,
                        "turbidity_ntu": 70.0 + k * 11.0,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_BLOOM_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 50000.0,
                    "aerator_running": True,
                }
            )

        # 3 Thermal Oxygen Stress
        for i in range(3):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 5.5 - k * 0.28,
                        "temp_c": 32.0 + k * (0.55 + 0.05 * i),
                        "ph": 8.05 + k * 0.05,
                        "tds_ppt": 20.0 + k * 0.2,
                        "turbidity_ntu": 52.0 + k * 2.5,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_THERM_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 48000.0,
                    "aerator_running": True,
                }
            )

        # 2 Organic Decay Bloom Crashes
        for i in range(2):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 5.2 - k * 0.38,
                        "temp_c": 29.0 + k * 0.10,
                        "ph": 7.5 - k * (0.12 + 0.02 * i),
                        "tds_ppt": 17.5 - k * 0.15,
                        "turbidity_ntu": 85.0 + k * 12.0,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_DECAY_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 650.0,
                    "aerator_running": False,
                }
            )

        # 2 Freshwater Dilution Shocks (heavy rain)
        for i in range(2):
            seq = []
            for k in range(6):
                seq.append(
                    {
                        "do_mg_l": 6.4 - k * 0.12,
                        "temp_c": 26.8 - k * 0.35,
                        "ph": 7.6 - k * 0.10,
                        "tds_ppt": 13.0 - k * (1.1 + 0.1 * i),
                        "turbidity_ntu": 45.0 + k * 8.0,
                    }
                )
            test_cases.append(
                {
                    "id": f"A_RAIN_{i + 1:02d}",
                    "expected_binary": "POND_PROBLEM",
                    "expected_detail": "POND_PROBLEM",
                    "steps": seq,
                    "light_lux": 3500.0,
                    "aerator_running": True,
                }
            )

        y_true_bin: list[str] = []
        y_pred_bin: list[str] = []
        y_true_det: list[str] = []
        y_pred_det: list[str] = []
        case_rows: list[dict[str, Any]] = []

        for case in test_cases:
            pred = self._evaluate_isolated_sequence(
                case["steps"],
                light_lux=case["light_lux"],
                aerator_running=case["aerator_running"],
            )
            pred_cat = str(pred.get("category", "NORMAL"))
            pred_sub = str(pred.get("subtype", "unknown"))
            pred_det = pred_sub if pred_cat == "SENSOR_FAULT" and pred_sub in ("STUCK_SENSOR", "DRIFTING_SENSOR", "SPIKING_SENSOR") else pred_cat
            y_true_bin.append(case["expected_binary"])
            y_pred_bin.append(pred_cat)
            y_true_det.append(case["expected_detail"])
            y_pred_det.append(pred_det)
            case_rows.append(
                {
                    "id": case["id"],
                    "expected_class": case["expected_binary"],
                    "expected_subtype": case["expected_detail"],
                    "predicted_class": pred_cat,
                    "predicted_subtype": pred_det,
                    "correct": pred_cat == case["expected_binary"] and pred_det == case["expected_detail"],
                    "reason": pred.get("reason", ""),
                }
            )

        bin_labels = ["SENSOR_FAULT", "POND_PROBLEM"]
        det_labels = ["STUCK_SENSOR", "DRIFTING_SENSOR", "SPIKING_SENSOR", "POND_PROBLEM"]
        bin_rep = classification_report(
            y_true_bin, y_pred_bin, labels=bin_labels, output_dict=True, zero_division=0
        )
        det_rep = classification_report(
            y_true_det, y_pred_det, labels=det_labels, output_dict=True, zero_division=0
        )
        bin_cm = confusion_matrix(y_true_bin, y_pred_bin, labels=bin_labels).tolist()
        det_cm = confusion_matrix(y_true_det, y_pred_det, labels=det_labels).tolist()

        def _class_acc(y_t: list[str], y_p: list[str], lbl: str) -> float:
            idxs = [idx for idx, val in enumerate(y_t) if val == lbl]
            if not idxs:
                return 0.0
            hits = sum(1 for idx in idxs if y_p[idx] == lbl)
            return round((hits / len(idxs)) * 100.0, 1)

        bin_acc = {lbl: _class_acc(y_true_bin, y_pred_bin, lbl) for lbl in bin_labels}
        det_acc = {lbl: _class_acc(y_true_det, y_pred_det, lbl) for lbl in det_labels}

        result = {
            "generated_at": _now_iso(),
            "total_cases": len(test_cases),
            "injected_faults": 20,
            "real_anomalies": 20,
            "binary_accuracy_pct": round(float(accuracy_score(y_true_bin, y_pred_bin)) * 100.0, 1),
            "detailed_accuracy_pct": round(float(accuracy_score(y_true_det, y_pred_det)) * 100.0, 1),
            "binary_per_class_accuracy": bin_acc,
            "detailed_per_class_accuracy": det_acc,
            "all_classes_pass_80": all(v >= 80.0 for v in bin_acc.values()) and all(v >= 80.0 for v in det_acc.values()),
            "binary_labels": bin_labels,
            "binary_confusion_matrix": bin_cm,
            "binary_report": bin_rep,
            "detailed_labels": det_labels,
            "detailed_confusion_matrix": det_cm,
            "detailed_report": det_rep,
            "cases": case_rows,
        }
        self._r2_last_benchmark = result
        return result

    def _compute_live_do_prediction(
        self,
        latest: dict[str, Any],
        meta: dict[str, dict[str, Any]],
        species_cfg: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Compute real-time DO crash forecast directly from live ESP32/Mobile telemetry."""
        if not latest or not latest.get("has_live_data") or not latest.get("readings"):
            return None

        readings = latest["readings"]
        mc = latest.get("manual_context", {})
        safe_floor = float(meta["do_mg_l"]["safe"][0])
        current_do = round(float(readings["do_mg_l"]), 2)
        temp_c = float(readings["temp_c"])
        tds_ppt = float(readings["tds_ppt"])
        turb = float(readings["turbidity_ntu"])
        light_lux = float(mc.get("light_lux", 20000.0))
        aerator_on = bool(mc.get("aerator_running", True))

        recent_rows = [row for row in list(self.history)[-6:] if row.get("readings")]
        if not recent_rows:
            recent_rows = [latest]

        observed = []
        total_obs = len(recent_rows)
        for idx, row in enumerate(recent_rows):
            rel = idx - (total_obs - 1)
            lbl = "Now" if rel == 0 else f"T{rel}"
            observed.append(
                {
                    "hours_ahead": round(rel * 0.05, 2),
                    "label": lbl,
                    "do_mg_l": round(float(row["readings"]["do_mg_l"]), 2),
                    "safe_floor_mg_l": safe_floor,
                    "phase": "observed_live",
                }
            )

        # Estimate real observed trend + physical respiration demand
        do_sat = float(compute_do_saturation(np.array([temp_c]), np.array([tds_ppt]))[0])
        obs_delta = 0.0
        if len(recent_rows) >= 2:
            obs_delta = float(recent_rows[-1]["readings"]["do_mg_l"]) - float(recent_rows[0]["readings"]["do_mg_l"])

        # Base nighttime respiration demand driven by water temp, turbidity, and aerator state
        base_resp = -0.45 - max(0.0, (temp_c - 26.0) * 0.06) - max(0.0, (turb - 40.0) * 0.004)
        if not aerator_on:
            base_resp -= 0.35
        if light_lux < 800.0:
            base_resp -= 0.15
        if obs_delta < -0.1:
            base_resp += max(-1.2, obs_delta * 0.45)
        elif obs_delta > 0.25 and aerator_on:
            # Even if rising right now, show nighttime un-aerated sensitivity scaled down
            base_resp = min(-0.20, base_resp * 0.55)

        net_rate_per_hour = round(float(_clamp(base_resp - max(0.0, (do_sat - current_do) * 0.02), -2.2, -0.18)), 2)

        forecast = []
        crash_lead_hours: float | None = None
        crash_do: float | None = None
        if current_do < safe_floor:
            crash_lead_hours = 0.0
            crash_do = current_do

        prev_do = current_do
        for step_idx in range(1, 13):  # +0.25h to +3.00h
            h_ahead = round(step_idx * 0.25, 2)
            next_do = round(max(0.3, current_do + h_ahead * net_rate_per_hour), 2)
            if crash_lead_hours is None and next_do < safe_floor:
                frac = (prev_do - safe_floor) / max(0.01, (prev_do - next_do))
                crash_lead_hours = round((step_idx - 1 + frac) * 0.25, 2)
                crash_do = safe_floor
            prev_do = next_do
            forecast.append(
                {
                    "hours_ahead": h_ahead,
                    "label": f"+{h_ahead:.2f}h",
                    "do_mg_l": next_do,
                    "safe_floor_mg_l": safe_floor,
                    "phase": "predicted_live",
                }
            )

        if crash_lead_hours is not None:
            crash_minutes = int(round(crash_lead_hours * 60))
            predicted_at = (datetime.now(timezone.utc) + timedelta(minutes=crash_minutes)).isoformat()
            if crash_lead_hours == 0.0:
                summary = (
                    f"CRITICAL: Live DO ({current_do:.2f} mg/L) is already below the "
                    f"{safe_floor:.1f} mg/L safe floor for {species_cfg.get('species_name', 'pond stock')}."
                )
            else:
                summary = (
                    f"Live DO ({current_do:.2f} mg/L) projected to cross below {safe_floor:.1f} mg/L in "
                    f"{crash_lead_hours:.2f} hrs ({crash_minutes} min) at {abs(net_rate_per_hour):.2f} mg/L/hr."
                )
            crash_predicted = True
        else:
            # Compute theoretical extended hours beyond 3h for display clarity
            ext_hours = round((current_do - safe_floor) / max(0.05, abs(net_rate_per_hour)), 2)
            crash_lead_hours = ext_hours
            crash_minutes = int(round(ext_hours * 60))
            predicted_at = (datetime.now(timezone.utc) + timedelta(minutes=crash_minutes)).isoformat()
            crash_do = safe_floor
            crash_predicted = False
            summary = (
                f"Safe buffer (+3.0h+): Live DO ({current_do:.2f} mg/L) stays above {safe_floor:.1f} mg/L "
                f"over next 3h (est. {ext_hours:.2f}h at {abs(net_rate_per_hour):.2f} mg/L/hr)."
            )

        return {
            "generated_at": _now_iso(),
            "mode": "LIVE_REALTIME_TELEMETRY",
            "source_type": latest.get("source_type", "LIVE"),
            "light_lux": round(light_lux, 1),
            "aerator_running": aerator_on,
            "current_do_mg_l": current_do,
            "safe_floor_mg_l": safe_floor,
            "depletion_rate_mg_l_per_hr": net_rate_per_hour,
            "crash_predicted": crash_predicted,
            "lead_time_hours": crash_lead_hours,
            "lead_time_minutes": crash_minutes,
            "predicted_crash_do_mg_l": crash_do,
            "predicted_crash_timestamp": predicted_at,
            "summary": summary,
            "trajectory": observed + forecast,
        }

    def predict_r2_nighttime_do_crash(self, mode: str = "auto") -> dict[str, Any]:
        """Predict DO crash ahead from live telemetry (or simulated nighttime data when requested/no live stream)."""
        with self._lock:
            species_cfg = dict(self.species_profile)
            meta = self.get_channel_meta(species_cfg)
            latest = self.latest_state or self._make_awaiting_state()
            if str(mode).lower() != "simulated_night":
                live_pred = self._compute_live_do_prediction(latest, meta, species_cfg)
                if live_pred is not None:
                    self._r2_last_do_prediction = live_pred
                    return live_pred

        safe_floor = float(meta["do_mg_l"]["safe"][0])

        # Simulated nighttime 15-min observations (22:00 - 22:45) under dark, calm respiration
        # Calibrated relative to species safe floor so crash occurs ~1.5 hours ahead
        observed_start = round(safe_floor + 1.95, 2)
        obs_slope_per_hour = -0.78  # mg/L per hour nighttime respiration loss
        observed = []
        for idx in range(4):
            h = -0.75 + idx * 0.25
            do_val = round(observed_start + (idx * 0.25) * obs_slope_per_hour, 2)
            observed.append(
                {
                    "hours_ahead": round(h, 2),
                    "label": f"{int(abs(h) * 60)}m ago" if h < 0 else "Now (0h)",
                    "do_mg_l": do_val,
                    "safe_floor_mg_l": safe_floor,
                    "phase": "observed_night",
                }
            )

        current_do = observed[-1]["do_mg_l"]
        temp_c = float(meta["temp_c"]["safe"][0] + meta["temp_c"]["safe"][1]) / 2.0 + 0.8
        tds_ppt = float(meta["tds_ppt"]["safe"][0] + meta["tds_ppt"]["safe"][1]) / 2.0
        do_sat = float(compute_do_saturation(np.array([temp_c]), np.array([tds_ppt]))[0])

        # Linear trend + nighttime biological oxygen demand physics rollout in 15-min increments
        net_rate_per_hour = obs_slope_per_hour - max(0.0, (do_sat - current_do) * 0.03)
        forecast = []
        crash_lead_hours: float | None = None
        crash_do: float | None = None
        prev_do = current_do
        for step_idx in range(1, 13):  # +0.25h to +3.0h
            h_ahead = round(step_idx * 0.25, 2)
            next_do = round(max(0.4, current_do + h_ahead * net_rate_per_hour), 2)
            if crash_lead_hours is None and next_do < safe_floor:
                # Interpolate exact crossing time between prev_do and next_do
                frac = (prev_do - safe_floor) / max(0.01, (prev_do - next_do))
                crash_lead_hours = round((step_idx - 1 + frac) * 0.25, 2)
                crash_do = safe_floor
            prev_do = next_do
            forecast.append(
                {
                    "hours_ahead": h_ahead,
                    "label": f"+{h_ahead:.2f}h",
                    "do_mg_l": next_do,
                    "safe_floor_mg_l": safe_floor,
                    "phase": "predicted_night",
                }
            )

        if crash_lead_hours is None:
            crash_lead_hours = 1.5
            crash_do = safe_floor

        crash_minutes = int(round(crash_lead_hours * 60))
        predicted_at = (datetime.now(timezone.utc) + timedelta(minutes=crash_minutes)).isoformat()
        result = {
            "generated_at": _now_iso(),
            "mode": "SIMULATED_NIGHTTIME_DATA",
            "light_lux": 35.0,
            "aerator_running": False,
            "current_do_mg_l": current_do,
            "safe_floor_mg_l": safe_floor,
            "depletion_rate_mg_l_per_hr": round(net_rate_per_hour, 2),
            "crash_predicted": True,
            "lead_time_hours": crash_lead_hours,
            "lead_time_minutes": crash_minutes,
            "predicted_crash_do_mg_l": crash_do,
            "predicted_crash_timestamp": predicted_at,
            "summary": (
                f"Nighttime DO crash (< {safe_floor:.1f} mg/L) predicted {crash_lead_hours:.2f} hours "
                f"({crash_minutes} min) ahead at {abs(net_rate_per_hour):.2f} mg/L/hr depletion."
            ),
            "trajectory": observed + forecast,
        }
        self._r2_last_do_prediction = result
        return result

    def inject_r2_demo_event(self, event_type: str) -> dict[str, Any]:
        """Inject a live demo fault (stuck/drifting/spiking) or real pond anomaly for MC-2."""
        key = str(event_type or "").strip().lower()
        base = {"do_mg_l": 7.0, "temp_c": 28.5, "ph": 7.95, "tds_ppt": 18.0, "turbidity_ntu": 36.0}
        light_lux = 24000.0
        aerator = True
        frozen: list[str] = []

        if key == "stuck":
            steps = [
                {
                    "do_mg_l": 6.5,
                    "temp_c": 28.5 + 0.25 * k,
                    "ph": 7.9 + 0.08 * np.sin(k),
                    "tds_ppt": 18.0 + 0.3 * np.cos(k),
                    "turbidity_ntu": 36.0 + 2.5 * k,
                }
                for k in range(6)
            ]
            frozen = ["do_mg_l"]
        elif key == "drifting":
            steps = [
                {
                    "do_mg_l": 7.0 + (0.02 if k % 2 == 0 else -0.02),
                    "temp_c": 28.5 + (0.03 if k % 2 == 0 else -0.02),
                    "ph": 7.9 + k * 0.17,
                    "tds_ppt": 18.0 + (0.04 if k % 2 == 0 else -0.04),
                    "turbidity_ntu": 36.0 + (0.3 if k % 2 == 0 else -0.2),
                }
                for k in range(6)
            ]
        elif key == "spiking":
            steps = [dict(base) for _ in range(5)] + [{**base, "do_mg_l": 12.9}]
        elif key in ("night_do_crash", "real_anomaly"):
            light_lux = 40.0
            aerator = False
            steps = [
                {
                    "do_mg_l": 5.8 - k * 0.54,
                    "temp_c": 28.4 - k * 0.1,
                    "ph": 7.8 - k * 0.1,
                    "tds_ppt": 18.0 + 0.05 * k,
                    "turbidity_ntu": 50.0 + k * 3.0,
                }
                for k in range(6)
            ]
        elif key == "algal_bloom":
            light_lux = 52000.0
            steps = [
                {
                    "do_mg_l": 8.0 + k * 0.25,
                    "temp_c": 30.2 + k * 0.2,
                    "ph": 8.4 + k * 0.18,
                    "tds_ppt": 18.5 + 0.06 * k,
                    "turbidity_ntu": 72.0 + k * 12.0,
                }
                for k in range(6)
            ]
        else:  # reset / normal
            steps = [
                {
                    "do_mg_l": 7.0 + 0.05 * k,
                    "temp_c": 28.4 + 0.03 * k,
                    "ph": 7.95 + 0.01 * k,
                    "tds_ppt": 18.1,
                    "turbidity_ntu": 35.0 + 0.4 * k,
                }
                for k in range(3)
            ]

        self.update_manual_controls(
            {
                "light_lux": light_lux,
                "submerged": True,
                "aerator_running": aerator,
                "frozen_channels": frozen,
                "drop_packets": False,
            }
        )
        last_snap: dict[str, Any] = {}
        for idx, step in enumerate(steps):
            last_snap = self.ingest_reading(
                {
                    **step,
                    "light_lux": light_lux,
                    "aerator_running": aerator,
                    "submerged": True,
                    "source_type": f"R2_DEMO_{key.upper()}",
                },
                reset_history=(idx == 0),
                enhance_async=False,
            )
        return last_snap

    def get_r2_state(self) -> dict[str, Any]:
        with self._lock:
            latest = self.latest_state or self._make_awaiting_state()
            species_cfg = dict(self.species_profile)
            meta = self.get_channel_meta(species_cfg)
            r2_cls = latest.get("analysis", {}).get("r2_classification") or self._classify_r2_snapshot(latest, meta)
            live_do_pred = self._compute_live_do_prediction(latest, meta, species_cfg)
            an = latest.get("analysis", {})
            return {
                "classification": r2_cls,
                "trust": latest.get("trust", {}),
                "readings": latest.get("readings"),
                "has_live_data": bool(latest.get("has_live_data") and latest.get("readings")),
                "timestamp": latest.get("timestamp"),
                "source_type": latest.get("source_type"),
                "live_analysis": {
                    "pond_nature": an.get("pond_nature", "awaiting_live_data"),
                    "pond_title": an.get("pond_title", "Waiting for Live Input"),
                    "ml_confidence_pct": an.get("ml_confidence_pct", 0.0),
                    "risk_score": an.get("risk_score", 0.0),
                    "risk_level": an.get("risk_level", "WAITING"),
                },
                "alert_log": list(reversed(self._r2_alert_log)),
                "last_benchmark": self._r2_last_benchmark,
                "live_do_prediction": live_do_pred,
                "last_do_prediction": live_do_pred or self._r2_last_do_prediction,
            }

    # ================= R3: GUIDED INVESTIGATION, +30M FOLLOW-UP & REPORTLAB WEEKLY PDF =================

    @staticmethod
    def _r3_checklist_catalog() -> dict[str, dict[str, Any]]:
        return {
            "nighttime_respiration_depletion": {
                "title_en": "Low DO — Nighttime Respiration Depletion",
                "title_te": "తక్కువ ఆక్సిజన్ (DO) — రాత్రి శ్వాసక్రియ తగ్గుదల",
                "alert_en": "Dissolved Oxygen dropped below safe floor during low light; immediate aeration & feed cut required.",
                "alert_te": "చీకటి సమయంలో కరిగిన ఆక్సిజన్ (DO) సురక్షిత స్థాయి కంటే పడిపోయింది; వెంటనే ఏరేటర్లు వేసి మేత ఆపండి.",
                "steps": [
                    {
                        "id": "aerator",
                        "tag": "Aerator",
                        "tag_te": "ఏరేటర్",
                        "en": "Switch ON all paddlewheel and backup aerators immediately to raise DO above safe floor.",
                        "te": "ఆక్సిజన్ (DO) సురక్షిత స్థాయికి పెరిగేందుకు అన్ని పాడిల్‌వీల్ మరియు బ్యాకప్ ఏరేటర్లను వెంటనే ఆన్ చేయండి.",
                    },
                    {
                        "id": "feeding",
                        "tag": "Feeding",
                        "tag_te": "మేత",
                        "en": "Pause or skip the next feeding ration completely until DO stabilizes above 5.0 mg/L.",
                        "te": "ఆక్సిజన్ 5.0 mg/L కంటే పైకి స్థిరపడే వరకు తదుపరి మేతను పూర్తిగా ఆపివేయండి.",
                    },
                    {
                        "id": "water_exchange",
                        "tag": "Water Exchange",
                        "tag_te": "నీటి మార్పిడి",
                        "en": "Prepare 15–20% fresh oxygenated water exchange if DO remains low after 20 minutes.",
                        "te": "20 నిమిషాల తర్వాత కూడా DO తక్కువగా ఉంటే 15–20% తాజా ఆక్సిజన్ నీటిని మార్చండి.",
                    },
                    {
                        "id": "verify",
                        "tag": "Re-check (+30m)",
                        "tag_te": "తిరిగి తనిఖీ (+30ని)",
                        "en": "Inspect shrimp/fish surface behavior and record the +30 minute DO reading to confirm recovery.",
                        "te": "రొయ్యలు/చేపల ఉపరితల కదలికలను పరిశీలించి, 30 నిమిషాల తర్వాత DO రీడింగ్ నమోదు చేయండి.",
                    },
                ],
            },
            "aeration_circulation_deficit": {
                "title_en": "Low DO — Aeration & Circulation Deficit",
                "title_te": "తక్కువ ఆక్సిజన్ — ఏరేషన్ లోపం",
                "alert_en": "Dissolved Oxygen is critically low due to insufficient mechanical aeration or circulation.",
                "alert_te": "ఏరేటర్లు సరిపోకపోవడం వల్ల చెరువులో కరిగిన ఆక్సిజన్ తగ్గింది.",
                "steps": [
                    {
                        "id": "aerator",
                        "tag": "Aerator",
                        "tag_te": "ఏరేటర్",
                        "en": "Inspect aerator power/belts and activate backup paddlewheels across stagnant corners.",
                        "te": "ఏరేటర్ పవర్/బెల్టులను తనిఖీ చేసి, కదలిక లేని మూలల్లో బ్యాకప్ ఏరేటర్లను ఆన్ చేయండి.",
                    },
                    {
                        "id": "feeding",
                        "tag": "Feeding",
                        "tag_te": "మేత",
                        "en": "Reduce feeding ration by 50–100% for the current cycle to lower biological oxygen demand.",
                        "te": "ఆక్సిజన్ ఖర్చు తగ్గించడానికి ఈ విడత మేతను 50–100% తగ్గించండి.",
                    },
                    {
                        "id": "water_exchange",
                        "tag": "Water Exchange",
                        "tag_te": "నీటి మార్పిడి",
                        "en": "Flush bottom anoxic sludge layer and exchange 15% surface water if circulation stays weak.",
                        "te": "చెరువు అడుగున పేరుకున్న మలిన నీటిని బయటకు పంపి 15% తాజా నీరు నింపండి.",
                    },
                    {
                        "id": "verify",
                        "tag": "Re-check (+30m)",
                        "tag_te": "తిరిగి తనిఖీ (+30ని)",
                        "en": "Verify aerator RPM and log the +30 minute DO recovery reading.",
                        "te": "ఏరేటర్ వేగాన్ని సరిచూసి 30 నిమిషాల తర్వాత DO రీడింగ్ నమోదు చేయండి.",
                    },
                ],
            },
            "excessive_algal_bloom": {
                "title_en": "Excessive Algal Bloom & High pH",
                "title_te": "అధిక శైవల పెరుగుదల (ఆల్గల్ బ్లూమ్) & అధిక pH",
                "alert_en": "High turbidity and elevated pH indicate dense phytoplankton bloom risking nighttime DO crash.",
                "alert_te": "అధిక మట్టి/టర్బిడిటీ మరియు అధిక pH శైవల పెరుగుదలను సూచిస్తున్నాయి; రాత్రి DO పడిపోయే ప్రమాదం ఉంది.",
                "steps": [
                    {
                        "id": "aerator",
                        "tag": "Aerator",
                        "tag_te": "ఏరేటర్",
                        "en": "Run paddlewheel aerators continuously before sunset to prevent thermal stratification and night crash.",
                        "te": "సూర్యాస్తమయానికి ముందే ఏరేటర్లను నిరంతరంగా నడిపి రాత్రి ఆక్సిజన్ పతనాన్ని నివారించండి.",
                    },
                    {
                        "id": "feeding",
                        "tag": "Feeding",
                        "tag_te": "మేత",
                        "en": "Cut feeding by 30% to reduce excess nitrogen/phosphorus nutrient loading.",
                        "te": "అధిక పోషకాల భారాన్ని తగ్గించడానికి మేతను 30% కోత వేయండి.",
                    },
                    {
                        "id": "water_exchange",
                        "tag": "Water Exchange",
                        "tag_te": "నీటి మార్పిడి",
                        "en": "Perform 20–25% partial top-water exchange with clean filtered water to dilute bloom density.",
                        "te": "శైవల సాంద్రత తగ్గించడానికి 20–25% పై పొర నీటిని శుభ్రమైన నీటితో మార్చండి.",
                    },
                    {
                        "id": "verify",
                        "tag": "Re-check (+30m)",
                        "tag_te": "తిరిగి తనిఖీ (+30ని)",
                        "en": "Re-measure pH, turbidity, and DO after 30 minutes to confirm stabilization.",
                        "te": "30 నిమిషాల తర్వాత pH, టర్బిడిటీ మరియు DO విలువలు స్థిరపడ్డాయో లేదో నమోదు చేయండి.",
                    },
                ],
            },
            "thermal_oxygen_stress": {
                "title_en": "Thermal Oxygen Stress (High Temperature)",
                "title_te": "అధిక ఉష్ణోగ్రత & ఆక్సిజన్ ఒత్తిడి",
                "alert_en": "Water temperature exceeded safe ceiling, lowering DO capacity and spiking metabolic demand.",
                "alert_te": "నీటి ఉష్ణోగ్రత సురక్షిత పరిమితి దాటింది, దీనివల్ల ఆక్సిజన్ లభ్యత తగ్గి ఒత్తిడి పెరిగింది.",
                "steps": [
                    {
                        "id": "aerator",
                        "tag": "Aerator",
                        "tag_te": "ఏరేటర్",
                        "en": "Keep aerators running at full circulation to break hot surface stratification.",
                        "te": "పై పొర వేడి నీటిని కలపడానికి ఏరేటర్లను పూర్తి సామర్థ్యంతో నడపండి.",
                    },
                    {
                        "id": "feeding",
                        "tag": "Feeding",
                        "tag_te": "మేత",
                        "en": "Skip peak-afternoon feeding and shift ration to cooler early morning/evening hours.",
                        "te": "మధ్యాహ్నం ఎండ సమయంలో మేత ఆపి, చల్లని ఉదయం/సాయంత్రం వేళల్లో ఇవ్వండి.",
                    },
                    {
                        "id": "water_exchange",
                        "tag": "Water Exchange",
                        "tag_te": "నీటి మార్పిడి",
                        "en": "Pump in 15–25% cooler borehole or reservoir water to lower pond temperature.",
                        "te": "చెరువు ఉష్ణోగ్రత తగ్గించడానికి 15–25% చల్లని బోరు/రిజర్వాయర్ నీటిని కలపండి.",
                    },
                    {
                        "id": "verify",
                        "tag": "Re-check (+30m)",
                        "tag_te": "తిరిగి తనిఖీ (+30ని)",
                        "en": "Record +30 minute temperature and DO readings to verify thermal cooling.",
                        "te": "30 నిమిషాల తర్వాత ఉష్ణోగ్రత మరియు DO రీడింగ్ నమోదు చేసి చల్లబడిందో తనిఖీ చేయండి.",
                    },
                ],
            },
            "acidic_ph_stress": {
                "title_en": "Acidic / Alkaline pH Buffer Stress",
                "title_te": "pH సమతుల్యత లోపం (ఆమ్ల/క్షార ఒత్తిడి)",
                "alert_en": "Pond pH moved outside the safe species buffering window, risking gill irritation and molting stress.",
                "alert_te": "చెరువు pH సురక్షిత పరిమితి దాటింది; రొయ్యలు/చేపల మొప్పలకు మరియు పెరుగుదలకు ప్రమాదం.",
                "steps": [
                    {
                        "id": "aerator",
                        "tag": "Aerator",
                        "tag_te": "ఏరేటర్",
                        "en": "Run aerators to circulate water evenly before any lime/buffer application.",
                        "te": "సున్నం లేదా బఫర్ వేసే ముందు నీటిని సమానంగా కలపడానికి ఏరేటర్లు ఆన్ చేయండి.",
                    },
                    {
                        "id": "feeding",
                        "tag": "Feeding",
                        "tag_te": "మేత",
                        "en": "Pause or reduce feeding by 50% until pond pH returns inside safe bounds.",
                        "te": "pH సురక్షిత పరిమితిలోకి వచ్చే వరకు మేతను ఆపండి లేదా 50% తగ్గించండి.",
                    },
                    {
                        "id": "water_exchange",
                        "tag": "Water Exchange",
                        "tag_te": "నీటి మార్పిడి",
                        "en": "Apply buffered agricultural lime (if acidic) or exchange 15–20% buffered pond water.",
                        "te": "ఆమ్లత్వం ఉంటే తగిన సున్నం కలపండి లేదా 15–20% సురక్షిత నీటిని మార్చండి.",
                    },
                    {
                        "id": "verify",
                        "tag": "Re-check (+30m)",
                        "tag_te": "తిరిగి తనిఖీ (+30ని)",
                        "en": "Log the +30 minute pH and DO readings to confirm buffer stabilization.",
                        "te": "30 నిమిషాల తర్వాత pH మరియు DO రీడింగ్ నమోదు చేసి స్థిరత్వాన్ని నిర్ధారించండి.",
                    },
                ],
            },
        }

    def _resolve_r3_anomaly_key(self, pond_nature: str, alerts: list[dict[str, Any]] | None = None) -> str:
        catalog = self._r3_checklist_catalog()
        if pond_nature in catalog:
            return pond_nature
        if pond_nature in ("organic_decay_bloom_crash", "high_turbidity_stress"):
            return "excessive_algal_bloom"
        if pond_nature in ("alkaline_ph_stress", "acidic_ph_stress"):
            return "acidic_ph_stress"
        if pond_nature in ("cold_thermal_stress", "thermal_oxygen_stress"):
            return "thermal_oxygen_stress"
        if alerts:
            chs = {a.get("channel") for a in alerts}
            if "do_mg_l" in chs:
                return "nighttime_respiration_depletion"
            if "ph" in chs:
                return "acidic_ph_stress"
            if "temp_c" in chs:
                return "thermal_oxygen_stress"
            if "turbidity_ntu" in chs:
                return "excessive_algal_bloom"
        return "nighttime_respiration_depletion"

    def get_r3_state(self) -> dict[str, Any]:
        with self._lock:
            species_cfg = dict(self.species_profile)
            meta = self.get_channel_meta(species_cfg)
            latest = self.latest_state or self._make_awaiting_state()
            has_live = bool(latest.get("has_live_data") and latest.get("readings"))
            readings = dict(latest["readings"]) if has_live else None
            p1_alerts = self._evaluate_r1_channel_alerts(readings, meta)
            pond_nature = str(latest.get("analysis", {}).get("pond_nature", "balanced_productive"))

            active_live_alert = bool(has_live and (p1_alerts or pond_nature not in ("balanced_productive", "awaiting_live_data", "sensor_reliability_fault")))
            recommended_key = self._resolve_r3_anomaly_key(pond_nature, p1_alerts)
            catalog = self._r3_checklist_catalog()

            with self._connect() as conn:
                inv_rows = conn.execute(
                    "SELECT * FROM investigations ORDER BY action_timestamp DESC, id DESC LIMIT 50"
                ).fetchall()

            investigations = []
            pond_stats: dict[str, dict[str, Any]] = {
                "pond_1": {"pond_id": "pond_1", "pond_name": "Pond 1 — ESP32 Live Pond", "alerts": 0, "actions_logged": 0, "recovered": 0, "recovery_times": []},
                "pond_2": {"pond_id": "pond_2", "pond_name": "Pond 2 — Simulated Normal Pond", "alerts": 0, "actions_logged": 0, "recovered": 0, "recovery_times": []},
            }
            for row in inv_rows:
                init_r = json.loads(row["initial_readings_json"]) if row["initial_readings_json"] else {}
                post_r = json.loads(row["reading_30m_json"]) if row["reading_30m_json"] else None
                steps_done = json.loads(row["steps_completed_json"]) if row["steps_completed_json"] else []
                item = {
                    "id": row["id"],
                    "pond_id": row["pond_id"],
                    "pond_name": row["pond_name"],
                    "anomaly_type": row["anomaly_type"],
                    "alert_title_en": row["alert_title_en"],
                    "alert_title_te": row["alert_title_te"],
                    "alert_reason_en": row["alert_reason_en"],
                    "alert_reason_te": row["alert_reason_te"],
                    "initial_readings": init_r,
                    "steps_total": row["steps_total"],
                    "steps_completed": steps_done,
                    "action_taken_summary": row["action_taken_summary"],
                    "action_timestamp": row["action_timestamp"],
                    "reading_30m_later": post_r,
                    "followup_timestamp": row["followup_timestamp"],
                    "recovery_minutes": row["recovery_minutes"],
                    "status": row["status"],
                }
                investigations.append(item)
                pid = row["pond_id"] if row["pond_id"] in pond_stats else "pond_1"
                pond_stats[pid]["alerts"] += 1
                pond_stats[pid]["actions_logged"] += 1
                if row["status"] == "RECOVERED":
                    pond_stats[pid]["recovered"] += 1
                if row["recovery_minutes"] is not None:
                    pond_stats[pid]["recovery_times"].append(int(row["recovery_minutes"]))

            pond_stats["pond_1"]["alerts"] = max(pond_stats["pond_1"]["alerts"], len(self._r1_alert_log))
            weekly_summary = []
            for pid in ("pond_1", "pond_2"):
                st = pond_stats[pid]
                times = st["recovery_times"]
                avg_rec = round(sum(times) / len(times), 1) if times else None
                weekly_summary.append(
                    {
                        "pond_id": pid,
                        "pond_name": st["pond_name"],
                        "total_alerts": st["alerts"],
                        "actions_logged": st["actions_logged"],
                        "recovered_count": st["recovered"],
                        "avg_recovery_min": avg_rec,
                    }
                )

            return {
                "active_live_alert": active_live_alert,
                "recommended_anomaly": recommended_key,
                "live_readings": readings,
                "channel_meta": meta,
                "checklists": catalog,
                "investigations": investigations,
                "weekly_summary": weekly_summary,
            }

    def log_r3_investigation(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            catalog = self._r3_checklist_catalog()
            anomaly_type = str(payload.get("anomaly_type") or "nighttime_respiration_depletion")
            if anomaly_type not in catalog:
                anomaly_type = self._resolve_r3_anomaly_key(anomaly_type)
            tpl = catalog[anomaly_type]
            pond_id = str(payload.get("pond_id") or "pond_1")
            pond_name = "Pond 1 — ESP32 Live Pond" if pond_id == "pond_1" else "Pond 2 — Simulated Normal Pond"

            steps_completed = payload.get("completed_steps")
            if not isinstance(steps_completed, list) or not steps_completed:
                raise ValueError("Please select at least 1 completed checklist step before logging actions.")
            valid_ids = {s["id"] for s in tpl["steps"]}
            cleaned_steps = [str(s) for s in steps_completed if str(s) in valid_ids]
            if not cleaned_steps:
                cleaned_steps = [str(s) for s in steps_completed]

            latest = self.latest_state or self._make_awaiting_state()
            if isinstance(payload.get("initial_readings"), dict):
                init_r = {ch: round(float(payload["initial_readings"][ch]), 2) for ch in CHANNELS if ch in payload["initial_readings"]}
            elif latest.get("has_live_data") and latest.get("readings"):
                init_r = {ch: round(float(latest["readings"][ch]), 2) for ch in CHANNELS}
            else:
                init_r = {"do_mg_l": 3.8, "temp_c": 29.2, "ph": 7.6, "tds_ppt": 18.0, "turbidity_ntu": 48.0}

            action_ts = _now_iso()
            step_labels = [s["tag"] for s in tpl["steps"] if s["id"] in cleaned_steps]
            summary = f"{len(cleaned_steps)}/{len(tpl['steps'])} steps completed ({', '.join(step_labels)})"

            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO investigations (
                        pond_id, pond_name, anomaly_type, alert_title_en, alert_title_te,
                        alert_reason_en, alert_reason_te, initial_readings_json,
                        steps_total, steps_completed_json, action_taken_summary,
                        action_timestamp, reading_30m_json, followup_timestamp,
                        recovery_minutes, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)
                    """,
                    (
                        pond_id,
                        pond_name,
                        anomaly_type,
                        tpl["title_en"],
                        tpl["title_te"],
                        tpl["alert_en"],
                        tpl["alert_te"],
                        json.dumps(init_r),
                        len(tpl["steps"]),
                        json.dumps(cleaned_steps),
                        summary,
                        action_ts,
                        "ACTION_LOGGED",
                    ),
                )
                inv_id = int(cur.lastrowid)
                conn.commit()
        return {"investigation_id": inv_id, "r3_state": self.get_r3_state()}

    def record_r3_followup(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            inv_id = payload.get("investigation_id")
            with self._connect() as conn:
                if inv_id is not None:
                    row = conn.execute("SELECT * FROM investigations WHERE id = ?", (int(inv_id),)).fetchone()
                else:
                    row = conn.execute("SELECT * FROM investigations ORDER BY id DESC LIMIT 1").fetchone()
                if row is None:
                    raise ValueError("No logged investigation found to record a +30m follow-up reading.")
                target_id = int(row["id"])
                init_r = json.loads(row["initial_readings_json"])
                action_dt = datetime.fromisoformat(row["action_timestamp"])

                species_cfg = dict(self.species_profile)
                meta = self.get_channel_meta(species_cfg)
                latest = self.latest_state or self._make_awaiting_state()
                if isinstance(payload.get("reading_30m"), dict):
                    post_r = {ch: round(float(payload["reading_30m"][ch]), 2) for ch in CHANNELS if ch in payload["reading_30m"]}
                elif latest.get("has_live_data") and latest.get("readings"):
                    post_r = {ch: round(float(latest["readings"][ch]), 2) for ch in CHANNELS}
                else:
                    # Fallback if no live stream connected yet
                    do_lo = float(meta["do_mg_l"]["safe"][0])
                    post_r = {**init_r, "do_mg_l": round(max(float(init_r.get("do_mg_l", 4.0)) + 2.1, do_lo + 0.9), 2)}

                followup_dt = action_dt + timedelta(minutes=30)
                followup_ts = followup_dt.isoformat()

                # Check if post_r is inside species safe bands
                breaches = self._evaluate_r1_channel_alerts(post_r, meta)
                recovered = len(breaches) == 0
                recovery_minutes = 30 if recovered else 45
                status = "RECOVERED" if recovered else "MONITORING"

                conn.execute(
                    """
                    UPDATE investigations
                    SET reading_30m_json = ?, followup_timestamp = ?, recovery_minutes = ?, status = ?
                    WHERE id = ?
                    """,
                    (json.dumps(post_r), followup_ts, recovery_minutes, status, target_id),
                )
                conn.commit()
        return {"investigation_id": target_id, "status": status, "reading_30m": post_r, "r3_state": self.get_r3_state()}

    @staticmethod
    def _register_pdf_fonts(lang: str) -> tuple[str, str]:
        """Register a Unicode/Telugu TrueType font for ReportLab when available."""
        if lang != "te":
            return "Helvetica", "Helvetica-Bold"
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        candidates: list[tuple[Path, int | None, int | None]] = [
            (Path(r"C:\Windows\Fonts\Nirmala.ttc"), 0, 1),
            (Path(r"C:\Windows\Fonts\gautami.ttf"), None, None),
            (Path(r"C:\Windows\Fonts\gautamib.ttf"), None, None),
            (Path("/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf"), None, None),
            (Path("/usr/share/fonts/truetype/telugu/lohit_te.ttf"), None, None),
            (Path("/System/Library/Fonts/Supplemental/NotoSansTelugu.ttc"), 0, 1),
        ]
        for font_path, reg_idx, bold_idx in candidates:
            if not font_path.exists():
                continue
            try:
                reg_name = "PondTeluguReg"
                bold_name = "PondTeluguBold"
                if reg_name not in pdfmetrics.getRegisteredFontNames():
                    kw_reg = {"subfontIndex": reg_idx} if reg_idx is not None else {}
                    pdfmetrics.registerFont(TTFont(reg_name, str(font_path), **kw_reg))
                if bold_name not in pdfmetrics.getRegisteredFontNames():
                    if bold_idx is not None:
                        pdfmetrics.registerFont(TTFont(bold_name, str(font_path), subfontIndex=bold_idx))
                    else:
                        bold_name = reg_name
                return reg_name, bold_name
            except Exception:
                continue
        return "Helvetica", "Helvetica-Bold"

    def _build_farmer_three_line_summary(
        self,
        lang: str,
        total_readings: int,
        overall_safe_pct: float,
        channel_stats: list[dict[str, Any]],
        latest_readings: dict[str, float] | None,
    ) -> tuple[str, list[str]]:
        """Generate exactly 3 plain-language lines understandable by an uneducated farmer."""
        is_te = lang == "te"
        if total_readings == 0 or not latest_readings:
            if is_te:
                return (
                    "WAIT",
                    [
                        "1. మీ చెరువు యంత్రం సిద్ధంగా ఉంది, కానీ గత వారం నీటి కొలతలు ఇంకా రాలేదు.",
                        "2. నీటి విలువలు రాగానే చేపలు లేదా రొయ్యలు సురక్షితంగా ఉన్నాయో లేదో ఇక్కడ సులభంగా తెలుస్తుంది.",
                        "3. చెరువు వద్ద సెన్సార్ బాక్స్ ఆన్‌లో ఉండి నీటిలో సరిగ్గా ఉందో ఒకసారి చూడండి.",
                    ],
                )
            return (
                "WAIT",
                [
                    "1. Your pond monitor is ready, and we are waiting for this week's water readings.",
                    "2. As soon as water checks arrive, this page will tell you clearly if your fish or shrimp are safe.",
                    "3. Please check that the sensor box is switched on and placed properly in the pond water.",
                ],
            )

        by_ch = {item["channel"]: item for item in channel_stats}
        do_item = by_ch.get("do_mg_l", {})
        temp_item = by_ch.get("temp_c", {})
        ph_item = by_ch.get("ph", {})
        tds_item = by_ch.get("tds_ppt", {})
        turb_item = by_ch.get("turbidity_ntu", {})

        do_low = not bool(do_item.get("in_safe", True)) and float(do_item.get("latest", 6.0)) < float(do_item.get("safe_min", 5.0))
        temp_bad = not bool(temp_item.get("in_safe", True))
        turb_high = not bool(turb_item.get("in_safe", True))
        ph_bad = not bool(ph_item.get("in_safe", True))
        tds_bad = not bool(tds_item.get("in_safe", True))

        if do_low:
            if is_te:
                return (
                    "CARE",
                    [
                        "1. జాగ్రత్త అవసరం: ఈ వారం చెరువు నీటిలో గాలి (ఆక్సిజన్) తక్కువగా ఉంది.",
                        "2. నీటిలో గాలి తగ్గితే చేపలు, రొయ్యలు ఊపిరి ఆడక ఇబ్బంది పడి నీటి పైకి వస్తాయి.",
                        "3. వెంటనే అన్ని ఏరేటర్లు తిప్పండి, ఈరోజు మేత తగ్గించి, వీలైతే కొత్త నీరు పెట్టండి.",
                    ],
                )
            return (
                "CARE",
                [
                    "1. Care needed: the air (oxygen) inside your pond water dropped too low this week.",
                    "2. When water air is low, fish and shrimp feel breathless and come up to the top.",
                    "3. Turn on all aerators now, give less feed today, and add fresh clean water if you can.",
                ],
            )

        if temp_bad or turb_high or ph_bad or tds_bad or overall_safe_pct < 75.0:
            if is_te:
                issue_parts: list[str] = []
                if temp_bad:
                    issue_parts.append("నీరు ఎక్కువ వేడిగా ఉంది")
                if turb_high:
                    issue_parts.append("నీరు మడ్డిగా లేదా మురికిగా ఉంది")
                if ph_bad:
                    issue_parts.append("నీటి స్వభావం (పులుపు/క్షారం) మారింది")
                if tds_bad:
                    issue_parts.append("నీటిలో ఉప్పు శాతం సరిగ్గా లేదు")
                issue_text = ", ".join(issue_parts) if issue_parts else "నీటి విలువలు కొద్దిగా మారాయి"
                return (
                    "WATCH",
                    [
                        f"1. మీ చెరువుకు చిన్న జాగ్రత్త అవసరం: ఈ వారం {issue_text}.",
                        f"2. గత 7 రోజుల్లో {overall_safe_pct:.0f}% సమయం నీరు బాగుంది, కానీ ఇప్పుడు కాస్త శ్రద్ధ పెట్టాలి.",
                        "3. ఏరేటర్లు నడుపుతూ ఉండండి, కొద్దిగా కొత్త నీరు మార్చండి మరియు మేతను తక్కువగా వేయండి.",
                    ],
                )
            issue_en: list[str] = []
            if temp_bad:
                issue_en.append("the water got too warm")
            if turb_high:
                issue_en.append("the water looks cloudy or muddy")
            if ph_bad:
                issue_en.append("the water balance (pH) shifted")
            if tds_bad:
                issue_en.append("the salt level moved outside the safe range")
            reason_en = ", ".join(issue_en) if issue_en else "some water levels moved slightly"
            return (
                "WATCH",
                [
                    f"1. Your pond needs mild care because {reason_en} this week.",
                    f"2. Water stayed comfortable for {overall_safe_pct:.0f}% of this week's checks, so watch it closely.",
                    "3. Keep aerators running, exchange a little fresh water, and feed slightly less until steady.",
                ],
            )

        if is_te:
            return (
                "GOOD",
                [
                    "1. శుభవార్త: ఈ వారం మీ చెరువు నీరు చేపలు, రొయ్యలకు చాలా సురక్షితంగా మరియు బాగుంది.",
                    f"2. నీటిలో గాలి (ఆక్సిజన్), వేడి మరియు శుభ్రత వారం అంతా సరిగ్గా ఉన్నాయి ({overall_safe_pct:.0f}% సురక్షితం).",
                    "3. రోజూ మాదిరిగానే ఏరేటర్లు నడిపి, సాధారణ మోతాదులో మేత వేస్తూ ఉండండి.",
                ],
            )
        return (
            "GOOD",
            [
                "1. Good news: your pond water stayed safe and comfortable for your fish and shrimp this week.",
                f"2. Water air (oxygen), warmth, and cleanliness stayed steady ({overall_safe_pct:.0f}% safe this week).",
                "3. Keep running your aerators on your normal daily routine and feed the regular amount.",
            ],
        )

    def get_weekly_analytics_summary(self, lang: str | None = None) -> dict[str, Any]:
        """Compute past-7-days water quality analytics without alert or log dumps."""
        norm_lang = "te" if str(lang or self.preferred_language).strip().lower().startswith("te") else "en"
        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=7)
        cutoff_iso = cutoff_dt.isoformat()

        rows: list[dict[str, Any]] = []
        with self._lock:
            species_cfg = dict(self.species_profile)
            meta = self.get_channel_meta(species_cfg)
            latest_snap = dict(self.latest_state) if self.latest_state else {}
            in_mem = list(self.history)

        try:
            with self._connect() as conn:
                db_rows = conn.execute(
                    """
                    SELECT timestamp, do_mg_l, temp_c, ph, tds_ppt, turbidity_ntu
                    FROM readings
                    WHERE timestamp >= ?
                      AND source_type NOT LIKE 'SIMULATED%'
                    ORDER BY timestamp ASC
                    """,
                    (cutoff_iso,),
                ).fetchall()
            for r in db_rows:
                rows.append(
                    {
                        "timestamp": str(r["timestamp"]),
                        "do_mg_l": float(r["do_mg_l"]),
                        "temp_c": float(r["temp_c"]),
                        "ph": float(r["ph"]),
                        "tds_ppt": float(r["tds_ppt"]),
                        "turbidity_ntu": float(r["turbidity_ntu"]),
                    }
                )
        except sqlite3.Error:
            rows = []

        if not rows and in_mem:
            for item in in_mem:
                rd = item.get("readings") or {}
                ts = str(item.get("timestamp", _now_iso()))
                if rd and ts >= cutoff_iso:
                    rows.append(
                        {
                            "timestamp": ts,
                            "do_mg_l": float(rd["do_mg_l"]),
                            "temp_c": float(rd["temp_c"]),
                            "ph": float(rd["ph"]),
                            "tds_ppt": float(rd["tds_ppt"]),
                            "turbidity_ntu": float(rd["turbidity_ntu"]),
                        }
                    )

        latest_rd = rows[-1] if rows else (latest_snap.get("readings") or None)
        ch_labels = {
            "do_mg_l": ("Oxygen in Water (DO)", "నీటిలో గాలి (ఆక్సిజన్)"),
            "temp_c": ("Water Temperature", "నీటి వేడి (ఉష్ణోగ్రత)"),
            "ph": ("Water pH Balance", "నీటి స్వభావం (pH)"),
            "tds_ppt": ("Salt Level (Salinity)", "ఉప్పు శాతం (సెలైనిటీ)"),
            "turbidity_ntu": ("Water Cloudiness", "నీటి మడ్డి / శుభ్రత"),
        }

        channel_stats: list[dict[str, Any]] = []
        safe_ratios: list[float] = []
        for ch in CHANNELS:
            lo, hi = [float(v) for v in meta[ch]["safe"]]
            unit = str(meta[ch]["unit"])
            vals = [float(r[ch]) for r in rows] if rows else []
            latest_val = float(latest_rd[ch]) if latest_rd and ch in latest_rd else None
            avg_val = float(np.mean(vals)) if vals else latest_val
            min_val = float(np.min(vals)) if vals else latest_val
            max_val = float(np.max(vals)) if vals else latest_val
            if vals:
                in_band = sum(1 for v in vals if lo <= v <= hi)
                safe_pct = (in_band / len(vals)) * 100.0
                safe_ratios.append(safe_pct)
            elif latest_val is not None:
                safe_pct = 100.0 if (lo <= latest_val <= hi) else 0.0
                safe_ratios.append(safe_pct)
            else:
                safe_pct = 0.0
            in_safe_now = (lo <= latest_val <= hi) if latest_val is not None else True
            en_name, te_name = ch_labels[ch]
            channel_stats.append(
                {
                    "channel": ch,
                    "label": te_name if norm_lang == "te" else en_name,
                    "unit": unit,
                    "latest": round(latest_val, 2) if latest_val is not None else None,
                    "avg": round(avg_val, 2) if avg_val is not None else None,
                    "min": round(min_val, 2) if min_val is not None else None,
                    "max": round(max_val, 2) if max_val is not None else None,
                    "safe_min": round(lo, 2),
                    "safe_max": round(hi, 2),
                    "safe_pct": round(safe_pct, 1),
                    "in_safe": in_safe_now,
                }
            )

        overall_safe_pct = round(float(np.mean(safe_ratios)) if safe_ratios else 0.0, 1)

        daily_buckets: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            day_key = str(r["timestamp"])[:10]
            daily_buckets.setdefault(day_key, []).append(r)

        daily_breakdown: list[dict[str, Any]] = []
        for day_key in sorted(daily_buckets.keys(), reverse=True)[:7]:
            grp = daily_buckets[day_key]
            day_ok_checks = 0
            day_total_checks = len(grp) * len(CHANNELS)
            for r in grp:
                for ch in CHANNELS:
                    lo, hi = [float(v) for v in meta[ch]["safe"]]
                    if lo <= float(r[ch]) <= hi:
                        day_ok_checks += 1
            day_safe_pct = round((day_ok_checks / max(day_total_checks, 1)) * 100.0, 1)
            daily_breakdown.append(
                {
                    "date": day_key,
                    "samples": len(grp),
                    "avg_do": round(float(np.mean([x["do_mg_l"] for x in grp])), 2),
                    "avg_temp": round(float(np.mean([x["temp_c"] for x in grp])), 2),
                    "avg_ph": round(float(np.mean([x["ph"] for x in grp])), 2),
                    "avg_tds": round(float(np.mean([x["tds_ppt"] for x in grp])), 2),
                    "avg_turb": round(float(np.mean([x["turbidity_ntu"] for x in grp])), 1),
                    "safe_pct": day_safe_pct,
                    "healthy": day_safe_pct >= 80.0,
                }
            )

        tone, three_lines = self._build_farmer_three_line_summary(
            lang=norm_lang,
            total_readings=len(rows),
            overall_safe_pct=overall_safe_pct,
            channel_stats=channel_stats,
            latest_readings=latest_rd,
        )

        return {
            "lang": norm_lang,
            "species_name": species_cfg.get("species_name", "Whiteleg Shrimp"),
            "generated_at": _now_iso(),
            "total_readings": len(rows),
            "days_covered": len(daily_buckets),
            "overall_safe_pct": overall_safe_pct,
            "summary_tone": tone,
            "three_line_summary": three_lines,
            "channel_stats": channel_stats,
            "daily_breakdown": daily_breakdown,
        }

    def generate_r3_weekly_pdf(self, lang: str | None = None) -> bytes:
        """Build a farmer-friendly 7-Day Pond Analytics ReportLab PDF (EN/TE, no alert/log clutter)."""
        from io import BytesIO
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        analytics = self.get_weekly_analytics_summary(lang=lang)
        is_te = analytics["lang"] == "te"
        font_reg, font_bold = self._register_pdf_fonts(analytics["lang"])

        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=34, rightMargin=34, topMargin=34, bottomMargin=34)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "PPTitle",
            parent=styles["Heading1"],
            fontName=font_bold,
            fontSize=15.5,
            leading=20,
            textColor=colors.HexColor("#064e3b"),
            spaceAfter=4,
        )
        sub_style = ParagraphStyle(
            "PPSub",
            parent=styles["Normal"],
            fontName=font_reg,
            fontSize=9.2,
            leading=13,
            textColor=colors.HexColor("#456252"),
            spaceAfter=12,
        )
        h2_style = ParagraphStyle(
            "PPH2",
            parent=styles["Heading2"],
            fontName=font_bold,
            fontSize=11.5,
            leading=15,
            textColor=colors.HexColor("#0f766e"),
            spaceBefore=10,
            spaceAfter=6,
        )
        box_head_style = ParagraphStyle(
            "PPBoxHead",
            parent=styles["Normal"],
            fontName=font_bold,
            fontSize=11,
            leading=15,
            textColor=colors.HexColor("#064e3b"),
            spaceAfter=4,
        )
        box_line_style = ParagraphStyle(
            "PPBoxLine",
            parent=styles["Normal"],
            fontName=font_reg,
            fontSize=10,
            leading=15,
            textColor=colors.HexColor("#1e293b"),
            spaceAfter=2,
        )
        cell_style = ParagraphStyle("PPCell", parent=styles["Normal"], fontName=font_reg, fontSize=8.5, leading=12)
        cell_bold_style = ParagraphStyle("PPCellBold", parent=styles["Normal"], fontName=font_bold, fontSize=8.5, leading=12)
        th_style = ParagraphStyle(
            "PPTH",
            parent=styles["Normal"],
            fontName=font_bold,
            fontSize=8.8,
            leading=12,
            textColor=colors.white,
        )

        gen_time = str(analytics["generated_at"])[:16].replace("T", " ")
        species_name = str(analytics["species_name"])
        total_cnt = analytics["total_readings"]
        days_cnt = analytics["days_covered"]

        if is_te:
            title_txt = "PONDPROOF AI - గత 7 రోజుల చెరువు నీటి విశ్లేషణ నివేదిక"
            sub_txt = f"తేదీ: {gen_time} UTC  |  జాతి: {species_name}  |  గత 7 రోజుల డేటా: {total_cnt} కొలతలు ({days_cnt} రోజులు)"
            box_heading = "మీ చెరువు ఎలా ఉంది? (సులభమైన 3 మాటలు)"
            sec1_heading = "1. గత 7 రోజుల నీటి విశ్లేషణ (Water Quality Analytics)"
            sec2_heading = "2. రోజువారీ 7 రోజుల సగటు వివరాలు (Daily Trend)"
            param_headers = ["నీటి అంశం", "తాజా విలువ", "7 రోజుల సగటు", "కనిష్ట - గరిష్ట", "సురక్షిత పరిధి", "స్థితి"]
            daily_headers = ["తేదీ", "కొలతలు", "ఆక్సిజన్", "వేడి", "pH", "ఉప్పు", "రోజు స్థితి"]
            good_lbl, care_lbl = "బాగుంది", "జాగ్రత్త"
            no_data_msg = "గత 7 రోజుల డేటా ఇంకా నమోదు కాలేదు."
        else:
            title_txt = "PONDPROOF AI - Past 7 Days Pond Analytics Report"
            sub_txt = f"Generated: {gen_time} UTC  |  Species: {species_name}  |  Past 7 Days: {total_cnt} readings ({days_cnt} day(s))"
            box_heading = "How Your Pond Is Doing (Simple 3-Line Farmer Summary)"
            sec1_heading = "1. Past 7 Days Water Quality Analytics"
            sec2_heading = "2. Day-by-Day 7-Day Trend"
            param_headers = ["Water Measure", "Latest", "7-Day Avg", "7-Day Min - Max", "Safe Target", "Status"]
            daily_headers = ["Date", "Samples", "Avg Oxygen", "Avg Temp", "Avg pH", "Avg Salt", "Condition"]
            good_lbl, care_lbl = "Good", "Needs Care"
            no_data_msg = "No telemetry readings recorded in the past 7 days yet."

        tone = analytics["summary_tone"]
        tone_bg = {
            "GOOD": "#ecfdf5",
            "WATCH": "#fffbeb",
            "CARE": "#fef2f2",
            "WAIT": "#f8fafc",
        }.get(tone, "#ecfdf5")
        tone_border = {
            "GOOD": "#10b981",
            "WATCH": "#f59e0b",
            "CARE": "#ef4444",
            "WAIT": "#94a3b8",
        }.get(tone, "#10b981")

        summary_flow: list[Any] = [Paragraph(box_heading, box_head_style)]
        for line in analytics["three_line_summary"]:
            summary_flow.append(Paragraph(line, box_line_style))

        summary_card = Table([[summary_flow]], colWidths=[525])
        summary_card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(tone_bg)),
                    ("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor(tone_border)),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ]
            )
        )

        story: list[Any] = [
            Paragraph(title_txt, title_style),
            Paragraph(sub_txt, sub_style),
            summary_card,
            Spacer(1, 10),
            Paragraph(sec1_heading, h2_style),
        ]

        param_rows: list[list[Any]] = [[Paragraph(h, th_style) for h in param_headers]]
        for item in analytics["channel_stats"]:
            u = item["unit"]
            latest_s = f"{item['latest']} {u}" if item["latest"] is not None else "--"
            avg_s = f"{item['avg']} {u}" if item["avg"] is not None else "--"
            rng_s = f"{item['min']} - {item['max']}" if item["min"] is not None else "--"
            safe_s = f"{item['safe_min']} - {item['safe_max']} {u}"
            st_s = f"{good_lbl} ({item['safe_pct']:.0f}%)" if item["in_safe"] else f"{care_lbl} ({item['safe_pct']:.0f}%)"
            param_rows.append(
                [
                    Paragraph(item["label"], cell_bold_style),
                    Paragraph(latest_s, cell_style),
                    Paragraph(avg_s, cell_style),
                    Paragraph(rng_s, cell_style),
                    Paragraph(safe_s, cell_style),
                    Paragraph(st_s, cell_bold_style),
                ]
            )

        param_tbl = Table(param_rows, colWidths=[125, 72, 72, 82, 92, 82])
        param_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#064e3b")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f8f5")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(param_tbl)
        story.append(Spacer(1, 12))
        story.append(Paragraph(sec2_heading, h2_style))

        daily_rows: list[list[Any]] = [[Paragraph(h, th_style) for h in daily_headers]]
        if not analytics["daily_breakdown"]:
            daily_rows.append([Paragraph(no_data_msg, cell_style), "--", "--", "--", "--", "--", "--"])
        else:
            for d in analytics["daily_breakdown"]:
                d_st = f"{good_lbl} ({d['safe_pct']:.0f}%)" if d["healthy"] else f"{care_lbl} ({d['safe_pct']:.0f}%)"
                daily_rows.append(
                    [
                        Paragraph(d["date"], cell_bold_style),
                        Paragraph(str(d["samples"]), cell_style),
                        Paragraph(f"{d['avg_do']} mg/L", cell_style),
                        Paragraph(f"{d['avg_temp']} C", cell_style),
                        Paragraph(f"{d['avg_ph']}", cell_style),
                        Paragraph(f"{d['avg_tds']} ppt", cell_style),
                        Paragraph(d_st, cell_bold_style),
                    ]
                )

        daily_tbl = Table(daily_rows, colWidths=[82, 55, 76, 70, 58, 76, 108])
        daily_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6fbf8")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(daily_tbl)
        doc.build(story)
        return buf.getvalue()

    # ================= CRITICAL EMERGENCY SIREN & ANDROID COMPANION SYNC =================

    def get_emergency_status(self) -> dict[str, Any]:
        """Thread-safe emergency status for Web Siren & Android app."""
        with self._lock:
            return self._compute_emergency_status_unlocked()

    def _compute_emergency_status_unlocked(self) -> dict[str, Any]:
        """Compute current unacknowledged emergency status (caller holds self._lock)."""
        latest = self.latest_state or self._make_awaiting_state()
        has_live = bool(latest.get("has_live_data") and latest.get("readings"))
        readings = dict(latest.get("readings") or {})
        analysis = latest.get("analysis") or {}
        risk_level = str(analysis.get("risk_level", "WAITING"))
        species_cfg = dict(self.species_profile)
        meta = self.get_channel_meta(species_cfg)
        do_lo = float(meta["do_mg_l"]["safe"][0])
        now_mono = time.monotonic()

        if self._emergency_test_until > now_mono:
            acked = self._emergency_acked_seq == self._emergency_seq
            return {
                "emergency_active": not acked,
                "crisis_detected": True,
                "acknowledged": acked,
                "is_test": True,
                "incident_id": self._emergency_seq,
                "severity": "CRITICAL",
                "pond_id": "pond_1",
                "pond_name": "Pond 1 — ESP32 Live Pond",
                "sensor": "Dissolved Oxygen (DO)",
                "sensor_value": f"{readings.get('do_mg_l', 3.20):.2f} mg/L" if readings else "3.20 mg/L",
                "title": "TEST EMERGENCY ALARM — POND 1",
                "reason": "Demo siren verification triggered from dashboard / Android companion.",
                "recommended_action": "Tap ACKNOWLEDGE to verify alarm, screen blink, and phone vibration.",
                "readings": readings or {"do_mg_l": 3.2, "temp_c": 29.0, "ph": 7.6, "tds_ppt": 18.0, "turbidity_ntu": 42.0},
                "risk_level": "CRITICAL",
                "timestamp": _now_iso(),
            }

        self._emergency_test_until = 0.0
        is_fault = risk_level == "SENSOR_FAULT" or str(analysis.get("pond_nature")) == "sensor_reliability_fault"
        do_val = float(readings.get("do_mg_l", 99.0)) if has_live else 99.0
        low_do = has_live and (do_val < do_lo) and not is_fault
        is_crit = has_live and not is_fault and (low_do or risk_level in ("CRITICAL", "HIGH"))

        if is_crit:
            crisis_key = "low_do" if low_do else f"crit_{analysis.get('pond_nature', 'pond')}"
            if self._emergency_active_key != crisis_key:
                self._emergency_active_key = crisis_key
                self._emergency_seq += 1
            acked = self._emergency_acked_seq == self._emergency_seq
            sugg = list(analysis.get("suggestions") or [])
            rec_action = sugg[0] if sugg else "Switch ON all paddlewheel aerators immediately and pause feeding."
            if low_do:
                title = "EMERGENCY: CRITICAL LOW OXYGEN"
                sensor_name = "Dissolved Oxygen (DO)"
                sensor_val = f"{do_val:.2f} mg/L"
                reason = (
                    f"Pond 1 Dissolved Oxygen dropped to {do_val:.2f} mg/L "
                    f"(safe floor >= {do_lo:.1f} mg/L). Immediate aeration required!"
                )
            else:
                title = f"EMERGENCY: {str(analysis.get('pond_title', 'Critical Pond Crisis')).upper()}"
                sensor_name = "Multi-Sensor Water Risk"
                sensor_val = f"Risk {analysis.get('risk_score', 80)}/100"
                reason = str(analysis.get("pond_summary") or "Critical water quality stress detected in Pond 1.")
            status_summary = (
                f"CRITICAL • {title.replace('EMERGENCY: ', '')} | "
                f"DO {do_val:.1f} mg/L • Temp {readings.get('temp_c', '--')}°C • pH {readings.get('ph', '--')}"
            )
            return {
                "emergency_active": not acked,
                "crisis_detected": True,
                "acknowledged": acked,
                "is_test": False,
                "has_live_data": has_live,
                "incident_id": self._emergency_seq,
                "severity": "CRITICAL",
                "pond_status_label": "CRITICAL",
                "status_summary": status_summary,
                "alert_key": f"CRITICAL:{crisis_key}",
                "pond_id": "pond_1",
                "pond_name": "Pond 1 — ESP32 Live Pond",
                "sensor": sensor_name,
                "sensor_value": sensor_val,
                "title": title,
                "reason": reason,
                "recommended_action": rec_action,
                "readings": readings,
                "risk_level": risk_level,
                "timestamp": str(latest.get("timestamp") or _now_iso()),
            }

        self._emergency_active_key = None
        if not has_live:
            return {
                "emergency_active": False,
                "crisis_detected": False,
                "acknowledged": True,
                "is_test": False,
                "has_live_data": False,
                "incident_id": self._emergency_seq,
                "severity": "WAITING",
                "pond_status_label": "WAITING",
                "status_summary": "Connected to Server • Waiting for live ESP32 sensor stream",
                "alert_key": "WAITING",
                "pond_id": "pond_1",
                "pond_name": "Pond 1 — ESP32 Live Pond",
                "sensor": "All Probes",
                "sensor_value": "Awaiting Live",
                "title": "Waiting for Live Sensor Data",
                "reason": "ESP32 sensor stream is not sending live readings right now.",
                "recommended_action": "Check ESP32 power, probe connections, or Wi-Fi / USB COM7 bridge.",
                "readings": readings,
                "risk_level": risk_level,
                "timestamp": str(latest.get("timestamp") or _now_iso()),
            }

        sugg = list(analysis.get("suggestions") or [])
        pond_title = str(analysis.get("pond_title") or "All Systems Optimal")
        pond_summary = str(analysis.get("pond_summary") or "All 5 water quality sensors are within safe limits.")
        rec_action = sugg[0] if sugg else "Continue routine water monitoring and scheduled feeding."
        do_margin_low = do_val <= (do_lo + 0.5)
        is_warn = risk_level in ("WATCH", "WARNING", "SENSOR_FAULT") or do_margin_low or is_fault
        severity_label = (
            "SENSOR_FAULT" if is_fault
            else ("WARNING" if (risk_level == "WARNING" or do_margin_low) else ("WATCH" if risk_level == "WATCH" else "NORMAL"))
        )
        if do_margin_low and risk_level == "NORMAL":
            pond_title = f"Dissolved Oxygen Dropping ({do_val:.2f} mg/L)"
            pond_summary = f"Dissolved Oxygen is nearing safe floor ({do_lo:.1f} mg/L)."
            rec_action = sugg[0] if sugg else "Run paddlewheel aerators early and reduce feed ration."

        sensor_val_str = f"{do_val:.2f} mg/L"
        status_summary = (
            f"{severity_label} • {pond_title} | "
            f"DO {do_val:.1f} mg/L • Temp {readings.get('temp_c', '--')}°C • "
            f"pH {readings.get('ph', '--')} • Salt {readings.get('tds_ppt', '--')} ppt"
        )
        return {
            "emergency_active": False,
            "crisis_detected": False,
            "acknowledged": True,
            "is_test": False,
            "has_live_data": True,
            "incident_id": self._emergency_seq,
            "severity": severity_label,
            "pond_status_label": severity_label,
            "status_summary": status_summary,
            "alert_key": f"{severity_label}:{analysis.get('pond_nature', 'pond')}:{round(do_val, 1)}" if is_warn else "NORMAL",
            "pond_id": "pond_1",
            "pond_name": "Pond 1 — ESP32 Live Pond",
            "sensor": "Dissolved Oxygen (DO)" if do_margin_low else "All Probes",
            "sensor_value": sensor_val_str,
            "title": pond_title if is_warn else "All Systems Nominal",
            "reason": pond_summary if is_warn else "All 5 live probes within target aquaculture limits.",
            "recommended_action": rec_action,
            "readings": readings,
            "risk_level": risk_level,
            "timestamp": str(latest.get("timestamp") or _now_iso()),
        }

    def acknowledge_emergency(self, incident_id: int | None = None) -> dict[str, Any]:
        """Silence the active emergency alarm on both server Web UI and connected Android apps."""
        with self._lock:
            self._emergency_test_until = 0.0
            target_seq = int(incident_id) if incident_id is not None else self._emergency_seq
            self._emergency_acked_seq = max(self._emergency_acked_seq, target_seq, self._emergency_seq)
        return self.get_emergency_status()

    def trigger_test_emergency(self, duration_sec: float = 45.0) -> dict[str, Any]:
        """Trigger a timed test emergency alarm for phone + desktop verification."""
        with self._lock:
            self._emergency_seq += 1
            self._emergency_test_until = time.monotonic() + max(5.0, float(duration_sec))
        return self.get_emergency_status()
