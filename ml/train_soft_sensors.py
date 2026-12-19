"""PONDPROOF AI — Self-Healing Virtual Soft-Sensor Trainer.

Trains 5 cross-channel RandomForestRegressor models on data/pond_training_dataset.csv
so that whenever a physical probe freezes, disconnects, or spikes out of bounds,
the remaining healthy channels + light context reconstruct the missing reading with
an empirical +/- confidence band.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
MODELS_DIR = ROOT_DIR / "models"

CHANNELS = ("do_mg_l", "temp_c", "ph", "tds_ppt", "turbidity_ntu")


def build_soft_sensor_inputs(df: pd.DataFrame, target_ch: str) -> pd.DataFrame:
    """Build input features to predict target_ch from all other sensors + light context."""
    other_cols = [c for c in CHANNELS if c != target_ch]
    out = df[other_cols].astype(float).copy()
    light = np.clip(df["light_lux"].astype(float), 0.0, 100000.0)
    out["light_log"] = np.log1p(light)
    out["is_low_light"] = (light < 800.0).astype(float)
    return out


def train_and_save(seed: int = 42) -> dict[str, Any]:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = DATA_DIR / "pond_training_dataset.csv"
    df = pd.read_csv(csv_path)

    models: dict[str, RandomForestRegressor] = {}
    metrics: dict[str, dict[str, float]] = {}

    for ch in CHANNELS:
        X = build_soft_sensor_inputs(df, ch)
        y = df[ch].astype(float).to_numpy()
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.20, random_state=seed
        )
        reg = RandomForestRegressor(
            n_estimators=100,
            max_depth=14,
            min_samples_leaf=3,
            random_state=seed,
            n_jobs=-1,
        )
        reg.fit(X_train, y_train)
        pred = reg.predict(X_test)
        rmse = float(root_mean_squared_error(y_test, pred))
        mae = float(mean_absolute_error(y_test, pred))
        r2 = float(r2_score(y_test, pred))

        models[ch] = reg
        metrics[ch] = {
            "rmse": round(rmse, 4),
            "mae": round(mae, 4),
            "r2": round(r2, 4),
            "ci_90_halfwidth": round(1.645 * rmse, 4),
        }

    bundle = {
        "models": models,
        "metrics": metrics,
        "channels": list(CHANNELS),
    }
    joblib.dump(bundle, MODELS_DIR / "soft_sensor_models.joblib", compress=3)
    (MODELS_DIR / "soft_sensor_metadata.json").write_text(
        json.dumps({"model_type": "Cross-Channel Virtual Soft-Sensor Bundle", "metrics": metrics}, indent=2),
        encoding="utf-8",
    )
    return metrics


if __name__ == "__main__":
    res = train_and_save()
    print("Trained Virtual Soft-Sensor Bundle:")
    print(json.dumps(res, indent=2))
