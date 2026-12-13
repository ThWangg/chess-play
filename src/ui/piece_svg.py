"""
Quân cờ chuẩn cburnett (FIDE/Lichess) lấy trực tiếp từ python-chess (chess.svg)
và các file PNG nền trong suốt tại client_windows/assets/pieces/.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import chess
import chess.svg

_SYM_MAP: dict[str, str] = {
    "wK": "K", "wQ": "Q", "wR": "R", "wB": "B", "wN": "N", "wP": "P",
    "bK": "k", "bQ": "q", "bR": "r", "bB": "b", "bN": "n", "bP": "p",
}

ASSETS_PIECES_DIR = Path(__file__).resolve().parents[2] / "client_windows" / "assets" / "pieces"


@lru_cache(maxsize=12)
def get_svg(symbol: str) -> bytes:
    """Trả về SVG bytes chuẩn cho ký hiệu quân cờ (vd: 'wK', 'bP')."""
    fen_sym = _SYM_MAP.get(symbol)
    if not fen_sym:
        return b""
    return chess.svg.piece(chess.Piece.from_symbol(fen_sym)).encode("utf-8")


def get_png_path(symbol: str) -> Path | None:
    path = ASSETS_PIECES_DIR / f"{symbol}.png"
    return path if path.exists() else None
