"""
Post-Game Anti-Cheat Scanner:
Tự động chấm điểm xác suất gian lận cho người thắng sau khi ván đấu kết thúc.
"""
from __future__ import annotations

from typing import Sequence

import chess
import joblib
import numpy as np

from ai_anti_cheat.feature_extractor import extract_features_from_pgn
from ai_anti_cheat.train_model import MODEL_PATH, train_and_save_model

_CACHED_BUNDLE: dict | None = None


def _get_bundle() -> dict:
    global _CACHED_BUNDLE
    if _CACHED_BUNDLE is None:
        if not MODEL_PATH.exists():
            train_and_save_model(MODEL_PATH)
        try:
            _CACHED_BUNDLE = joblib.load(MODEL_PATH)
        except Exception:
            train_and_save_model(MODEL_PATH)
            _CACHED_BUNDLE = joblib.load(MODEL_PATH)
    return _CACHED_BUNDLE


def scan_game_for_cheats(
    pgn_text: str,
    winner: str,
    move_times: Sequence[float] | None = None,
) -> dict:
    """
    Phân tích ván đấu và trả về kết quả quét gian lận:
    - cheat_probability: float (0.0 -> 1.0)
    - is_cheat_flagged: bool (chỉ gắn cờ khi vượt ngưỡng Precision cao >= 0.75)
    - acpl, top1_match_rate, features
    """
    if winner not in ("white", "black") or not pgn_text.strip():
        return {
            "is_cheat_flagged": False,
            "cheat_probability": 0.0,
            "acpl": 0.0,
            "top1_match_rate": 0.0,
            "features": {},
        }

    target_color = chess.WHITE if winner == "white" else chess.BLACK
    feats = extract_features_from_pgn(
        pgn_text=pgn_text,
        target_color=target_color,
        move_times=move_times,
    )

    bundle = _get_bundle()
    model = bundle["model"]
    threshold = float(bundle.get("threshold", 0.75))

    vec = np.array([feats.to_vector()], dtype=np.float64)
    prob = float(model.predict_proba(vec)[0][1])

    # Guard: Không bao giờ gắn cờ nếu số nước hoặc tỷ lệ khớp quá thấp
    flagged = bool(prob >= threshold and feats.top1_match_rate >= 0.50 and feats.acpl <= 35.0)

    return {
        "is_cheat_flagged": flagged,
        "cheat_probability": round(prob, 4),
        "acpl": feats.acpl,
        "top1_match_rate": feats.top1_match_rate,
        "features": feats.to_dict(),
    }
