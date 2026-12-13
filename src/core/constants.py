"""
Hằng số toàn cục cho Chess Application.
"""
from __future__ import annotations

import chess

# ── Chế độ chơi (đúng 3 chế độ chuẩn) ────────────────────────────────────────
class GameMode:
    ONLINE_MATCH = "online_match"  # Người vs Người (Tìm trận tự động P2P)
    PVE          = "pve"           # Người vs Máy
    ONLINE_ROOM  = "online_room"   # Tự tạo bàn đấu (Phòng riêng bạn bè P2P)


# ── Cấp độ AI ─────────────────────────────────────────────────────────────────
class AiLevel:
    BEGINNER  = 1   # Random + Minimax depth 1
    EASY      = 2   # Minimax depth 2
    MEDIUM    = 3   # Alpha-Beta depth 3
    HARD      = 4   # Alpha-Beta + Quiescence depth 4
    EXPERT    = 5   # Iterative Deepening + NegaScout, time-limited

    LABELS: dict[int, str] = {
        1: "Mới bắt đầu",
        2: "Dễ",
        3: "Trung bình",
        4: "Khó",
        5: "Chuyên gia",
    }

    ELO: dict[int, int] = {
        1: 400,
        2: 800,
        3: 1200,
        4: 1600,
        5: 2000,
    }

    # Độ sâu tìm kiếm tương ứng (dùng cho alpha-beta thuần)
    DEPTH: dict[int, int] = {
        1: 1,
        2: 2,
        3: 3,
        4: 4,
        5: 6,  # IDDFS sẽ tự điều chỉnh theo thời gian
    }

    # Giới hạn thời gian (giây) cho IDDFS ở cấp 5
    TIME_LIMIT: dict[int, float] = {
        5: 3.0,
    }


# ── Giá trị quân cờ (centipawns) ──────────────────────────────────────────────
PIECE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN:   100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK:   500,
    chess.QUEEN:  900,
    chess.KING:   20_000,
}

# ── Hằng số tìm kiếm ──────────────────────────────────────────────────────────
INF         = 1_000_000   # Vô cực (thay thế float('inf') để dùng int)
CHECKMATE   =   999_999   # Điểm chiếu bí (giảm theo depth để ưu tiên checkmate nhanh hơn)
DRAW        =         0   # Điểm hòa

# Quiescence Search max depth (tránh bùng nổ ở cuối cây)
QDEPTH_MAX  = 4

# Số Killer Moves lưu mỗi độ sâu
KILLER_SLOTS = 2

# ── Màu sắc UI (dùng cho board_widget và style sheet) ─────────────────────────
CLR_LIGHT       = "#EEEED2"
CLR_DARK        = "#769656"
CLR_SELECT      = "rgba(246,246,105,180)"
CLR_LEGAL       = "rgba(20,85,30,128)"
CLR_LAST_MOVE   = "rgba(205,210,106,160)"
CLR_CHECK       = "rgba(220,50,50,180)"
CLR_BG_DARK     = "#302e2b"
CLR_BG_SIDEBAR  = "#21201d"
CLR_BG_PANEL    = "#262421"
CLR_BTN_GREEN   = "#81b64c"

DEFAULT_SERVER_URL = "https://chess-vku-signaling.onrender.com"

