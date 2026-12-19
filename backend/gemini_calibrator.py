"""Gemini API & Species Calibration Manager for PONDPROOF AI.

Queries the Google Gemini API with the trained ML model's feature/baseline metadata
to fetch species-specific safe water-quality ranges, optimal targets, and alert
thresholds for any farmed aquatic creature, with offline fallback presets.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "pondproof.db"
MODELS_DIR = ROOT_DIR / "models"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

CHANNELS = ("do_mg_l", "temp_c", "ph", "tds_ppt", "turbidity_ntu")

# Physical sensor plausibility clamps so LLM responses stay within valid sensor bounds
PHYSICAL_CHANNEL_BOUNDS: dict[str, tuple[float, float]] = {
    "do_mg_l": (0.5, 14.0),
    "temp_c": (2.0, 42.0),
    "ph": (4.5, 10.5),
    "tds_ppt": (0.0, 45.0),
    "turbidity_ntu": (0.0, 350.0),
}

# Reference safe ranges that the bundled RandomForest / IsolationForest models were trained on
ML_BASELINE_SAFE_RANGES: dict[str, tuple[float, float]] = {
    "do_mg_l": (5.0, 9.5),
    "temp_c": (25.0, 32.0),
    "ph": (7.4, 8.6),
    "tds_ppt": (10.0, 28.0),
    "turbidity_ntu": (15.0, 70.0),
}

BUILTIN_SPECIES_PROFILES: dict[str, dict[str, Any]] = {
    "shrimp": {
        "species_id": "shrimp",
        "species_name": "Vannamei Royya (వన్నెమీ రొయ్య • Whiteleg Shrimp)",
        "water_type": "brackish",
        "ecosystem_label": "Brackish Vannamei Shrimp Pond",
        "safe_ranges": {
            "do_mg_l": [5.0, 9.5],
            "temp_c": [25.0, 32.0],
            "ph": [7.4, 8.6],
            "tds_ppt": [10.0, 28.0],
            "turbidity_ntu": [15.0, 70.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.8,
            "temp_c": 28.5,
            "ph": 8.0,
            "tds_ppt": 18.0,
            "turbidity_ntu": 36.0,
        },
        "recommended_thresholds": {
            "do_min": 5.0,
            "temp_max": 32.0,
            "turb_max": 70.0,
            "tds_max": 28.0,
        },
        "advisory_notes": (
            "Vannamei shrimp thrive in warm brackish water with buffered alkaline pH (7.4–8.6) "
            "and strong bottom oxygenation to prevent molt stress and anaerobic sludge."
        ),
    },
    "tiger_shrimp": {
        "species_id": "tiger_shrimp",
        "species_name": "Tiger Royya (టైగర్ రొయ్య • Black Tiger Shrimp)",
        "water_type": "brackish",
        "ecosystem_label": "Brackish Black Tiger Shrimp Pond",
        "safe_ranges": {
            "do_mg_l": [5.0, 9.5],
            "temp_c": [26.0, 32.0],
            "ph": [7.5, 8.5],
            "tds_ppt": [15.0, 30.0],
            "turbidity_ntu": [15.0, 65.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.8,
            "temp_c": 29.0,
            "ph": 8.0,
            "tds_ppt": 22.0,
            "turbidity_ntu": 34.0,
        },
        "recommended_thresholds": {
            "do_min": 5.0,
            "temp_max": 32.0,
            "turb_max": 65.0,
            "tds_max": 30.0,
        },
        "advisory_notes": (
            "Black Tiger shrimp (Pedda Royya) prefer stable higher brackish salinity (15–30 ppt) "
            "and clean pond bottoms with continuous aeration."
        ),
    },
    "tilapia": {
        "species_id": "tilapia",
        "species_name": "Jilebi Chepa (జిలేబి చేప • Nile Tilapia)",
        "water_type": "freshwater",
        "ecosystem_label": "Freshwater Tilapia (Jilebi Chepa) Pond",
        "safe_ranges": {
            "do_mg_l": [4.5, 9.0],
            "temp_c": [24.0, 32.0],
            "ph": [6.5, 8.5],
            "tds_ppt": [0.0, 5.0],
            "turbidity_ntu": [10.0, 60.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.2,
            "temp_c": 28.0,
            "ph": 7.4,
            "tds_ppt": 0.8,
            "turbidity_ntu": 30.0,
        },
        "recommended_thresholds": {
            "do_min": 4.5,
            "temp_max": 32.0,
            "turb_max": 60.0,
            "tds_max": 5.0,
        },
        "advisory_notes": (
            "Nile tilapia (Jilebi Chepa) prefer warm freshwater (0–5 ppt) and near-neutral pH (6.5–8.5); "
            "feed conversion drops sharply if DO falls below 4.5 mg/L."
        ),
    },
    "catfish": {
        "species_id": "catfish",
        "species_name": "Basa Chepa (బాసా చేప • Pangasius Catfish)",
        "water_type": "freshwater",
        "ecosystem_label": "Freshwater Pangasius (Basa Chepa) Pond",
        "safe_ranges": {
            "do_mg_l": [4.0, 8.5],
            "temp_c": [25.0, 31.0],
            "ph": [6.5, 8.2],
            "tds_ppt": [0.0, 3.0],
            "turbidity_ntu": [15.0, 80.0],
        },
        "optimal_targets": {
            "do_mg_l": 5.8,
            "temp_c": 28.0,
            "ph": 7.3,
            "tds_ppt": 0.5,
            "turbidity_ntu": 40.0,
        },
        "recommended_thresholds": {
            "do_min": 4.0,
            "temp_max": 31.0,
            "turb_max": 80.0,
            "tds_max": 3.0,
        },
        "advisory_notes": (
            "Pangasius (Basa Chepa) tolerate slightly higher turbidity, but require low salinity "
            "(< 3 ppt) and steady aeration during warm nights."
        ),
    },
    "carp": {
        "species_id": "carp",
        "species_name": "Rohu / Seelavati (రోహు / శీలావతి • Carp)",
        "water_type": "freshwater",
        "ecosystem_label": "Freshwater Rohu (Seelavati) Pond",
        "safe_ranges": {
            "do_mg_l": [5.0, 9.0],
            "temp_c": [20.0, 30.0],
            "ph": [6.8, 8.4],
            "tds_ppt": [0.0, 2.0],
            "turbidity_ntu": [15.0, 65.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.5,
            "temp_c": 26.0,
            "ph": 7.5,
            "tds_ppt": 0.4,
            "turbidity_ntu": 32.0,
        },
        "recommended_thresholds": {
            "do_min": 5.0,
            "temp_max": 30.0,
            "turb_max": 65.0,
            "tds_max": 2.0,
        },
        "advisory_notes": (
            "Rohu (Seelavati) thrive in moderately warm freshwater with balanced plankton turbidity (15–65 NTU) "
            "and near-neutral alkaline pH (6.8–8.4)."
        ),
    },
    "catla": {
        "species_id": "catla",
        "species_name": "Bochche / Catla (బొచ్చె / కట్ల • Major Carp)",
        "water_type": "freshwater",
        "ecosystem_label": "Freshwater Catla (Bochche) Pond",
        "safe_ranges": {
            "do_mg_l": [5.0, 9.0],
            "temp_c": [22.0, 30.0],
            "ph": [6.8, 8.4],
            "tds_ppt": [0.0, 2.0],
            "turbidity_ntu": [15.0, 65.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.6,
            "temp_c": 26.5,
            "ph": 7.5,
            "tds_ppt": 0.4,
            "turbidity_ntu": 34.0,
        },
        "recommended_thresholds": {
            "do_min": 5.0,
            "temp_max": 30.0,
            "turb_max": 65.0,
            "tds_max": 2.0,
        },
        "advisory_notes": (
            "Catla (Bochche) are surface-feeding Indian major carp requiring good oxygen (> 5.0 mg/L) "
            "and healthy zooplankton turbidity in freshwater."
        ),
    },
    "murrel": {
        "species_id": "murrel",
        "species_name": "Korrameenu (కొర్రమీను • Snakehead Murrel)",
        "water_type": "freshwater",
        "ecosystem_label": "Freshwater Korrameenu (Murrel) Pond",
        "safe_ranges": {
            "do_mg_l": [4.0, 8.5],
            "temp_c": [24.0, 32.0],
            "ph": [6.5, 8.2],
            "tds_ppt": [0.0, 2.0],
            "turbidity_ntu": [15.0, 70.0],
        },
        "optimal_targets": {
            "do_mg_l": 5.8,
            "temp_c": 28.0,
            "ph": 7.3,
            "tds_ppt": 0.4,
            "turbidity_ntu": 35.0,
        },
        "recommended_thresholds": {
            "do_min": 4.0,
            "temp_max": 32.0,
            "turb_max": 70.0,
            "tds_max": 2.0,
        },
        "advisory_notes": (
            "Korrameenu (Murrel) are hardy air-breathing freshwater fish, yet clean water and DO above "
            "4.0 mg/L keep feed intake and survival high in dense ponds."
        ),
    },
    "seabass": {
        "species_id": "seabass",
        "species_name": "Pandugappa (పండుగప్ప • Asian Seabass)",
        "water_type": "marine",
        "ecosystem_label": "Brackish / Marine Pandugappa Pond",
        "safe_ranges": {
            "do_mg_l": [5.0, 9.0],
            "temp_c": [26.0, 31.5],
            "ph": [7.5, 8.5],
            "tds_ppt": [15.0, 34.0],
            "turbidity_ntu": [10.0, 50.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.6,
            "temp_c": 28.5,
            "ph": 8.0,
            "tds_ppt": 26.0,
            "turbidity_ntu": 24.0,
        },
        "recommended_thresholds": {
            "do_min": 5.0,
            "temp_max": 31.5,
            "turb_max": 50.0,
            "tds_max": 34.0,
        },
        "advisory_notes": (
            "Pandugappa (Asian Seabass) grow best in clean brackish-to-marine water (15–34 ppt) with "
            "stable alkaline pH and strong dissolved oxygen above 5.0 mg/L."
        ),
    },
    "mud_crab": {
        "species_id": "mud_crab",
        "species_name": "Nalla Peeta (నల్ల పీత • Mud Crab)",
        "water_type": "brackish",
        "ecosystem_label": "Brackish Mud Crab (Peeta) Pond",
        "safe_ranges": {
            "do_mg_l": [4.5, 9.0],
            "temp_c": [24.0, 32.0],
            "ph": [7.5, 8.5],
            "tds_ppt": [12.0, 30.0],
            "turbidity_ntu": [15.0, 65.0],
        },
        "optimal_targets": {
            "do_mg_l": 6.5,
            "temp_c": 28.0,
            "ph": 8.0,
            "tds_ppt": 20.0,
            "turbidity_ntu": 35.0,
        },
        "recommended_thresholds": {
            "do_min": 4.5,
            "temp_max": 32.0,
            "turb_max": 65.0,
            "tds_max": 30.0,
        },
        "advisory_notes": (
            "Mud crabs (Nalla Peeta) require steady brackish salinity (12–30 ppt), buffered pH, "
            "and good bottom aeration during molting."
        ),
    },
    "trout": {
        "species_id": "trout",
        "species_name": "Rainbow Trout (రెయిన్‌బో ట్రౌట్ • Coldwater)",
        "water_type": "freshwater",
        "ecosystem_label": "Coldwater Trout Raceway / Pond",
        "safe_ranges": {
            "do_mg_l": [6.5, 11.5],
            "temp_c": [10.0, 16.0],
            "ph": [6.5, 8.0],
            "tds_ppt": [0.0, 1.5],
            "turbidity_ntu": [2.0, 25.0],
        },
        "optimal_targets": {
            "do_mg_l": 9.0,
            "temp_c": 13.0,
            "ph": 7.3,
            "tds_ppt": 0.3,
            "turbidity_ntu": 8.0,
        },
        "recommended_thresholds": {
            "do_min": 6.5,
            "temp_max": 16.0,
            "turb_max": 25.0,
            "tds_max": 1.5,
        },
        "advisory_notes": (
            "Rainbow trout are coldwater salmonids requiring cool (10–16 °C), clear (< 25 NTU), "
            "highly oxygenated (> 6.5 mg/L) freshwater at all times."
        ),
    },
    "koi": {
        "species_id": "koi",
        "species_name": "Koi Chepa (కోయి చేప • Ornamental Carp)",
        "water_type": "freshwater",
        "ecosystem_label": "Clearwater Koi Pond",
        "safe_ranges": {
            "do_mg_l": [6.0, 9.5],
            "temp_c": [15.0, 26.0],
            "ph": [7.0, 8.2],
            "tds_ppt": [0.0, 1.5],
            "turbidity_ntu": [2.0, 25.0],
        },
        "optimal_targets": {
            "do_mg_l": 7.6,
            "temp_c": 21.0,
            "ph": 7.5,
            "tds_ppt": 0.3,
            "turbidity_ntu": 8.0,
        },
        "recommended_thresholds": {
            "do_min": 6.0,
            "temp_max": 26.0,
            "turb_max": 25.0,
            "tds_max": 1.5,
        },
        "advisory_notes": (
            "Koi require crystal-clear, well-filtered freshwater (< 25 NTU), cool-to-temperate "
            "temperatures (15–26 °C), and high dissolved oxygen."
        ),
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return cleaned or "custom_species"


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def _sanitize_profile(raw: dict[str, Any], fallback: dict[str, Any], species_id: str, species_name: str) -> dict[str, Any]:
    """Validate and clamp Gemini or user-supplied calibration profile to physical bounds."""
    water_type = str(raw.get("water_type") or fallback.get("water_type") or "freshwater").strip().lower()
    if water_type not in ("freshwater", "brackish", "marine"):
        water_type = fallback.get("water_type", "freshwater")

    raw_ranges = raw.get("safe_ranges") if isinstance(raw.get("safe_ranges"), dict) else {}
    fb_ranges = fallback["safe_ranges"]
    safe_ranges: dict[str, list[float]] = {}
    for ch in CHANNELS:
        p_lo, p_hi = PHYSICAL_CHANNEL_BOUNDS[ch]
        pair = raw_ranges.get(ch)
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            try:
                lo = _clamp(float(pair[0]), p_lo, p_hi)
                hi = _clamp(float(pair[1]), p_lo, p_hi)
                if hi <= lo:
                    lo, hi = fb_ranges[ch]
                # Ensure minimum meaningful span so ML scaling never divides by tiny intervals
                min_span = 0.5 if ch == "ph" else 1.0
                if hi - lo < min_span:
                    hi = _clamp(lo + min_span, p_lo, p_hi)
                safe_ranges[ch] = [round(lo, 2), round(hi, 2)]
                continue
            except (TypeError, ValueError):
                pass
        safe_ranges[ch] = [round(float(fb_ranges[ch][0]), 2), round(float(fb_ranges[ch][1]), 2)]

    raw_targets = raw.get("optimal_targets") if isinstance(raw.get("optimal_targets"), dict) else {}
    optimal_targets: dict[str, float] = {}
    for ch in CHANNELS:
        lo, hi = safe_ranges[ch]
        default_mid = round((lo + hi) / 2.0, 2)
        try:
            val = float(raw_targets.get(ch, default_mid))
            optimal_targets[ch] = round(_clamp(val, lo, hi), 2)
        except (TypeError, ValueError):
            optimal_targets[ch] = default_mid

    raw_thresh = raw.get("recommended_thresholds") if isinstance(raw.get("recommended_thresholds"), dict) else {}
    recommended_thresholds = {
        "do_min": round(_clamp(float(raw_thresh.get("do_min", safe_ranges["do_mg_l"][0])), *PHYSICAL_CHANNEL_BOUNDS["do_mg_l"]), 2),
        "temp_max": round(_clamp(float(raw_thresh.get("temp_max", safe_ranges["temp_c"][1])), *PHYSICAL_CHANNEL_BOUNDS["temp_c"]), 2),
        "turb_max": round(_clamp(float(raw_thresh.get("turb_max", safe_ranges["turbidity_ntu"][1])), *PHYSICAL_CHANNEL_BOUNDS["turbidity_ntu"]), 2),
        "tds_max": round(_clamp(float(raw_thresh.get("tds_max", safe_ranges["tds_ppt"][1])), *PHYSICAL_CHANNEL_BOUNDS["tds_ppt"]), 2),
    }

    resolved_name = str(raw.get("species_name") or species_name).strip() or species_name
    ecosystem_label = str(raw.get("ecosystem_label") or f"{water_type.title()} {resolved_name} Pond").strip()
    advisory_notes = str(raw.get("advisory_notes") or fallback.get("advisory_notes") or "").strip()

    return {
        "species_id": species_id,
        "species_name": resolved_name,
        "water_type": water_type,
        "ecosystem_label": ecosystem_label,
        "safe_ranges": safe_ranges,
        "optimal_targets": optimal_targets,
        "recommended_thresholds": recommended_thresholds,
        "advisory_notes": advisory_notes,
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Gemini response did not contain a valid JSON object.")


class SpeciesCalibrationManager:
    """Manages active aquatic creature selection, Gemini API calibration, and SQLite persistence."""

    def __init__(self, db_path: Path = DB_PATH, models_dir: Path = MODELS_DIR) -> None:
        self.db_path = db_path
        self.models_dir = models_dir
        self._lock = threading.Lock()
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
        default = BUILTIN_SPECIES_PROFILES["shrimp"]
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS species_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    species_id TEXT NOT NULL,
                    species_name TEXT NOT NULL,
                    custom_species TEXT NOT NULL DEFAULT '',
                    water_type TEXT NOT NULL,
                    ecosystem_label TEXT NOT NULL,
                    gemini_api_key TEXT NOT NULL DEFAULT '',
                    gemini_model TEXT NOT NULL DEFAULT 'gemini-3.5-flash-lite',
                    calibration_source TEXT NOT NULL DEFAULT 'builtin_profile',
                    calibration_error TEXT NOT NULL DEFAULT '',
                    advisory_notes TEXT NOT NULL DEFAULT '',
                    last_prompt_summary TEXT NOT NULL DEFAULT '',
                    safe_ranges_json TEXT NOT NULL,
                    optimal_targets_json TEXT NOT NULL,
                    recommended_thresholds_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            existing = conn.execute("SELECT id FROM species_config WHERE id = 1").fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO species_config (
                        id, species_id, species_name, custom_species, water_type, ecosystem_label,
                        gemini_api_key, gemini_model, calibration_source, calibration_error,
                        advisory_notes, last_prompt_summary, safe_ranges_json,
                        optimal_targets_json, recommended_thresholds_json, updated_at
                    ) VALUES (1, ?, ?, '', ?, ?, ?, ?, 'builtin_profile', '', ?, '', ?, ?, ?, ?)
                    """,
                    (
                        default["species_id"],
                        default["species_name"],
                        default["water_type"],
                        default["ecosystem_label"],
                        os.environ.get("GEMINI_API_KEY", ""),
                        DEFAULT_GEMINI_MODEL,
                        default["advisory_notes"],
                        json.dumps(default["safe_ranges"]),
                        json.dumps(default["optimal_targets"]),
                        json.dumps(default["recommended_thresholds"]),
                        _now_iso(),
                    ),
                )
            conn.commit()

    def _load_model_context(self) -> dict[str, Any]:
        meta_path = self.models_dir / "model_metadata.json"
        if not meta_path.exists():
            return {
                "model_type": "RandomForestClassifier + IsolationForest",
                "classes": [],
                "engineered_features": [],
                "baseline_shrimp_safe_ranges": ML_BASELINE_SAFE_RANGES,
            }
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return {
            "model_type": meta.get("model_type"),
            "dataset_rows": meta.get("dataset_rows"),
            "classes": meta.get("classes", []),
            "raw_inputs": meta.get("raw_inputs", []),
            "engineered_features": meta.get("engineered_features", []),
            "classifier_metrics": meta.get("classifier_metrics", {}),
            "baseline_shrimp_safe_ranges": ML_BASELINE_SAFE_RANGES,
        }

    def get_config(self, mask_key: bool = True) -> dict[str, Any]:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT * FROM species_config WHERE id = 1").fetchone()

        stored_key = str(row["gemini_api_key"] or "")
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        effective_key = stored_key or env_key
        masked = ""
        if effective_key:
            masked = f"{effective_key[:6]}...{effective_key[-4:]}" if len(effective_key) > 12 else "****"

        return {
            "species_id": str(row["species_id"]),
            "species_name": str(row["species_name"]),
            "custom_species": str(row["custom_species"] or ""),
            "water_type": str(row["water_type"]),
            "ecosystem_label": str(row["ecosystem_label"]),
            "has_api_key": bool(effective_key),
            "api_key_source": "settings" if stored_key else ("env" if env_key else "none"),
            "gemini_api_key_masked": masked if mask_key else effective_key,
            "gemini_model": str(row["gemini_model"] or DEFAULT_GEMINI_MODEL),
            "calibration_source": str(row["calibration_source"]),
            "calibration_error": str(row["calibration_error"] or ""),
            "advisory_notes": str(row["advisory_notes"] or ""),
            "last_prompt_summary": str(row["last_prompt_summary"] or ""),
            "safe_ranges": json.loads(row["safe_ranges_json"]),
            "optimal_targets": json.loads(row["optimal_targets_json"]),
            "recommended_thresholds": json.loads(row["recommended_thresholds_json"]),
            "updated_at": str(row["updated_at"]),
            "ml_baseline_safe_ranges": ML_BASELINE_SAFE_RANGES,
        }

    @staticmethod
    def list_presets() -> list[dict[str, Any]]:
        return [
            {
                "species_id": p["species_id"],
                "species_name": p["species_name"],
                "water_type": p["water_type"],
                "ecosystem_label": p["ecosystem_label"],
                "safe_ranges": p["safe_ranges"],
            }
            for p in BUILTIN_SPECIES_PROFILES.values()
        ]

    def _build_gemini_prompt(self, target_species: str, ml_context: dict[str, Any]) -> str:
        return (
            "You are an aquaculture water-quality calibration engine for PONDPROOF AI.\n"
            f"Target farmed aquatic creature: {target_species}\n\n"
            "Our local Machine Learning pipeline uses:\n"
            f"- Model: {ml_context.get('model_type')}\n"
            f"- Raw inputs: {json.dumps(ml_context.get('raw_inputs'))}\n"
            f"- Engineered features: {json.dumps(ml_context.get('engineered_features'))}\n"
            f"- Pond nature classes: {json.dumps(ml_context.get('classes'))}\n"
            f"- ML baseline shrimp safe ranges used to train the model: {json.dumps(ml_context.get('baseline_shrimp_safe_ranges'))}\n\n"
            "Because our ML classifier and anomaly detector were trained on the shrimp baseline above, "
            "provide exact species-calibrated safe ranges for the target aquatic creature so PONDPROOF AI can "
            "map incoming sensor values from this creature's safe range onto the ML reference space and calibrate "
            "all LEDs, alerts, risk scoring, and Digital Twin targets.\n\n"
            "Return ONLY a JSON object with this exact schema:\n"
            "{\n"
            '  "species_name": "Canonical common name",\n'
            '  "water_type": "freshwater" | "brackish" | "marine",\n'
            '  "ecosystem_label": "Short pond habitat label",\n'
            '  "safe_ranges": {\n'
            '    "do_mg_l": [min_float, max_float],\n'
            '    "temp_c": [min_float, max_float],\n'
            '    "ph": [min_float, max_float],\n'
            '    "tds_ppt": [min_float, max_float],\n'
            '    "turbidity_ntu": [min_float, max_float]\n'
            "  },\n"
            '  "optimal_targets": {\n'
            '    "do_mg_l": float,\n'
            '    "temp_c": float,\n'
            '    "ph": float,\n'
            '    "tds_ppt": float,\n'
            '    "turbidity_ntu": float\n'
            "  },\n"
            '  "recommended_thresholds": {\n'
            '    "do_min": float,\n'
            '    "temp_max": float,\n'
            '    "turb_max": float,\n'
            '    "tds_max": float\n'
            "  },\n"
            '  "advisory_notes": "1-2 sentence practical aquaculture guidance for this creature."\n'
            "}"
        )

    def _query_gemini_parts(
        self, parts: list[dict[str, Any]], api_key: str, model_name: str, timeout: float = 25.0
    ) -> dict[str, Any]:
        clean_model = re.sub(r"[^a-zA-Z0-9._-]", "", model_name or DEFAULT_GEMINI_MODEL) or DEFAULT_GEMINI_MODEL
        url = f"{GEMINI_API_BASE}/{clean_model}:generateContent"
        body = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, params={"key": api_key}, json=body)

        data = resp.json() if resp.content else {}
        if not (200 <= resp.status_code < 300):
            err_msg = (data.get("error") or {}).get("message") or f"Gemini API HTTP {resp.status_code}"
            raise RuntimeError(err_msg)

        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini API returned no candidates.")
        out_parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text = "".join(str(p.get("text") or "") for p in out_parts)
        if not text.strip():
            raise RuntimeError("Gemini API returned an empty response.")
        return _extract_json_object(text)

    def _query_gemini(self, prompt: str, api_key: str, model_name: str) -> dict[str, Any]:
        return self._query_gemini_parts([{"text": prompt}], api_key, model_name)

    def _query_gemini_with_fallback(
        self, prompt: str, api_key: str, primary_model: str
    ) -> tuple[dict[str, Any], str]:
        candidates: list[str] = []
        for m in (primary_model, DEFAULT_GEMINI_MODEL, "gemini-flash-lite-latest", "gemini-3.5-flash"):
            clean = re.sub(r"[^a-zA-Z0-9._-]", "", str(m or ""))
            if clean and clean not in candidates:
                candidates.append(clean)

        last_exc: Exception | None = None
        for idx, model_name in enumerate(candidates):
            try:
                return self._query_gemini(prompt, api_key, model_name), model_name
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                is_transient_or_retired = any(
                    tok in msg
                    for tok in ("high demand", "503", "429", "unavailable", "no longer available", "overloaded")
                )
                if not is_transient_or_retired or idx == len(candidates) - 1:
                    raise
        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _parse_image_data_uri(image_base64: str) -> tuple[str, str]:
        text = str(image_base64 or "").strip()
        if not text:
            raise ValueError("No fish image provided.")
        mime_type = "image/jpeg"
        b64_data = text
        if text.startswith("data:") and "," in text:
            header, b64_data = text.split(",", 1)
            m = re.match(r"data:([^;]+);base64", header, flags=re.IGNORECASE)
            if m:
                mime_type = m.group(1).strip().lower()
                if mime_type == "image/jpg":
                    mime_type = "image/jpeg"
        b64_clean = re.sub(r"\s+", "", b64_data)
        if not b64_clean:
            raise ValueError("Empty image data.")
        return mime_type, b64_clean

    def diagnose_fish_image(
        self,
        image_base64: str,
        pond_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send uploaded fish photo directly to Gemini Vision to identify species & disease."""
        cfg = self.get_config(mask_key=False)
        api_key = cfg["gemini_api_key_masked"] if cfg["has_api_key"] else ""
        if not api_key:
            raise RuntimeError("Cloud AI API key missing in Settings; showing local scan.")

        mime_type, b64_clean = self._parse_image_data_uri(image_base64)
        latest = (pond_state or {}).get("latest") or {}
        readings = latest.get("readings") or {}
        water_ctx = ""
        if readings:
            water_ctx = (
                f"Live pond water context: DO={readings.get('do_mg_l')} mg/L, "
                f"Temp={readings.get('temp_c')} C, pH={readings.get('ph')}, "
                f"Salinity/TDS={readings.get('tds_ppt')} ppt, "
                f"Turbidity={readings.get('turbidity_ntu')} NTU.\n"
            )

        prompt_header = "Tell me the species and disease of the fish so we can get accurate results."
        prompt = (
            f"{prompt_header}\n\n"
            "Inspect the uploaded fish photo directly (scales, coloration, fins, gills, ulcers, patches, or fungal growth).\n"
            f"{water_ctx}"
            "Return ONLY a JSON object with this exact schema:\n"
            "{\n"
            '  "species": "Identified fish/aquatic species name (common name and scientific name if visible)",\n'
            '  "disease": "Identified disease or condition (or Healthy / No Visible Disease if normal)",\n'
            '  "disease_category": "healthy_tissue" | "eus_ulcer_lesion" | "columnaris_white_patch" | "saprolegnia_fungal" | "gill_hypoxia_necrosis" | "fin_rot_erosion" | "other_disease",\n'
            '  "severity": "LOW" | "MODERATE" | "HIGH" | "CRITICAL",\n'
            '  "visual_disease_score": 0,\n'
            '  "confidence_pct": 85,\n'
            '  "reply": "Direct 1-2 sentence clinical answer starting with \'Pond Doctor confirms\' or \'Pond Doctor says\' naming the species and disease (never mention Gemini or model names).",\n'
            '  "observations": "1-2 sentence visual observation of physical signs in the image.",\n'
            '  "treatments": ["Practical step 1", "Practical step 2", "Practical step 3"]\n'
            "}"
        )

        parts: list[dict[str, Any]] = [
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type, "data": b64_clean}},
        ]

        candidates: list[str] = []
        primary_model = str(cfg.get("gemini_model") or DEFAULT_GEMINI_MODEL)
        for m in (primary_model, DEFAULT_GEMINI_MODEL, "gemini-2.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash"):
            clean = re.sub(r"[^a-zA-Z0-9._-]", "", str(m or ""))
            if clean and clean not in candidates:
                candidates.append(clean)

        last_exc: Exception | None = None
        raw: dict[str, Any] | None = None
        used_model = candidates[0]
        for idx, model_name in enumerate(candidates):
            try:
                raw = self._query_gemini_parts(parts, api_key, model_name, timeout=30.0)
                used_model = model_name
                break
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                can_retry = any(
                    tok in msg
                    for tok in (
                        "high demand", "503", "429", "unavailable", "no longer available",
                        "overloaded", "not found", "404", "not supported", "invalid model",
                    )
                )
                if not can_retry or idx == len(candidates) - 1:
                    raise
        if raw is None:
            assert last_exc is not None
            raise last_exc

        species = str(raw.get("species") or "").strip() or "Unidentified Fish Species"
        disease = str(raw.get("disease") or "").strip() or "Healthy / No Visible Disease"
        disease_category = str(raw.get("disease_category") or "other_disease").strip().lower()
        sev = str(raw.get("severity") or "MODERATE").strip().upper()
        if sev not in ("LOW", "MODERATE", "HIGH", "CRITICAL"):
            sev = "LOW" if disease_category == "healthy_tissue" else "MODERATE"

        try:
            vis_score = float(raw.get("visual_disease_score"))
        except (TypeError, ValueError):
            vis_score = 12.0 if sev == "LOW" else 42.0 if sev == "MODERATE" else 70.0 if sev == "HIGH" else 88.0
        vis_score = round(min(99.0, max(2.0, vis_score)), 1)

        try:
            conf_pct = round(min(100.0, max(1.0, float(raw.get("confidence_pct", 85.0)))), 1)
        except (TypeError, ValueError):
            conf_pct = 85.0

        reply = str(raw.get("reply") or "").strip() or f"Pond Doctor confirms {species}. Disease: {disease}."
        observations = str(raw.get("observations") or "").strip()
        raw_treatments = raw.get("treatments") if isinstance(raw.get("treatments"), list) else []
        treatments = [str(t).strip() for t in raw_treatments if str(t).strip()][:5]

        return {
            "used": True,
            "model": used_model,
            "prompt": prompt_header,
            "species": species,
            "disease": disease,
            "disease_category": disease_category,
            "severity": sev,
            "visual_disease_score": vis_score,
            "confidence_pct": conf_pct,
            "reply": reply,
            "observations": observations,
            "treatments": treatments,
        }

    def generate_recommendations(
        self,
        snapshot: dict[str, Any],
        channel_meta: dict[str, dict[str, Any]],
        species_cfg: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Use Gemini API + ML diagnosis + live readings to generate accurate species-specific recommendations."""
        cfg = self.get_config(mask_key=False)
        api_key = cfg["gemini_api_key_masked"] if cfg["has_api_key"] else ""
        if not api_key:
            raise RuntimeError("No Gemini API key configured.")

        sp = species_cfg or cfg
        r = snapshot.get("readings") or {}
        mc = snapshot.get("manual_context") or {}
        an = snapshot.get("analysis") or {}
        safe_map = {ch: list(channel_meta[ch]["safe"]) for ch in CHANNELS if ch in channel_meta}

        prompt = (
            "You are PONDPROOF AI, an expert aquaculture biologist and water-quality advisor.\n"
            f"Farmed creature: {sp.get('species_name', 'Aquaculture Stock')} "
            f"(water_type={sp.get('water_type', 'brackish')}, habitat={sp.get('ecosystem_label', '')})\n"
            f"Calibrated safe ranges: {json.dumps(safe_map)}\n"
            f"Live sensor readings: {json.dumps(r)}\n"
            f"Pond context: light_lux={mc.get('light_lux')}, light_preset={mc.get('light_preset')}, "
            f"aerator_running={mc.get('aerator_running')}\n"
            f"Local ML Diagnosis: pond_nature={an.get('pond_nature')}, "
            f"ml_confidence_pct={an.get('ml_confidence_pct')}, risk_score={an.get('risk_score')}, "
            f"risk_level={an.get('risk_level')}, first_mover={an.get('first_mover')}\n"
            f"Evidence: {json.dumps(an.get('evidence', []))}\n\n"
            "Generate practical, scientifically accurate, quantitative recommendations tailored specifically "
            "to this creature and these exact sensor numbers. Mention concrete actions (aeration, feed %, "
            "partial water exchange, liming/alkalinity) only where warranted by the readings.\n"
            "Return ONLY a JSON object with this exact schema:\n"
            "{\n"
            '  "pond_summary": "1-2 sentence accurate diagnosis referencing the creature and key live values.",\n'
            '  "suggestions": [\n'
            '    "Most urgent concrete action (<= 22 words)",\n'
            '    "Second concrete action (<= 22 words)",\n'
            '    "Third concrete action (<= 22 words)"\n'
            "  ],\n"
            '  "card_insights": {\n'
            '    "aeration": "1-2 sentence advice for Dissolved O2 & aeration based on live DO/temp.",\n'
            '    "feeding": "1-2 sentence feeding ration advice based on turbidity, temp & creature.",\n'
            '    "salinity": "1-2 sentence salinity/TDS & water-exchange advice for this creature.",\n'
            '    "ph": "1-2 sentence pH & alkalinity buffering advice for this creature."\n'
            "  }\n"
            "}"
        )

        raw, model_used = self._query_gemini_with_fallback(
            prompt, api_key, str(cfg.get("gemini_model") or DEFAULT_GEMINI_MODEL)
        )
        summary = str(raw.get("pond_summary") or an.get("pond_summary") or "").strip()
        raw_sugs = raw.get("suggestions") if isinstance(raw.get("suggestions"), list) else []
        suggestions = [str(s).strip() for s in raw_sugs if str(s).strip()][:4]
        if not suggestions:
            suggestions = list(an.get("suggestions") or [])

        raw_cards = raw.get("card_insights") if isinstance(raw.get("card_insights"), dict) else {}
        card_insights = {
            k: str(raw_cards.get(k) or "").strip()
            for k in ("aeration", "feeding", "salinity", "ph")
            if str(raw_cards.get(k) or "").strip()
        }

        return {
            "pond_summary": summary,
            "suggestions": suggestions,
            "card_insights": card_insights,
            "gemini_model": model_used,
        }

    @staticmethod
    def _build_local_assistant_reply(
        question: str,
        state: dict[str, Any],
        lang: str = "en",
        pond_doctor_latest: dict[str, Any] | None = None,
    ) -> str:
        """Deterministic live-telemetry pond Q&A reply when Gemini API is offline or unconfigured."""
        q = str(question or "").lower()
        latest = state.get("latest") or {}
        sp_cfg = state.get("species_profile") or {}
        species = str(sp_cfg.get("species_name") or "aquaculture stock").split("(")[0].strip()

        if not latest.get("has_live_data") or not latest.get("readings"):
            waiting_replies = {
                "te": f"{species} చెరువు కోసం ఇంకా లైవ్ సెన్సార్ డేటా రాలేదు. దయచేసి ESP32 సెన్సార్ లేదా మొబైల్ లీవర్‌లను కనెక్ట్ చేయండి.",
                "hi": f"{species} तालाब के लिए अभी लाइव सेंसर डेटा नहीं मिला है। कृपया ESP32 सेंसर या मोबाइल कंट्रोल कनेक्ट करें।",
                "ta": f"{species} குளத்திற்கான நேரடி சென்சார் தரவு இன்னும் வரவில்லை. தயவுசெய்து ESP32 சென்சாரை இணைக்கவும்.",
                "kn": f"{species} ಕೆರೆಗಾಗಿ ನೇರ ಸೆನ್ಸಾರ್ ಡೇಟಾ ಇನ್ನೂ ಬಂದಿಲ್ಲ. ದಯವಿಟ್ಟು ESP32 ಸೆನ್ಸಾರ್ ಸಂಪರ್ಕಿಸಿ.",
                "ml": f"{species} കുളത്തിന്റെ ലൈവ് സെൻസർ ഡാറ്റ ഇതുവരെ ലഭിച്ചിട്ടില്ല. ദയവായി ESP32 ബന്ധിപ്പിക്കുക.",
                "bn": f"{species} পুকুরের লাইভ সেন্সর ডেটা এখনও আসেনি। অনুগ্রহ করে ESP32 সংযুক্ত করুন।",
            }
            return waiting_replies.get(
                lang,
                f"No live sensor readings have arrived yet for your {species} pond. Please connect the ESP32 rig or adjust the live sliders first.",
            )

        soft = latest.get("soft_sensing") or {}
        r = soft.get("effective_readings") or latest["readings"]
        an = latest.get("analysis") or {}
        tr = latest.get("trust") or {}
        r2 = state.get("r2_classifier") or {}
        safe_ranges = sp_cfg.get("safe_ranges") or {}

        do_v = float(r.get("do_mg_l", 0.0))
        temp_v = float(r.get("temp_c", 0.0))
        ph_v = float(r.get("ph", 0.0))
        tds_v = float(r.get("tds_ppt", 0.0))
        turb_v = float(r.get("turbidity_ntu", 0.0))
        risk = str(an.get("risk_level") or "NORMAL")
        sugs = an.get("suggestions") or []
        top_action = sugs[0] if sugs else "Continue normal aeration and scheduled monitoring."

        # Check specific parameter questions first
        def _range_str(ch: str, unit: str) -> str:
            bounds = safe_ranges.get(ch)
            if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
                return f"{float(bounds[0]):.1f} to {float(bounds[1]):.1f} {unit}"
            return "safe range"

        r2_class = str(r2.get("classification") or "")
        fault_flag = r2_class == "SENSOR FAULT" or tr.get("trust_status") in {"FAULTY", "DEGRADED"}
        if any(w in q for w in ("fault", "sensor", "broken", "probe", "trust", "wire", "సెన్సార్", "खराब")):
            if fault_flag:
                return (
                    f"Sensor check warning: {r2.get('subtype') or tr.get('trust_status')}. "
                    f"{r2.get('reason') or 'One probe is behaving anomalously while other sensors remain normal.'} "
                    f"Inspect the probe wiring and clean before acting on alarms."
                )
            return (
                f"All 5 pond sensors for {species} are healthy and trusted ({tr.get('trust_score', 98)}% confidence). "
                f"No stuck, drifting, or spiking faults are detected right now."
            )

        if any(w in q for w in ("oxygen", "o2", "air", "aerator", "breath", "ఆక్సిజన్", "ऑक्सीजन")):
            do_lo = float((safe_ranges.get("do_mg_l") or [5.0, 9.5])[0])
            status = "critically low" if do_v < do_lo else "safe"
            action = "Turn ON all paddlewheel aerators immediately and pause feeding." if do_v < do_lo else "Standard aeration is sufficient."
            return f"Dissolved oxygen in your {species} pond is {do_v:.1f} mg/L, which is {status} (target {_range_str('do_mg_l', 'mg/L')}). {action}"

        if "ph" in q or "acid" in q or "alkal" in q:
            bounds = safe_ranges.get("ph") or [7.4, 8.6]
            out = ph_v < float(bounds[0]) or ph_v > float(bounds[1])
            note = "Consider controlled agricultural lime buffering or water exchange." if out else "pH stability is healthy."
            return f"Current pH is {ph_v:.2f} (calibrated range {_range_str('ph', '')}). {note}"

        if any(w in q for w in ("temp", "hot", "heat", "cold", "warm", "ఉష్ణోగ్రత", "तापमान")):
            return f"Water temperature is {temp_v:.1f}°C (target {_range_str('temp_c', '°C')}). Higher water temperatures lower oxygen holding capacity, so watch dissolved oxygen at {do_v:.1f} mg/L."

        if any(w in q for w in ("salin", "salt", "tds", "fresh", "rain")):
            return f"Salinity is {tds_v:.1f} ppt for {species} (calibrated range {_range_str('tds_ppt', 'ppt')})."

        if any(w in q for w in ("turbid", "mud", "algae", "clear", "water")):
            return f"Water turbidity is {turb_v:.1f} NTU (calibrated range {_range_str('turbidity_ntu', 'NTU')}). {top_action}"

        if any(w in q for w in ("feed", "food", "eat", "ration", "మేత", "चारा")):
            if risk == "CRITICAL" or do_v < float((safe_ranges.get("do_mg_l") or [5.0, 9.5])[0]):
                return f"Do NOT feed right now: {species} pond risk is {risk} with dissolved oxygen at {do_v:.1f} mg/L. Wait until DO recovers above 5.0 mg/L."
            if risk == "ELEVATED":
                return f"Reduce feed ration by 25 to 30 percent right now while {an.get('pond_title', 'elevated stress')} stabilizes. Current DO is {do_v:.1f} mg/L."
            return f"Water quality is {risk} (DO {do_v:.1f} mg/L, temp {temp_v:.1f}°C), so normal feeding schedule is safe for your {species}."

        if any(w in q for w in ("doctor", "disease", "sick", "lesion", "fish")) and pond_doctor_latest:
            diag = pond_doctor_latest.get("diagnosis_label") or pond_doctor_latest.get("primary_diagnosis") or "Healthy"
            return f"Latest Pond Doctor visual check shows {diag} alongside live DO {do_v:.1f} mg/L and pH {ph_v:.1f}. {top_action}"

        # General summary ("How is my pond right now?") with native regional opening when requested
        if lang == "te":
            st = "సురక్షితంగా మరియు ఆరోగ్యంగా ఉంది" if risk == "NORMAL" else f"హెచ్చరిక ({risk}) స్థితిలో ఉంది"
            return (
                f"మీ {species} చెరువు ప్రస్తుతం {st}. ఆక్సిజన్ {do_v:.1f} mg/L, ఉష్ణోగ్రత {temp_v:.1f}°C, "
                f"pH {ph_v:.1f}, లవణీయత {tds_v:.1f} ppt గా ఉంది. సూచన: {top_action}"
            )
        if lang == "hi":
            st = "स्वस्थ और सुरक्षित है" if risk == "NORMAL" else f"चेतावनी ({risk}) स्थिति में है"
            return (
                f"आपका {species} तालाब अभी {st}। घुलित ऑक्सीजन {do_v:.1f} mg/L, तापमान {temp_v:.1f}°C, "
                f"और pH {ph_v:.1f} है। सलाह: {top_action}"
            )
        if lang == "ta":
            st = "நல்ல நிலையில் உள்ளது" if risk == "NORMAL" else f"கவனம் தேவை ({risk})"
            return (
                f"உங்கள் {species} குளம் இப்போது {st}. ஆக்ஸிஜன் {do_v:.1f} mg/L, வெப்பநிலை {temp_v:.1f}°C, "
                f"pH {ph_v:.1f} உள்ளது. பரிந்துரை: {top_action}"
            )
        if lang == "kn":
            st = "ಸುರಕ್ಷಿತ ಮತ್ತು ಆರೋಗ್ಯಕರವಾಗಿದೆ" if risk == "NORMAL" else f"ಎಚ್ಚರಿಕೆ ({risk}) ಸ್ಥಿತಿಯಲ್ಲಿದೆ"
            return (
                f"ನಿಮ್ಮ {species} ಕೆರೆ ಈಗ {st}. ಆಮ್ಲಜನಕ {do_v:.1f} mg/L, ಉಷ್ಣಾಂಶ {temp_v:.1f}°C, "
                f"pH {ph_v:.1f} ಇದೆ. ಸಲಹೆ: {top_action}"
            )

        verdict = "healthy and balanced" if risk == "NORMAL" else f"in {risk.lower()} condition ({an.get('pond_title', 'attention needed')})"
        fault_note = f" Sensor notice: {r2.get('subtype')}." if fault_flag and r2.get("subtype") else ""
        return (
            f"Your {species} pond is currently {verdict}. "
            f"Dissolved oxygen is {do_v:.1f} mg/L, temperature is {temp_v:.1f}°C, pH is {ph_v:.1f}, "
            f"salinity is {tds_v:.1f} ppt, and turbidity is {turb_v:.0f} NTU.{fault_note} "
            f"Recommended action: {top_action}"
        )

    def answer_pond_question(
        self,
        question: str,
        state: dict[str, Any],
        lang: str = "en",
        pond_doctor_latest: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Answer any voice/text question about live pond telemetry via Google Gemini + deterministic fallback."""
        clean_q = str(question or "").strip()
        if not clean_q:
            raise ValueError("Please ask a question about your pond.")
        if len(clean_q) > 400:
            clean_q = clean_q[:400].strip()

        clean_lang = str(lang or "en").strip().lower()
        bcp_map = {
            "en": "en-IN",
            "te": "te-IN",
            "hi": "hi-IN",
            "ta": "ta-IN",
            "kn": "kn-IN",
            "ml": "ml-IN",
            "bn": "bn-IN",
            "or": "or-IN",
        }
        if clean_lang not in bcp_map:
            clean_lang = "en"
        lang_names = {
            "en": "English",
            "te": "Telugu",
            "hi": "Hindi",
            "ta": "Tamil",
            "kn": "Kannada",
            "ml": "Malayalam",
            "bn": "Bengali",
            "or": "Odia",
        }

        latest = state.get("latest") or {}
        soft = latest.get("soft_sensing") or {}
        readings = soft.get("effective_readings") or latest.get("readings") or {}
        an = latest.get("analysis") or {}
        tr = latest.get("trust") or {}
        r2 = state.get("r2_classifier") or {}
        sp = state.get("species_profile") or {}
        species_name = str(sp.get("species_name") or "Aquaculture Pond").split("(")[0].strip()

        cfg = self.get_config(mask_key=False)
        api_key = cfg["gemini_api_key_masked"] if cfg["has_api_key"] else ""
        used_gemini = False
        model_used = "local-aquaculture-engine"
        answer = ""
        spoken_answer = ""

        if api_key:
            prompt = (
                "You are Google Gemini Pond Assistant inside the PONDPROOF AI Android & Web app.\n"
                "The aquaculture farmer just spoke to you asking a question about their pond.\n"
                f"User Question: {json.dumps(clean_q)}\n"
                f"Reply Language: {lang_names[clean_lang]} ({clean_lang})\n"
                f"Farmed Species: {species_name} (Safe Ranges: {json.dumps(sp.get('safe_ranges') or {})})\n"
                f"Has Live Sensor Data: {bool(latest.get('has_live_data'))}\n"
                f"Live Sensor Readings: {json.dumps(readings)}\n"
                f"ML Risk Analysis: risk_level={an.get('risk_level', 'WAITING')}, title={an.get('pond_title', '')}, suggestions={json.dumps(an.get('suggestions', []))}\n"
                f"R2 Sensor Trust & Faults: trust={tr.get('trust_status', 'UNKNOWN')}, classification={r2.get('classification', '')}, subtype={r2.get('subtype', '')}, reason={r2.get('reason', '')}\n"
                f"Latest Pond Doctor Scan: {json.dumps(pond_doctor_latest or {})}\n\n"
                "Answer directly like a helpful voice assistant in 2 to 3 crisp, natural sentences without markdown bullets or asterisks. "
                "Analyze the exact live sensor numbers above to answer the user's question and state clearly what to do next.\n"
                "Return ONLY JSON:\n"
                "{\n"
                '  "answer": "Clear display reply with numbers and action.",\n'
                '  "spoken_answer": "Clean spoken version without emojis or markdown symbols."\n'
                "}"
            )
            try:
                raw, used_m = self._query_gemini_with_fallback(
                    prompt, api_key, str(cfg.get("gemini_model") or DEFAULT_GEMINI_MODEL)
                )
                ans_txt = str(raw.get("answer") or "").strip()
                spk_txt = str(raw.get("spoken_answer") or ans_txt).strip()
                if ans_txt:
                    answer = ans_txt
                    spoken_answer = spk_txt
                    used_gemini = True
                    model_used = used_m
            except Exception:
                used_gemini = False

        if not answer:
            answer = self._build_local_assistant_reply(
                clean_q, state, lang=clean_lang, pond_doctor_latest=pond_doctor_latest
            )
            spoken_answer = answer

        return {
            "question": clean_q,
            "answer": answer,
            "spoken_answer": spoken_answer,
            "language": clean_lang,
            "speech_lang": bcp_map[clean_lang],
            "used_gemini": used_gemini,
            "gemini_model": model_used,
            "has_live_data": bool(latest.get("has_live_data") and readings),
            "risk_level": str(an.get("risk_level") or "WAITING"),
            "trust_status": str(tr.get("trust_status") or "WAITING"),
            "species_name": species_name,
            "readings": readings,
            "suggestions": list(an.get("suggestions") or [])[:3],
        }

    def calibrate_species(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Update farmed creature setting, call Gemini API when configured, and persist calibration."""
        current = self.get_config(mask_key=False)
        raw_species_id = str(payload.get("species_id") or current["species_id"]).strip().lower()
        custom_species = str(payload.get("custom_species", current["custom_species"]) or "").strip()

        if raw_species_id == "custom":
            if not custom_species:
                raise ValueError("Please enter a custom aquatic creature name.")
            species_id = f"custom_{_slugify(custom_species)}"
            species_name = custom_species
            fallback = BUILTIN_SPECIES_PROFILES["tilapia"]
        elif raw_species_id in BUILTIN_SPECIES_PROFILES:
            species_id = raw_species_id
            fallback = BUILTIN_SPECIES_PROFILES[species_id]
            species_name = fallback["species_name"]
            custom_species = ""
        else:
            # Handle previously persisted custom_* id or direct custom name
            species_id = raw_species_id
            species_name = custom_species or str(payload.get("species_name") or raw_species_id.replace("custom_", "").replace("_", " ").title())
            fallback = BUILTIN_SPECIES_PROFILES["tilapia"]

        raw_key = str(payload.get("gemini_api_key", "") or "").strip()
        if raw_key:
            stored_key_to_save = raw_key
        elif current["api_key_source"] == "settings":
            stored_key_to_save = current["gemini_api_key_masked"]
        else:
            stored_key_to_save = ""

        effective_key = raw_key or (current["gemini_api_key_masked"] if current["has_api_key"] else "") or os.environ.get("GEMINI_API_KEY", "").strip()
        gemini_model = str(payload.get("gemini_model") or current["gemini_model"] or DEFAULT_GEMINI_MODEL).strip()
        use_gemini = bool(payload.get("use_gemini", True))

        ml_context = self._load_model_context()
        prompt = self._build_gemini_prompt(species_name, ml_context)
        prompt_summary = (
            f"Pond Doctor calibrated '{species_name}' using ML model "
            f"({ml_context.get('model_type')}, {len(ml_context.get('classes', []))} pond classes)."
        )

        calibration_source = "builtin_profile"
        calibration_error = ""
        raw_profile: dict[str, Any] = fallback

        if use_gemini and effective_key:
            try:
                raw_profile, used_model = self._query_gemini_with_fallback(prompt, effective_key, gemini_model)
                gemini_model = used_model
                calibration_source = "gemini_api"
            except Exception as exc:
                calibration_error = str(exc)
                calibration_source = "builtin_fallback"
                raw_profile = fallback
        elif use_gemini and not effective_key:
            calibration_source = "builtin_profile"
            calibration_error = "Using built-in species calibration profile (add Cloud AI key in Settings for live calibration)."

        sanitized = _sanitize_profile(raw_profile, fallback, species_id, species_name)

        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE species_config
                    SET species_id = ?, species_name = ?, custom_species = ?, water_type = ?,
                        ecosystem_label = ?, gemini_api_key = ?, gemini_model = ?,
                        calibration_source = ?, calibration_error = ?, advisory_notes = ?,
                        last_prompt_summary = ?, safe_ranges_json = ?, optimal_targets_json = ?,
                        recommended_thresholds_json = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    (
                        sanitized["species_id"],
                        sanitized["species_name"],
                        custom_species,
                        sanitized["water_type"],
                        sanitized["ecosystem_label"],
                        stored_key_to_save,
                        gemini_model,
                        calibration_source,
                        calibration_error,
                        sanitized["advisory_notes"],
                        prompt_summary,
                        json.dumps(sanitized["safe_ranges"]),
                        json.dumps(sanitized["optimal_targets"]),
                        json.dumps(sanitized["recommended_thresholds"]),
                        _now_iso(),
                    ),
                )
                conn.commit()

        return self.get_config(mask_key=True)

    def update_thresholds(self, thresholds: dict[str, Any]) -> dict[str, Any]:
        """Update calibrated safe_ranges & recommended_thresholds from Settings form edits."""
        current = self.get_config(mask_key=False)
        safe_ranges = dict(current["safe_ranges"])
        rec = dict(current["recommended_thresholds"])

        if "do_min" in thresholds:
            val = round(_clamp(float(thresholds["do_min"]), *PHYSICAL_CHANNEL_BOUNDS["do_mg_l"]), 2)
            rec["do_min"] = val
            hi = max(val + 0.5, float(safe_ranges["do_mg_l"][1]))
            safe_ranges["do_mg_l"] = [val, round(_clamp(hi, *PHYSICAL_CHANNEL_BOUNDS["do_mg_l"]), 2)]
        if "temp_max" in thresholds:
            val = round(_clamp(float(thresholds["temp_max"]), *PHYSICAL_CHANNEL_BOUNDS["temp_c"]), 2)
            rec["temp_max"] = val
            lo = min(val - 1.0, float(safe_ranges["temp_c"][0]))
            safe_ranges["temp_c"] = [round(_clamp(lo, *PHYSICAL_CHANNEL_BOUNDS["temp_c"]), 2), val]
        if "turb_max" in thresholds:
            val = round(_clamp(float(thresholds["turb_max"]), *PHYSICAL_CHANNEL_BOUNDS["turbidity_ntu"]), 2)
            rec["turb_max"] = val
            lo = min(val - 1.0, float(safe_ranges["turbidity_ntu"][0]))
            safe_ranges["turbidity_ntu"] = [round(_clamp(lo, *PHYSICAL_CHANNEL_BOUNDS["turbidity_ntu"]), 2), val]
        if "tds_max" in thresholds:
            val = round(_clamp(float(thresholds["tds_max"]), *PHYSICAL_CHANNEL_BOUNDS["tds_ppt"]), 2)
            rec["tds_max"] = val
            lo = min(val - 0.5, float(safe_ranges["tds_ppt"][0]))
            safe_ranges["tds_ppt"] = [round(_clamp(lo, *PHYSICAL_CHANNEL_BOUNDS["tds_ppt"]), 2), val]

        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE species_config
                    SET safe_ranges_json = ?, recommended_thresholds_json = ?, updated_at = ?
                    WHERE id = 1
                    """,
                    (json.dumps(safe_ranges), json.dumps(rec), _now_iso()),
                )
                conn.commit()
        return self.get_config(mask_key=True)
