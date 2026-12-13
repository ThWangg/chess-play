from __future__ import annotations

import chess

class GameMode:
    ONLINE_MATCH = "online_match"
    PVE          = "pve"
    ONLINE_ROOM  = "online_room"


class AiLevel:
    BEGINNER  = 1
    EASY      = 2
    MEDIUM    = 3
    HARD      = 4
    EXPERT    = 5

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

    DEPTH: dict[int, int] = {
        1: 1,
        2: 2,
        3: 3,
        4: 4,
        5: 6,
    }

    TIME_LIMIT: dict[int, float] = {
        5: 3.0,
    }


PIECE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN:   100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK:   500,
    chess.QUEEN:  900,
    chess.KING:   20_000,
}

INF         = 1_000_000
CHECKMATE   =   999_999
DRAW        =         0

QDEPTH_MAX  = 4

KILLER_SLOTS = 2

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

