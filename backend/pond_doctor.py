"""PONDPROOF AI — Pond Doctor (Spatial-Spectral Patch Tokenization & Water-Stress Fusion).

Decomposes mobile/uploaded fish photos into an 8x8 grid of 64 spatial-spectral patch
tokens, classifies every token via the trained RandomForest patch model, localizes
lesions/gill/fin pathology, and fuses findings with pond water-quality telemetry.
"""

from __future__ import annotations

import base64
import io
import json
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
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.train_pond_doctor import (
    IMG_SIZE,
    PATCH_CLASSES,
    PATCH_FEATURE_NAMES,
    PATCH_GRID_SIZE,
    extract_image_patch_tokens,
    train_and_save,
)

MODELS_DIR = ROOT_DIR / "models"
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "pondproof.db"

DISEASE_PROFILES: dict[str, dict[str, Any]] = {
    "healthy_tissue": {
        "label": "Healthy Fish Tissue",
        "short_name": "Healthy",
        "color_hex": "#16a34a",
        "water_triggers": [],
        "treatments": [
            "No visible lesions detected across spatial-spectral tokens.",
            "Continue routine feeding and maintain DO above species safe minimum.",
        ],
    },
    "eus_ulcer_lesion": {
        "label": "Red-Spot / Ulcerative Lesion (EUS Risk)",
        "short_name": "Ulcer / EUS",
        "color_hex": "#dc2626",
        "water_triggers": ["low_do", "low_ph", "high_turbidity", "temp_swing"],
        "treatments": [
            "Isolate heavily ulcerated fish and avoid stressful netting/handling.",
            "Check pond pH and apply agricultural lime (CaCO₃) if pH/alkalinity dropped after rain.",
            "Reduce feeding by 30–50% and verify dissolved oxygen stays above 5.0 mg/L.",
            "Consult a local aquaculture veterinarian before any antimicrobial bath.",
        ],
    },
    "columnaris_white_patch": {
        "label": "Columnaris / Pale Saddleback Patch",
        "short_name": "Columnaris",
        "color_hex": "#f59e0b",
        "water_triggers": ["high_temp", "low_do", "high_turbidity"],
        "treatments": [
            "Columnaris thrives in warm, low-oxygen, organic-rich water — boost aeration immediately.",
            "Perform a gentle 15–20% water exchange to reduce organic bacterial load.",
            "Cut feeding ration by 40% until water temperature & turbidity stabilize.",
        ],
    },
    "saprolegnia_fungal": {
        "label": "Saprolegnia Fungal Cotton Growth",
        "short_name": "Fungal",
        "color_hex": "#8b5cf6",
        "water_triggers": ["low_temp", "high_turbidity", "low_do"],
        "treatments": [
            "Remove dead/moribund fish immediately to stop fungal spore spread.",
            "Improve water circulation and remove decaying uneaten feed from the pond bottom.",
            "Verify salinity/mineral balance (mild salt bath only under specialist guidance for freshwater fish).",
        ],
    },
    "gill_hypoxia_necrosis": {
        "label": "Gill Discoloration / Hypoxia Stress",
        "short_name": "Gill Stress",
        "color_hex": "#b91c1c",
        "water_triggers": ["low_do", "high_ph", "high_turbidity"],
        "treatments": [
            "Run paddlewheel aerators at full capacity immediately — dark/pale gills signal oxygen/ammonia stress.",
            "Pause feeding for 12–24 hours and test un-ionized ammonia / nitrite.",
            "Perform partial bottom-drain or water exchange if pH exceeds safe ceiling.",
        ],
    },
    "fin_rot_erosion": {
        "label": "Fin Rot / Tail Margin Erosion",
        "short_name": "Fin Rot",
        "color_hex": "#ea580c",
        "water_triggers": ["high_turbidity", "low_do", "ph_stress"],
        "treatments": [
            "Improve pond hygiene: cut overfeeding and flush suspended organic solids.",
            "Maintain steady aeration and check stocking density to prevent nipping stress.",
        ],
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode_image(image_input: str | bytes) -> Image.Image:
    if isinstance(image_input, (bytes, bytearray)):
        raw = bytes(image_input)
    else:
        text = str(image_input or "").strip()
        if not text:
            raise ValueError("No fish image provided.")
        if text.startswith("data:") and "," in text:
            text = text.split(",", 1)[1]
        raw = base64.b64decode(text)
    img = Image.open(io.BytesIO(raw))
    img.load()
    return img.convert("RGB")


def generate_sample_specimen(specimen_type: str = "eus_ulcer_lesion") -> str:
    """Create a realistic 256x256 synthetic fish specimen PNG data URI for live testing."""
    rng = np.random.default_rng(101)
    arr = np.zeros((IMG_SIZE, IMG_SIZE, 3), dtype=np.float32)

    # Subtle greenish-teal pond water background
    yy, xx = np.mgrid[0:IMG_SIZE, 0:IMG_SIZE]
    arr[:, :, 0] = 32 + 6 * np.sin(xx * 0.04) + rng.normal(0, 2.5, (IMG_SIZE, IMG_SIZE))
    arr[:, :, 1] = 98 + 8 * np.sin(yy * 0.05) + rng.normal(0, 2.5, (IMG_SIZE, IMG_SIZE))
    arr[:, :, 2] = 88 + 6 * np.cos(xx * 0.03) + rng.normal(0, 2.5, (IMG_SIZE, IMG_SIZE))

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)

    # Fish body ellipse + tail fin + dorsal fin + gill + eye
    draw.polygon([(202, 128), (242, 86), (236, 128), (242, 170)], fill=(120, 128, 124))
    draw.polygon([(95, 76), (145, 56), (175, 84)], fill=(135, 142, 138))
    draw.ellipse([(42, 74), (212, 182)], fill=(166, 172, 166))
    draw.ellipse([(52, 92), (198, 168)], fill=(182, 186, 180))
    # Eye & gill arc
    draw.ellipse([(60, 108), (76, 124)], fill=(25, 28, 30))
    draw.ellipse([(64, 111), (69, 116)], fill=(235, 240, 242))
    draw.arc([(78, 92), (104, 164)], start=290, end=70, fill=(115, 118, 115), width=4)

    # Inject pathology pattern on the fish specimen
    if specimen_type == "eus_ulcer_lesion":
        draw.ellipse([(116, 106), (160, 148)], fill=(215, 165, 155))
        draw.ellipse([(124, 114), (152, 140)], fill=(198, 36, 38))
        draw.ellipse([(158, 136), (182, 158)], fill=(186, 42, 40))
    elif specimen_type == "columnaris_white_patch":
        draw.ellipse([(98, 90), (176, 142)], fill=(238, 228, 176))
        draw.ellipse([(110, 98), (166, 132)], fill=(248, 238, 186))
    elif specimen_type == "saprolegnia_fungal":
        for dx, dy in [(122, 112), (134, 120), (144, 110), (130, 130)]:
            draw.ellipse([(dx - 12, dy - 12), (dx + 12, dy + 12)], fill=(228, 232, 235))
        for i in range(18):
            x0 = 112 + (i * 5) % 42
            y0 = 102 + (i * 7) % 34
            draw.line([(x0, y0), (x0 + 10, y0 - 8)], fill=(246, 248, 250), width=2)
    elif specimen_type == "gill_hypoxia_necrosis":
        draw.pieslice([(74, 96), (108, 158)], start=280, end=80, fill=(88, 36, 34))
        draw.ellipse([(76, 106), (98, 146)], fill=(72, 30, 28))
    elif specimen_type == "fin_rot_erosion":
        for y_ray in range(88, 168, 7):
            draw.line([(204, 128), (242, y_ray)], fill=(58, 52, 48), width=3)
        draw.polygon([(226, 92), (246, 106), (228, 128), (245, 148), (226, 168)], fill=(35, 95, 86))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class PondDoctorAnalyzer:
    """Loads the trained patch-token model and performs cross-modal disease analysis."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._ensure_models()
        self._init_table()

    def _ensure_models(self) -> None:
        model_path = MODELS_DIR / "pond_doctor_model.joblib"
        meta_path = MODELS_DIR / "pond_doctor_metadata.json"
        if not model_path.exists() or not meta_path.exists():
            train_and_save()
        try:
            self.model = joblib.load(model_path)
        except (TypeError, ValueError, AttributeError, EOFError, FileNotFoundError, ModuleNotFoundError):
            train_and_save()
            self.model = joblib.load(model_path)
        if hasattr(self.model, "n_jobs"):
            self.model.n_jobs = 1
        self.metadata = json.loads(meta_path.read_text(encoding="utf-8"))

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
                CREATE TABLE IF NOT EXISTS pond_doctor_scans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    fish_species TEXT NOT NULL,
                    primary_diagnosis TEXT NOT NULL,
                    diagnosis_label TEXT NOT NULL,
                    visual_score REAL NOT NULL,
                    water_stress_score REAL NOT NULL,
                    fused_risk_score REAL NOT NULL,
                    fused_severity TEXT NOT NULL,
                    affected_tokens INTEGER NOT NULL,
                    subject_tokens INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def _assess_water_stress(
        pond_state: dict[str, Any] | None,
    ) -> tuple[float, list[str], dict[str, bool]]:
        """Extract 48h / latest water-stress signals for cross-modal fusion."""
        if not pond_state:
            return 10.0, ["No live water telemetry yet — using visual-only baseline."], {}

        latest = pond_state.get("latest") or {}
        if not latest.get("has_live_data") or not latest.get("readings"):
            return 10.0, ["Awaiting live pond readings for water-stress fusion."], {}

        # Use effective readings if Virtual Soft-Sensing healed any faulty channel
        soft = latest.get("soft_sensing") or {}
        readings = soft.get("effective_readings") or latest["readings"]
        meta = pond_state.get("channel_meta") or {}
        history = pond_state.get("history") or []

        do_lo = float((meta.get("do_mg_l") or {}).get("safe", [5.0, 9.5])[0])
        temp_lo, temp_hi = [float(x) for x in (meta.get("temp_c") or {}).get("safe", [25.0, 32.0])]
        ph_lo, ph_hi = [float(x) for x in (meta.get("ph") or {}).get("safe", [7.4, 8.6])]
        turb_hi = float((meta.get("turbidity_ntu") or {}).get("safe", [15.0, 70.0])[1])

        stress_flags: dict[str, bool] = {
            "low_do": readings["do_mg_l"] < do_lo,
            "high_temp": readings["temp_c"] > temp_hi,
            "low_temp": readings["temp_c"] < temp_lo,
            "low_ph": readings["ph"] < ph_lo,
            "high_ph": readings["ph"] > ph_hi,
            "ph_stress": readings["ph"] < ph_lo or readings["ph"] > ph_hi,
            "high_turbidity": readings["turbidity_ntu"] > turb_hi,
            "temp_swing": False,
        }
        if len(history) >= 3:
            temps = [float((h.get("readings") or {}).get("temp_c", readings["temp_c"])) for h in history[-20:]]
            if max(temps) - min(temps) >= 3.0:
                stress_flags["temp_swing"] = True

        # Also check recent historical stress events across rolling window
        hist_low_do_count = sum(
            1 for h in history[-24:] if float((h.get("readings") or {}).get("do_mg_l", do_lo)) < do_lo
        )
        an = latest.get("analysis") or {}
        base_risk = float(an.get("risk_score", 15.0))
        water_stress = min(100.0, max(5.0, base_risk * 0.8 + hist_low_do_count * 2.5))

        links: list[str] = []
        if stress_flags["low_do"]:
            links.append(
                f"Low DO ({readings['do_mg_l']:.1f} mg/L < {do_lo:.1f}) weakens fish immunity and predisposes gill necrosis."
            )
        if stress_flags["high_temp"]:
            links.append(
                f"High water temperature ({readings['temp_c']:.1f}°C > {temp_hi:.1f}°C) accelerates bacterial proliferation."
            )
        if stress_flags["low_temp"]:
            links.append(
                f"Cool water ({readings['temp_c']:.1f}°C < {temp_lo:.1f}°C) increases Saprolegnia fungal risk."
            )
        if stress_flags["ph_stress"]:
            links.append(
                f"pH ({readings['ph']:.2f}) outside {ph_lo:.1f}–{ph_hi:.1f} irritates skin mucus & increases ulcer entry."
            )
        if stress_flags["high_turbidity"]:
            links.append(
                f"High turbidity ({readings['turbidity_ntu']:.0f} NTU > {turb_hi:.0f}) signals organic load harboring pathogens."
            )
        if not links:
            links.append(
                f"Current water parameters (DO {readings['do_mg_l']:.1f} mg/L, Temp {readings['temp_c']:.1f}°C, pH {readings['ph']:.2f}) are supportive of recovery."
            )

        return round(water_stress, 1), links, stress_flags

    def analyze_image(
        self,
        image_input: str | bytes,
        pond_state: dict[str, Any] | None = None,
        fish_species: str = "",
        notes: str = "",
        persist: bool = True,
        gemini_result: dict[str, Any] | None = None,
        gemini_error: str = "",
    ) -> dict[str, Any]:
        img = _decode_image(image_input)
        X_tokens, coords = extract_image_patch_tokens(img)
        df_tokens = pd.DataFrame(X_tokens, columns=PATCH_FEATURE_NAMES)

        probs = self.model.predict_proba(df_tokens)
        classes = list(self.model.classes_)
        bg_idx = classes.index("background_water") if "background_water" in classes else -1
        healthy_idx = classes.index("healthy_tissue") if "healthy_tissue" in classes else -1

        token_results: list[dict[str, Any]] = []
        disease_counts: dict[str, list[float]] = {c: [] for c in PATCH_CLASSES if c not in ("healthy_tissue", "background_water")}
        subject_indices: list[int] = []

        for idx, coord in enumerate(coords):
            p_vec = probs[idx]
            top_i = int(np.argmax(p_vec))
            top_cls = classes[top_i]
            top_conf = float(p_vec[top_i])

            bg_prob = float(p_vec[bg_idx]) if bg_idx >= 0 else 0.0
            is_background = top_cls == "background_water" and bg_prob >= 0.42
            if not is_background:
                subject_indices.append(idx)

            # Check non-background pathology signal
            best_dis_cls = None
            best_dis_prob = 0.0
            for d_cls in disease_counts:
                if d_cls in classes:
                    dp = float(p_vec[classes.index(d_cls)])
                    if dp > best_dis_prob:
                        best_dis_prob = dp
                        best_dis_cls = d_cls

            is_lesion = (
                not is_background
                and best_dis_cls is not None
                and top_cls not in ("healthy_tissue", "background_water")
                and best_dis_prob >= 0.34
            )
            display_cls = best_dis_cls if is_lesion and best_dis_cls else top_cls
            if is_lesion and best_dis_cls:
                disease_counts[best_dis_cls].append(best_dis_prob)

            prof = DISEASE_PROFILES.get(display_cls)
            color_hex = prof["color_hex"] if prof else "#64748b"
            label = prof["short_name"] if prof else "Water/BG"

            token_results.append(
                {
                    "token_id": coord["token_id"],
                    "row": coord["row"],
                    "col": coord["col"],
                    "predicted_class": display_cls,
                    "label": label,
                    "confidence_pct": round((best_dis_prob if is_lesion else top_conf) * 100.0, 1),
                    "is_background": is_background,
                    "is_lesion": is_lesion,
                    "color_hex": color_hex,
                }
            )

        # Fallback if lighting made every token look background-like: inspect central 4x4 ROI
        if not subject_indices:
            subject_indices = [
                t["token_id"] for t in token_results if 2 <= t["row"] <= 5 and 2 <= t["col"] <= 5
            ]

        subject_count = max(1, len(subject_indices))
        total_lesion_tokens = sum(len(v) for v in disease_counts.values())

        # Determine dominant pathology across spatial-spectral tokens
        scored_diseases = [
            (d_cls, len(confs), float(np.mean(confs)))
            for d_cls, confs in disease_counts.items()
            if len(confs) > 0
        ]
        scored_diseases.sort(key=lambda item: (item[1] * item[2]), reverse=True)

        if scored_diseases and (scored_diseases[0][1] >= 2 or scored_diseases[0][2] >= 0.52):
            primary_diag, dom_count, dom_conf = scored_diseases[0]
            lesion_ratio = total_lesion_tokens / subject_count
            visual_score = min(99.0, round(32.0 + lesion_ratio * 95.0 + dom_conf * 28.0, 1))
        else:
            primary_diag = "healthy_tissue"
            dom_count = 0
            dom_conf = float(
                np.mean([probs[i][healthy_idx] for i in subject_indices]) if healthy_idx >= 0 else 0.85
            )
            visual_score = round(max(4.0, (1.0 - dom_conf) * 28.0), 1)

        water_stress_score, water_links, stress_flags = self._assess_water_stress(pond_state)
        prof = DISEASE_PROFILES[primary_diag]

        # Cross-modal fusion boost when visual pathology matches active water-stress triggers
        matching_triggers = [t for t in prof["water_triggers"] if stress_flags.get(t)]
        fusion_boost = 10.0 * len(matching_triggers) if primary_diag != "healthy_tissue" else 0.0
        fused_risk = min(99.0, round(0.65 * visual_score + 0.35 * water_stress_score + fusion_boost, 1))

        if primary_diag == "healthy_tissue" and water_stress_score < 35.0:
            fused_severity = "LOW"
        elif fused_risk >= 72.0:
            fused_severity = "CRITICAL"
        elif fused_risk >= 48.0:
            fused_severity = "HIGH"
        elif fused_risk >= 26.0:
            fused_severity = "MODERATE"
        else:
            fused_severity = "LOW"

        active_species = fish_species.strip() or str(
            ((pond_state or {}).get("species_profile") or {}).get("species_name", "Aquaculture Stock")
        )
        diag_label = prof["label"]
        severity_color = prof["color_hex"]
        treatments = list(prof["treatments"])

        if primary_diag == "healthy_tissue":
            summary = (
                f"Spatial-spectral scan of {subject_count} fish tokens shows healthy tissue "
                f"(Visual Score {visual_score:.0f}/100, Water Stress {water_stress_score:.0f}/100)."
            )
        else:
            summary = (
                f"Detected {prof['label']} across {dom_count}/{subject_count} fish patch tokens "
                f"({dom_conf * 100:.0f}% token confidence). Fused with pond water stress ({water_stress_score:.0f}/100) "
                f"→ {fused_severity} risk."
            )

        gemini_analysis: dict[str, Any] = {
            "used": False,
            "model": "",
            "prompt": "Tell me the species and disease of the fish so we can get accurate results.",
            "error": str(gemini_error or "").strip(),
        }

        if gemini_result and gemini_result.get("used"):
            g_species = str(gemini_result.get("species") or "").strip()
            g_disease = str(gemini_result.get("disease") or "").strip()
            g_cat = str(gemini_result.get("disease_category") or "").strip().lower()
            g_sev = str(gemini_result.get("severity") or "MODERATE").strip().upper()
            g_vis = float(gemini_result.get("visual_disease_score", visual_score))

            if g_species:
                active_species = g_species
            if g_disease:
                diag_label = g_disease

            if g_cat in DISEASE_PROFILES:
                primary_diag = g_cat
                prof = DISEASE_PROFILES[g_cat]
                matching_triggers = [t for t in prof["water_triggers"] if stress_flags.get(t)]
            elif g_sev == "LOW" and "healthy" in diag_label.lower():
                primary_diag = "healthy_tissue"
                matching_triggers = []
            else:
                primary_diag = "gemini_diagnosis"
                matching_triggers = [k for k, v in stress_flags.items() if v]

            visual_score = round(min(99.0, max(2.0, g_vis)), 1)
            fusion_boost = 8.0 * min(2, len(matching_triggers)) if primary_diag != "healthy_tissue" else 0.0
            fused_risk = min(99.0, round(0.65 * visual_score + 0.35 * water_stress_score + fusion_boost, 1))

            sev_order = {"LOW": 0, "MODERATE": 1, "HIGH": 2, "CRITICAL": 3}
            if primary_diag == "healthy_tissue" and water_stress_score < 35.0:
                computed_sev = "LOW"
            elif fused_risk >= 72.0:
                computed_sev = "CRITICAL"
            elif fused_risk >= 48.0:
                computed_sev = "HIGH"
            elif fused_risk >= 26.0:
                computed_sev = "MODERATE"
            else:
                computed_sev = "LOW"
            fused_severity = g_sev if sev_order.get(g_sev, 0) > sev_order.get(computed_sev, 0) else computed_sev

            severity_color = (
                "#dc2626" if fused_severity == "CRITICAL"
                else "#ea580c" if fused_severity == "HIGH"
                else "#d97706" if fused_severity == "MODERATE"
                else "#16a34a"
            )
            g_treatments = gemini_result.get("treatments")
            if isinstance(g_treatments, list) and g_treatments:
                treatments = [str(t).strip() for t in g_treatments if str(t).strip()][:5]

            reply_text = str(gemini_result.get("reply") or "").strip()
            obs_text = str(gemini_result.get("observations") or "").strip()
            if reply_text and obs_text and obs_text not in reply_text:
                summary = f"{reply_text} {obs_text}"
            elif reply_text:
                summary = reply_text
            else:
                summary = f"Pond Doctor confirms {active_species} — {diag_label} ({fused_severity} risk)."

            gemini_analysis = {
                "used": True,
                "model": str(gemini_result.get("model") or ""),
                "prompt": str(gemini_result.get("prompt") or "Tell me the species and disease of the fish so we can get accurate results."),
                "species": active_species,
                "disease": diag_label,
                "confidence_pct": float(gemini_result.get("confidence_pct", 85.0)),
                "reply": reply_text or summary,
                "observations": obs_text,
                "error": "",
            }

        # Compact 192x192 JPEG thumbnail for UI preview & SQLite log
        thumb = img.resize((192, 192), Image.Resampling.BILINEAR)
        tbuf = io.BytesIO()
        thumb.save(tbuf, format="JPEG", quality=80)
        thumb_b64 = "data:image/jpeg;base64," + base64.b64encode(tbuf.getvalue()).decode("ascii")

        breakdown = [
            {
                "id": d_cls,
                "label": DISEASE_PROFILES[d_cls]["label"],
                "short_name": DISEASE_PROFILES[d_cls]["short_name"],
                "token_count": len(confs),
                "avg_confidence_pct": round(float(np.mean(confs)) * 100.0, 1) if confs else 0.0,
                "color_hex": DISEASE_PROFILES[d_cls]["color_hex"],
            }
            for d_cls, confs in disease_counts.items()
        ]
        breakdown.sort(key=lambda x: (x["token_count"], x["avg_confidence_pct"]), reverse=True)

        result: dict[str, Any] = {
            "timestamp": _now_iso(),
            "fish_species": active_species,
            "notes": notes.strip(),
            "model_info": {
                "model_type": self.metadata["model_type"],
                "grid": f"{PATCH_GRID_SIZE}x{PATCH_GRID_SIZE}",
                "total_tokens": len(token_results),
                "subject_tokens": subject_count,
                "affected_tokens": total_lesion_tokens,
                "held_out_test_accuracy": self.metadata["metrics"]["held_out_test_accuracy"],
            },
            "primary_diagnosis": primary_diag,
            "diagnosis_label": diag_label,
            "severity_color": severity_color,
            "visual_disease_score": visual_score,
            "water_stress_score": water_stress_score,
            "fused_risk_score": fused_risk,
            "fused_severity": fused_severity,
            "matching_water_triggers": matching_triggers,
            "causal_water_links": water_links,
            "treatments": treatments,
            "summary": summary,
            "gemini_analysis": gemini_analysis,
            "disease_breakdown": breakdown,
            "token_heatmap": token_results,
            "thumbnail_data_uri": thumb_b64,
        }

        if persist:
            with self._lock:
                with self._connect() as conn:
                    conn.execute(
                        """
                        INSERT INTO pond_doctor_scans (
                            timestamp, fish_species, primary_diagnosis, diagnosis_label,
                            visual_score, water_stress_score, fused_risk_score, fused_severity,
                            affected_tokens, subject_tokens, summary, result_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            result["timestamp"],
                            result["fish_species"],
                            result["primary_diagnosis"],
                            result["diagnosis_label"],
                            result["visual_disease_score"],
                            result["water_stress_score"],
                            result["fused_risk_score"],
                            result["fused_severity"],
                            total_lesion_tokens,
                            subject_count,
                            result["summary"],
                            json.dumps(result),
                        ),
                    )
                    conn.commit()
        return result

    def get_history(self, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT result_json FROM pond_doctor_scans ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                out.append(json.loads(r["result_json"]))
            except json.JSONDecodeError:
                continue
        return out

    def get_latest(self) -> dict[str, Any] | None:
        items = self.get_history(limit=1)
        return items[0] if items else None
