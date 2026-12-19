"""PONDPROOF AI — Synthetic Shrimp Pond Dataset Generator & ML Training Pipeline.

Generates domain-grounded multi-parameter shrimp pond telemetry covering 7 pond nature
states, trains:
  1. A supervised Pond Nature Classifier (RandomForestClassifier)
  2. An unsupervised Multi-Parameter Anomaly Detector (IsolationForest)

All artifacts and honest evaluation metrics are saved to data/ and models/.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
MODELS_DIR = ROOT_DIR / "models"

RAW_FEATURES = [
    "do_mg_l",
    "temp_c",
    "ph",
    "tds_ppt",
    "turbidity_ntu",
    "light_lux",
]

ENGINEERED_FEATURES = [
    "do_mg_l",
    "temp_c",
    "ph",
    "tds_ppt",
    "turbidity_ntu",
    "light_log",
    "do_sat_mg_l",
    "do_sat_deficit",
    "ph_dev_from_8",
    "is_low_light",
]

POND_NATURE_LABELS = [
    "balanced_productive",
    "nighttime_respiration_depletion",
    "aeration_circulation_deficit",
    "excessive_algal_bloom",
    "organic_decay_bloom_crash",
    "thermal_oxygen_stress",
    "freshwater_dilution_shock",
]


def compute_do_saturation(temp_c: np.ndarray, salinity_ppt: np.ndarray) -> np.ndarray:
    """Simplified Benson & Krause DO saturation (mg/L) for brackish water."""
    t_k = temp_c + 273.15
    # Freshwater saturation approximation (mg/L)
    ln_do = (
        -139.34411
        + (1.575701e5 / t_k)
        - (6.642308e7 / (t_k**2))
        + (1.243800e10 / (t_k**3))
        - (8.621949e11 / (t_k**4))
    )
    do_fw = np.exp(ln_do)
    # Salinity correction factor (approx -0.0055 * salinity_ppt per mg/L scaling)
    sal_factor = np.clip(1.0 - 0.0054 * salinity_ppt, 0.72, 1.0)
    return np.clip(do_fw * sal_factor, 4.0, 14.0)


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Derive deterministic physics-informed features from raw 5-knob + light inputs."""
    out = pd.DataFrame(index=df.index)
    out["do_mg_l"] = df["do_mg_l"].astype(float)
    out["temp_c"] = df["temp_c"].astype(float)
    out["ph"] = df["ph"].astype(float)
    out["tds_ppt"] = df["tds_ppt"].astype(float)
    out["turbidity_ntu"] = df["turbidity_ntu"].astype(float)
    light = np.clip(df["light_lux"].astype(float), 0.0, 100000.0)
    out["light_log"] = np.log1p(light)
    do_sat = compute_do_saturation(out["temp_c"].to_numpy(), out["tds_ppt"].to_numpy())
    out["do_sat_mg_l"] = do_sat
    out["do_sat_deficit"] = do_sat - out["do_mg_l"]
    out["ph_dev_from_8"] = out["ph"] - 8.0
    out["is_low_light"] = (light < 800.0).astype(float)
    return out[ENGINEERED_FEATURES]


def _clip_sensors(df: pd.DataFrame) -> pd.DataFrame:
    df["do_mg_l"] = np.clip(df["do_mg_l"], 0.2, 12.0)
    df["temp_c"] = np.clip(df["temp_c"], 16.0, 40.0)
    df["ph"] = np.clip(df["ph"], 5.2, 10.2)
    df["tds_ppt"] = np.clip(df["tds_ppt"], 0.5, 40.0)
    df["turbidity_ntu"] = np.clip(df["turbidity_ntu"], 2.0, 350.0)
    df["light_lux"] = np.clip(df["light_lux"], 0.0, 75000.0)
    return df


def generate_dataset(samples_per_class: int = 900, seed: int = 42) -> pd.DataFrame:
    """Create a balanced synthetic shrimp pond dataset with realistic overlap & noise."""
    rng = np.random.default_rng(seed)
    frames: list[pd.DataFrame] = []

    # 1. Balanced & Productive Pond (both day and night healthy ranges)
    n = samples_per_class
    day_mask = rng.random(n) > 0.35
    light = np.where(day_mask, rng.uniform(4000, 55000, n), rng.uniform(5, 600, n))
    temp = np.where(day_mask, rng.normal(29.0, 1.4, n), rng.normal(27.2, 1.2, n))
    ph = np.where(day_mask, rng.normal(8.05, 0.22, n), rng.normal(7.75, 0.20, n))
    do = np.where(day_mask, rng.normal(6.8, 0.75, n), rng.normal(5.9, 0.55, n))
    tds = rng.normal(18.0, 3.5, n)
    turb = rng.normal(38.0, 11.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 5.0, 9.8),
                "temp_c": np.clip(temp, 24.5, 31.8),
                "ph": np.clip(ph, 7.45, 8.55),
                "tds_ppt": np.clip(tds, 10.0, 28.0),
                "turbidity_ntu": np.clip(turb, 15.0, 68.0),
                "light_lux": light,
                "pond_nature": "balanced_productive",
                "is_anomaly": 0,
            }
        )
    )

    # 2. Nighttime / Low-Light Algal Respiration Depletion
    light = rng.uniform(0.0, 550.0, n)
    temp = rng.normal(27.8, 1.6, n)
    do = rng.normal(3.3, 0.75, n)
    ph = rng.normal(7.38, 0.22, n)
    tds = rng.normal(18.0, 3.8, n)
    turb = rng.normal(55.0, 18.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 1.0, 4.6),
                "temp_c": np.clip(temp, 23.0, 31.5),
                "ph": np.clip(ph, 6.9, 7.85),
                "tds_ppt": np.clip(tds, 9.0, 29.0),
                "turbidity_ntu": np.clip(turb, 22.0, 110.0),
                "light_lux": light,
                "pond_nature": "nighttime_respiration_depletion",
                "is_anomaly": 1,
            }
        )
    )

    # 3. Mechanical Aeration / Circulation Deficit (Daytime low DO despite good light)
    light = rng.uniform(3500.0, 60000.0, n)
    temp = rng.normal(29.2, 1.5, n)
    do = rng.normal(3.2, 0.80, n)
    ph = rng.normal(8.05, 0.25, n)
    tds = rng.normal(18.5, 3.5, n)
    turb = rng.normal(42.0, 15.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 0.8, 4.6),
                "temp_c": np.clip(temp, 24.0, 31.8),
                "ph": np.clip(ph, 7.5, 8.6),
                "tds_ppt": np.clip(tds, 10.0, 29.0),
                "turbidity_ntu": np.clip(turb, 15.0, 85.0),
                "light_lux": light,
                "pond_nature": "aeration_circulation_deficit",
                "is_anomaly": 1,
            }
        )
    )

    # 4. Excessive Algal Bloom (High daytime pH + elevated turbidity + high light)
    light = rng.uniform(8000.0, 68000.0, n)
    temp = rng.normal(30.4, 1.5, n)
    ph = rng.normal(9.15, 0.30, n)
    do = rng.normal(8.4, 1.3, n)  # Supersaturated daytime DO
    tds = rng.normal(19.0, 3.5, n)
    turb = rng.normal(115.0, 30.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 5.2, 11.8),
                "temp_c": np.clip(temp, 26.0, 34.0),
                "ph": np.clip(ph, 8.65, 10.0),
                "tds_ppt": np.clip(tds, 10.0, 29.0),
                "turbidity_ntu": np.clip(turb, 68.0, 210.0),
                "light_lux": light,
                "pond_nature": "excessive_algal_bloom",
                "is_anomaly": 1,
            }
        )
    )

    # 5. Organic Decay / Bloom Crash (Low pH + High Turbidity + Low DO)
    light = rng.uniform(200.0, 35000.0, n)
    temp = rng.normal(29.5, 1.8, n)
    do = rng.normal(2.9, 0.85, n)
    ph = rng.normal(6.85, 0.30, n)
    tds = rng.normal(18.5, 3.8, n)
    turb = rng.normal(155.0, 42.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 0.6, 4.7),
                "temp_c": np.clip(temp, 24.0, 33.5),
                "ph": np.clip(ph, 5.8, 7.35),
                "tds_ppt": np.clip(tds, 9.0, 29.0),
                "turbidity_ntu": np.clip(turb, 85.0, 290.0),
                "light_lux": light,
                "pond_nature": "organic_decay_bloom_crash",
                "is_anomaly": 1,
            }
        )
    )

    # 6. Thermal Oxygen Stress (High water temperature >= 32.5 C + lowered DO)
    light = rng.uniform(6000.0, 70000.0, n)
    temp = rng.normal(35.0, 1.5, n)
    do = rng.normal(4.0, 0.85, n)
    ph = rng.normal(8.05, 0.32, n)
    tds = rng.normal(21.0, 4.0, n)
    turb = rng.normal(48.0, 18.0, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 1.5, 5.4),
                "temp_c": np.clip(temp, 32.4, 39.5),
                "ph": np.clip(ph, 7.3, 8.7),
                "tds_ppt": np.clip(tds, 11.0, 33.0),
                "turbidity_ntu": np.clip(turb, 15.0, 95.0),
                "light_lux": light,
                "pond_nature": "thermal_oxygen_stress",
                "is_anomaly": 1,
            }
        )
    )

    # 7. Freshwater Dilution / Rain Runoff Shock (Low TDS/Salinity + high runoff turbidity + depressed pH)
    light = rng.uniform(100.0, 18000.0, n)
    temp = rng.normal(25.2, 1.8, n)
    tds = rng.normal(5.0, 2.2, n)
    turb = rng.normal(140.0, 45.0, n)
    ph = rng.normal(7.05, 0.30, n)
    do = rng.normal(5.3, 1.1, n)
    frames.append(
        pd.DataFrame(
            {
                "do_mg_l": np.clip(do, 2.8, 7.6),
                "temp_c": np.clip(temp, 20.0, 29.5),
                "ph": np.clip(ph, 6.2, 7.6),
                "tds_ppt": np.clip(tds, 0.8, 9.2),
                "turbidity_ntu": np.clip(turb, 65.0, 300.0),
                "light_lux": light,
                "pond_nature": "freshwater_dilution_shock",
                "is_anomaly": 1,
            }
        )
    )

    dataset = pd.concat(frames, ignore_index=True)
    # Add mild sensor measurement noise so decision boundaries stay smooth
    dataset["do_mg_l"] += rng.normal(0.0, 0.08, len(dataset))
    dataset["temp_c"] += rng.normal(0.0, 0.15, len(dataset))
    dataset["ph"] += rng.normal(0.0, 0.04, len(dataset))
    dataset["tds_ppt"] += rng.normal(0.0, 0.25, len(dataset))
    dataset["turbidity_ntu"] += rng.normal(0.0, 2.0, len(dataset))
    dataset = _clip_sensors(dataset)
    dataset = dataset.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return dataset


def train_and_save() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    dataset = generate_dataset(samples_per_class=900, seed=42)
    dataset_path = DATA_DIR / "pond_training_dataset.csv"
    dataset.to_csv(dataset_path, index=False)

    X = build_feature_frame(dataset)
    y = dataset["pond_nature"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    classifier = RandomForestClassifier(
        n_estimators=180,
        max_depth=14,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=-1,
    )
    classifier.fit(X_train, y_train)

    y_pred = classifier.predict(X_test)
    test_acc = float(accuracy_score(y_test, y_pred))
    macro_f1 = float(f1_score(y_test, y_pred, average="macro"))

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(classifier, X, y, cv=cv, scoring="accuracy")

    report = classification_report(y_test, y_pred, output_dict=True)
    cm = confusion_matrix(y_test, y_pred, labels=POND_NATURE_LABELS)

    # Train IsolationForest strictly on healthy ("balanced_productive") operating points
    normal_mask = dataset["pond_nature"] == "balanced_productive"
    X_normal = X.loc[normal_mask]
    anomaly_detector = IsolationForest(
        n_estimators=150,
        contamination=0.04,
        random_state=42,
    )
    anomaly_detector.fit(X_normal)

    # Evaluate anomaly detector separation on test set (normal vs non-normal)
    y_test_anom_true = (y_test != "balanced_productive").astype(int)
    y_test_anom_pred = (anomaly_detector.predict(X_test) == -1).astype(int)
    anom_acc = float(accuracy_score(y_test_anom_true, y_test_anom_pred))
    anom_f1 = float(f1_score(y_test_anom_true, y_test_anom_pred))

    clf_path = MODELS_DIR / "pond_nature_model.joblib"
    anom_path = MODELS_DIR / "anomaly_model.joblib"
    joblib.dump(classifier, clf_path)
    joblib.dump(anomaly_detector, anom_path)

    feature_importances = {
        feat: round(float(imp), 4)
        for feat, imp in sorted(
            zip(ENGINEERED_FEATURES, classifier.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
    }

    metadata = {
        "model_type": "RandomForestClassifier + IsolationForest",
        "dataset_rows": int(len(dataset)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "classes": POND_NATURE_LABELS,
        "raw_inputs": RAW_FEATURES,
        "engineered_features": ENGINEERED_FEATURES,
        "classifier_metrics": {
            "test_accuracy": round(test_acc, 4),
            "macro_f1": round(macro_f1, 4),
            "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
            "cv_accuracy_std": round(float(cv_scores.std()), 4),
        },
        "anomaly_detector_metrics": {
            "binary_accuracy": round(anom_acc, 4),
            "binary_f1": round(anom_f1, 4),
        },
        "feature_importances": feature_importances,
        "per_class_f1": {
            label: round(float(report[label]["f1-score"]), 4)
            for label in POND_NATURE_LABELS
        },
        "confusion_matrix": {
            "labels": POND_NATURE_LABELS,
            "matrix": cm.tolist(),
        },
        "training_note": (
            "Trained on synthetic domain-grounded shrimp aquaculture profiles. "
            "Field calibration with real pond telemetry is required before farm deployment."
        ),
    }

    meta_path = MODELS_DIR / "model_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    summary = train_and_save()
    print(json.dumps(summary["classifier_metrics"], indent=2))
    print(json.dumps(summary["anomaly_detector_metrics"], indent=2))
