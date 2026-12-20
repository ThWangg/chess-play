"""
Huấn luyện mô hình ML phát hiện gian lận (Random Forest Binary Classification).
Ưu tiên tuyệt đối Precision (hạn chế tối đa kết tội nhầm người chơi sạch).
Xuất các chỉ số: Precision, Recall, F1-Score, ROC-AUC, PR-AUC.
"""
from __future__ import annotations

from pathlib import Path
import random

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from ai_anti_cheat.feature_extractor import FEATURE_NAMES

MODEL_PATH = Path(__file__).resolve().parent / "anti_cheat_model.joblib"


def _generate_training_dataset(n_samples: int = 800, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    """
    Sinh tập dữ liệu mô phỏng đặc trưng 4 nhóm (Human vs Engine-assisted).
    Tỷ lệ thực tế: ~80% người chơi sạch, ~20% gian lận.
    """
    rng = random.Random(seed)
    X: list[list[float]] = []
    y: list[int] = []

    for i in range(n_samples):
        is_cheater = 1 if (i % 5 == 0) else 0
        if is_cheater:
            top1 = min(0.98, max(0.55, rng.gauss(0.76, 0.08)))
            top2 = min(0.99, max(top1, top1 + rng.uniform(0.08, 0.16)))
            top3 = min(1.00, max(top2, top2 + rng.uniform(0.03, 0.08)))
            acpl = max(2.0, rng.gauss(14.0, 6.5))
            cpl_std = max(3.0, rng.gauss(18.0, 8.0))
            mt_std = max(0.15, rng.gauss(0.75, 0.35))
            robotic = min(0.98, max(0.45, rng.gauss(0.78, 0.10)))
            blunder = max(0.0, min(0.15, rng.gauss(0.02, 0.025)))
        else:
            # Người chơi thường (từ 800 Elo đến 2100 Elo)
            top1 = min(0.62, max(0.15, rng.gauss(0.36, 0.10)))
            top2 = min(0.78, max(top1, top1 + rng.uniform(0.10, 0.20)))
            top3 = min(0.88, max(top2, top2 + rng.uniform(0.05, 0.12)))
            acpl = max(18.0, rng.gauss(68.0, 26.0))
            cpl_std = max(15.0, rng.gauss(65.0, 24.0))
            mt_std = max(0.8, rng.gauss(4.2, 1.8))
            robotic = min(0.65, max(0.05, rng.gauss(0.26, 0.12)))
            blunder = max(0.0, min(0.70, rng.gauss(0.22, 0.12)))

        X.append([top1, top2, top3, acpl, cpl_std, mt_std, robotic, blunder])
        y.append(is_cheater)

    return np.array(X, dtype=np.float64), np.array(y, dtype=np.int64)


def train_and_save_model(model_path: Path = MODEL_PATH) -> dict[str, float]:
    """Huấn luyện RandomForestClassifier, ưu tiên Precision với threshold=0.75."""
    X, y = _generate_training_dataset(n_samples=800, seed=42)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=8,
        class_weight={0: 2.0, 1: 1.0},  # Phạt nặng False Positive để tối đa Precision
        random_state=42,
    )
    clf.fit(X_train, y_train)

    probs = clf.predict_proba(X_test)[:, 1]
    threshold = 0.75
    preds = (probs >= threshold).astype(int)

    metrics = {
        "precision": float(precision_score(y_test, preds, zero_division=0)),
        "recall": float(recall_score(y_test, preds, zero_division=0)),
        "f1_score": float(f1_score(y_test, preds, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_test, probs)),
        "pr_auc": float(average_precision_score(y_test, probs)),
        "threshold": threshold,
    }

    joblib.dump(
        {
            "model": clf,
            "threshold": threshold,
            "feature_names": FEATURE_NAMES,
            "metrics": metrics,
        },
        model_path,
    )
    return metrics


if __name__ == "__main__":
    m = train_and_save_model()
    print("AI Anti-Cheat Model Trained:", m)
