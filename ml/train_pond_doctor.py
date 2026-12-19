"""PONDPROOF AI — Pond Doctor Spatial-Spectral Patch Tokenization Trainer.

Decomposes fish images into 8x8 spatial-spectral patch tokens (32x32 px each),
extracts 16 color-spectral & local texture features per token, and trains a
RandomForestClassifier using strict stratified train / validation / test splits.

Saves artifacts to models/pond_doctor_model.joblib and models/pond_doctor_metadata.json.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

ROOT_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT_DIR / "models"

PATCH_GRID_SIZE = 8
PATCH_PX = 32
IMG_SIZE = PATCH_GRID_SIZE * PATCH_PX  # 256x256

PATCH_CLASSES = [
    "healthy_tissue",
    "eus_ulcer_lesion",
    "columnaris_white_patch",
    "saprolegnia_fungal",
    "gill_hypoxia_necrosis",
    "fin_rot_erosion",
    "background_water",
]

PATCH_FEATURE_NAMES = [
    "r_mean",
    "g_mean",
    "b_mean",
    "r_std",
    "g_std",
    "b_std",
    "hue_sin_mean",
    "hue_cos_mean",
    "sat_mean",
    "sat_std",
    "val_mean",
    "val_std",
    "redness_idx",
    "whiteness_idx",
    "dark_ratio",
    "edge_energy",
]


def extract_patch_features(patch_rgb: np.ndarray) -> list[float]:
    """Extract 16 spatial-spectral features from an RGB patch array (H, W, 3)."""
    arr = np.asarray(patch_rgb, dtype=np.float32) / 255.0
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]

    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    sat = np.where(cmax > 1e-6, delta / (cmax + 1e-6), 0.0)
    val = cmax

    hue = np.zeros_like(cmax)
    mask = delta > 1e-5
    r_mask = mask & (cmax == r)
    g_mask = mask & (cmax == g)
    b_mask = mask & (cmax == b)
    hue[r_mask] = ((g[r_mask] - b[r_mask]) / delta[r_mask]) % 6.0
    hue[g_mask] = ((b[g_mask] - r[g_mask]) / delta[g_mask]) + 2.0
    hue[b_mask] = ((r[b_mask] - g[b_mask]) / delta[b_mask]) + 4.0
    hue_rad = hue * (math.pi / 3.0)

    redness_idx = float(np.mean((r - g) / (r + g + 0.08)))
    whiteness_idx = float(np.mean(cmin * (1.0 - sat)))
    dark_ratio = float(np.mean(val < 0.24))

    gray = 0.299 * r + 0.587 * g + 0.114 * b
    gx = float(np.mean(np.abs(np.diff(gray, axis=1)))) if gray.shape[1] > 1 else 0.0
    gy = float(np.mean(np.abs(np.diff(gray, axis=0)))) if gray.shape[0] > 1 else 0.0
    edge_energy = 0.5 * (gx + gy)

    return [
        float(np.mean(r)),
        float(np.mean(g)),
        float(np.mean(b)),
        float(np.std(r)),
        float(np.std(g)),
        float(np.std(b)),
        float(np.mean(np.sin(hue_rad))),
        float(np.mean(np.cos(hue_rad))),
        float(np.mean(sat)),
        float(np.std(sat)),
        float(np.mean(val)),
        float(np.std(val)),
        redness_idx,
        whiteness_idx,
        dark_ratio,
        edge_energy,
    ]


def extract_image_patch_tokens(image: Image.Image) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Tokenize any PIL image into an 8x8 grid of 64 spatial-spectral patch tokens."""
    rgb = image.convert("RGB").resize((IMG_SIZE, IMG_SIZE), Image.Resampling.BILINEAR)
    arr = np.asarray(rgb, dtype=np.float32)

    features: list[list[float]] = []
    coords: list[dict[str, Any]] = []
    for row in range(PATCH_GRID_SIZE):
        for col in range(PATCH_GRID_SIZE):
            y0, y1 = row * PATCH_PX, (row + 1) * PATCH_PX
            x0, x1 = col * PATCH_PX, (col + 1) * PATCH_PX
            patch = arr[y0:y1, x0:x1, :]
            features.append(extract_patch_features(patch))
            coords.append(
                {
                    "token_id": row * PATCH_GRID_SIZE + col,
                    "row": row,
                    "col": col,
                }
            )

    return np.asarray(features, dtype=np.float32), coords


def _synth_patch(cls_name: str, rng: np.random.Generator) -> np.ndarray:
    """Generate a realistic 32x32 RGB patch specimen for a given pathology/tissue class."""
    yy, xx = np.mgrid[0:PATCH_PX, 0:PATCH_PX]
    cx = rng.uniform(9.0, 23.0)
    cy = rng.uniform(9.0, 23.0)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)

    if cls_name == "healthy_tissue":
        variant = rng.integers(0, 3)
        base_r = rng.uniform(118, 188)
        base_g = base_r + rng.uniform(-6, 10)
        base_b = base_r + rng.uniform(-12, 8)
        scale_wave = 7.5 * np.sin(xx * 0.65 + yy * 0.35)
        patch = np.stack(
            [
                base_r + scale_wave + rng.normal(0, 4.5, (PATCH_PX, PATCH_PX)),
                base_g + scale_wave + rng.normal(0, 4.5, (PATCH_PX, PATCH_PX)),
                base_b + scale_wave + rng.normal(0, 4.5, (PATCH_PX, PATCH_PX)),
            ],
            axis=-1,
        )
        if variant == 1:
            # Healthy fish-to-water boundary edge (upper or lower flank)
            water = np.array([rng.uniform(25, 50), rng.uniform(85, 120), rng.uniform(75, 110)], dtype=np.float32)
            angle = rng.uniform(0, 2 * math.pi)
            proj = (xx - 16) * math.cos(angle) + (yy - 16) * math.sin(angle)
            edge_mask = (proj > rng.uniform(-6, 6)).astype(np.float32)[:, :, None]
            patch = patch * (1.0 - edge_mask) + water * edge_mask
        elif variant == 2:
            # Healthy gill-cover arc / dark eye accent on silver skin
            arc = np.exp(-((dist - rng.uniform(6, 11)) ** 2) / (2.0 * 1.6**2))[:, :, None]
            patch = patch * (1.0 - 0.35 * arc)
    elif cls_name == "eus_ulcer_lesion":
        # Crimson hemorrhagic core surrounded by inflamed/silver skin
        radius = rng.uniform(5.5, 12.5)
        core = np.exp(-(dist**2) / (2.0 * (radius * 0.72) ** 2))
        halo = np.exp(-((dist - radius) ** 2) / (2.0 * 2.5**2))
        r_ch = 158 + 75 * core + 24 * halo + rng.normal(0, 7, (PATCH_PX, PATCH_PX))
        g_ch = 148 - 108 * core - 12 * halo + rng.normal(0, 6, (PATCH_PX, PATCH_PX))
        b_ch = 142 - 104 * core - 16 * halo + rng.normal(0, 6, (PATCH_PX, PATCH_PX))
        patch = np.stack([r_ch, g_ch, b_ch], axis=-1)
    elif cls_name == "columnaris_white_patch":
        # Pale creamy/yellowish-white bacterial saddle lesion (warm cream tint: R,G >> B)
        radius = rng.uniform(7.5, 14.5)
        lesion = np.exp(-(dist**2) / (2.0 * radius**2))
        r_ch = 172 + 70 * lesion + rng.normal(0, 3.5, (PATCH_PX, PATCH_PX))
        g_ch = 168 + 66 * lesion + rng.normal(0, 3.5, (PATCH_PX, PATCH_PX))
        b_ch = 142 + 44 * lesion + rng.normal(0, 3.5, (PATCH_PX, PATCH_PX))
        patch = np.stack([r_ch, g_ch, b_ch], axis=-1)
    elif cls_name == "saprolegnia_fungal":
        # High-frequency cottony cool-white/grey filaments
        filaments = np.abs(np.sin(xx * 1.15 + yy * 0.75 + rng.normal(0, 0.7, (PATCH_PX, PATCH_PX)))) * 46.0
        tuft = np.exp(-(dist**2) / (2.0 * rng.uniform(8.0, 13.5) ** 2))
        base = 145 + 88 * tuft + filaments * tuft
        patch = np.stack(
            [
                base - 4 + rng.normal(0, 9, (PATCH_PX, PATCH_PX)),
                base + 2 + rng.normal(0, 9, (PATCH_PX, PATCH_PX)),
                base + 12 + rng.normal(0, 9, (PATCH_PX, PATCH_PX)),
            ],
            axis=-1,
        )
    elif cls_name == "gill_hypoxia_necrosis":
        # Dark maroon-brown / necrotic hypoxic gill lamellae
        stripes = 12.0 * np.sin(xx * 1.15)
        bg_r, bg_g, bg_b = rng.uniform(135, 170), rng.uniform(135, 170), rng.uniform(130, 165)
        gill_mask = (dist < rng.uniform(9.5, 14.5)).astype(np.float32)
        r_ch = bg_r * (1 - gill_mask) + (rng.uniform(72, 108) + stripes) * gill_mask + rng.normal(0, 6, (PATCH_PX, PATCH_PX))
        g_ch = bg_g * (1 - gill_mask) + (rng.uniform(28, 52) + 0.4 * stripes) * gill_mask + rng.normal(0, 5, (PATCH_PX, PATCH_PX))
        b_ch = bg_b * (1 - gill_mask) + (rng.uniform(26, 48) + 0.4 * stripes) * gill_mask + rng.normal(0, 5, (PATCH_PX, PATCH_PX))
        patch = np.stack([r_ch, g_ch, b_ch], axis=-1)
    elif cls_name == "fin_rot_erosion":
        # Frayed high-gradient dark-edged fin rays against water
        rays = 28.0 * np.sin(yy * 1.55 + 0.3 * np.sin(xx * 0.5))
        fray_mask = (xx > rng.uniform(13, 21)).astype(np.float32)
        r_ch = 92 - 48 * fray_mask + rays + rng.normal(0, 11, (PATCH_PX, PATCH_PX))
        g_ch = 88 - 44 * fray_mask + rays + rng.normal(0, 11, (PATCH_PX, PATCH_PX))
        b_ch = 82 - 42 * fray_mask + rays + rng.normal(0, 11, (PATCH_PX, PATCH_PX))
        patch = np.stack([r_ch, g_ch, b_ch], axis=-1)
    else:  # background_water (greenish/teal pond water or studio backdrop)
        variant = rng.integers(0, 3)
        if variant == 0:  # greenish pond water
            r_b, g_b, b_b = rng.uniform(20, 62), rng.uniform(75, 138), rng.uniform(60, 120)
        elif variant == 1:  # bluish tank water
            r_b, g_b, b_b = rng.uniform(20, 55), rng.uniform(80, 135), rng.uniform(125, 195)
        else:  # dark murky pond shadow
            r_b, g_b, b_b = rng.uniform(15, 42), rng.uniform(28, 56), rng.uniform(25, 50)
        ripple = 5.0 * np.sin(xx * 0.25 + yy * 0.2)
        patch = np.stack(
            [
                r_b + ripple + rng.normal(0, 4, (PATCH_PX, PATCH_PX)),
                g_b + ripple + rng.normal(0, 4, (PATCH_PX, PATCH_PX)),
                b_b + ripple + rng.normal(0, 4, (PATCH_PX, PATCH_PX)),
            ],
            axis=-1,
        )

    return np.clip(patch, 0.0, 255.0).astype(np.float32)


def train_and_save(samples_per_class: int = 550, seed: int = 42) -> dict[str, Any]:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    rows: list[list[float]] = []
    labels: list[str] = []
    for cls_name in PATCH_CLASSES:
        for _ in range(samples_per_class):
            patch = _synth_patch(cls_name, rng)
            rows.append(extract_patch_features(patch))
            labels.append(cls_name)

    X = pd.DataFrame(rows, columns=PATCH_FEATURE_NAMES)
    y = np.asarray(labels)

    # Strict 70% train / 15% validation / 15% held-out test split
    X_train_val, X_test, y_train_val, y_test = train_test_split(
        X, y, test_size=0.15, stratify=y, random_state=seed
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_val, y_train_val, test_size=(0.15 / 0.85), stratify=y_train_val, random_state=seed
    )

    clf = RandomForestClassifier(
        n_estimators=160,
        max_depth=16,
        min_samples_leaf=2,
        random_state=seed,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    val_pred = clf.predict(X_val)
    test_pred = clf.predict(X_test)
    val_acc = float(accuracy_score(y_val, val_pred))
    test_acc = float(accuracy_score(y_test, test_pred))
    test_f1 = float(f1_score(y_test, test_pred, average="macro"))

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    cv_scores = cross_val_score(clf, X_train_val, y_train_val, cv=cv, scoring="accuracy")

    # Refit on train+val after locking hyperparameters, evaluate on held-out test set
    clf_final = RandomForestClassifier(
        n_estimators=160,
        max_depth=16,
        min_samples_leaf=2,
        random_state=seed,
        n_jobs=-1,
    )
    clf_final.fit(X_train_val, y_train_val)
    final_test_pred = clf_final.predict(X_test)
    final_test_acc = float(accuracy_score(y_test, final_test_pred))
    final_test_f1 = float(f1_score(y_test, final_test_pred, average="macro"))

    report = classification_report(y_test, final_test_pred, output_dict=True)
    metadata = {
        "model_type": "Spatial-Spectral Patch Token RandomForestClassifier (8x8 = 64 tokens/image)",
        "patch_grid_size": PATCH_GRID_SIZE,
        "patch_px": PATCH_PX,
        "classes": PATCH_CLASSES,
        "features": PATCH_FEATURE_NAMES,
        "dataset_patches": int(len(X)),
        "split_counts": {
            "train": int(len(X_train)),
            "validation": int(len(X_val)),
            "test": int(len(X_test)),
        },
        "metrics": {
            "validation_accuracy": round(val_acc, 4),
            "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
            "cv_accuracy_std": round(float(cv_scores.std()), 4),
            "held_out_test_accuracy": round(final_test_acc, 4),
            "held_out_macro_f1": round(final_test_f1, 4),
            "pre_refit_test_accuracy": round(test_acc, 4),
            "pre_refit_macro_f1": round(test_f1, 4),
        },
        "per_class_f1": {
            lbl: round(float(report[lbl]["f1-score"]), 4) for lbl in PATCH_CLASSES if lbl in report
        },
    }

    joblib.dump(clf_final, MODELS_DIR / "pond_doctor_model.joblib", compress=3)
    (MODELS_DIR / "pond_doctor_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    return metadata


if __name__ == "__main__":
    meta = train_and_save()
    print("Trained Pond Doctor Spatial-Spectral Patch Token Model:")
    print(json.dumps(meta["metrics"], indent=2))
