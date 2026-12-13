from __future__ import annotations

import chess
from src.core.constants import PIECE_VALUES, CHECKMATE, DRAW


_PAWN_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
]

_KNIGHT_TABLE = [
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
]

_BISHOP_TABLE = [
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
]

_ROOK_TABLE = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
]

_QUEEN_TABLE = [
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
]

_KING_MID_TABLE = [
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20,
]

_KING_END_TABLE = [
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50,
]

PST: dict[chess.PieceType, list[int]] = {
    chess.PAWN:   _PAWN_TABLE,
    chess.KNIGHT: _KNIGHT_TABLE,
    chess.BISHOP: _BISHOP_TABLE,
    chess.ROOK:   _ROOK_TABLE,
    chess.QUEEN:  _QUEEN_TABLE,
    chess.KING:   _KING_MID_TABLE,
}

def _is_endgame(board: chess.Board) -> bool:
    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + \
             len(board.pieces(chess.QUEEN, chess.BLACK))
    total  = sum(
        len(board.pieces(pt, c)) * PIECE_VALUES[pt]
        for pt in (chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.QUEEN)
        for c  in (chess.WHITE, chess.BLACK)
    )
    return queens == 0 or total < 1_300


def _pst_score(piece: chess.Piece, square: chess.Square, endgame: bool) -> int:
    table = _KING_END_TABLE if (endgame and piece.piece_type == chess.KING) \
            else PST[piece.piece_type]
    idx = square if piece.color == chess.WHITE else chess.square_mirror(square)
    return table[idx ^ 56]


def _king_safety(board: chess.Board, color: chess.Color) -> int:
    score = 0
    king_sq = board.king(color)
    if king_sq is None:
        return 0

    if color == chess.WHITE:
        if board.has_castling_rights(chess.WHITE):
            score -= 10
        if king_sq in (chess.G1, chess.C1):
            score += 40
    else:
        if board.has_castling_rights(chess.BLACK):
            score -= 10
        if king_sq in (chess.G8, chess.C8):
            score += 40

    if board.is_check() and board.turn == color:
        score -= 50

    for sq in chess.SquareSet(chess.BB_KING_ATTACKS[king_sq]):
        p = board.piece_at(sq)
        if p and p.color == color:
            score += 10

    return score


def _pawn_structure(board: chess.Board, color: chess.Color) -> int:
    score = 0
    pawns = board.pieces(chess.PAWN, color)
    files_with_pawns: dict[int, int] = {}

    for sq in pawns:
        f = chess.square_file(sq)
        files_with_pawns[f] = files_with_pawns.get(f, 0) + 1

    for f, count in files_with_pawns.items():
        if count > 1:
            score -= 20 * (count - 1)
        if (f - 1) not in files_with_pawns and (f + 1) not in files_with_pawns:
            score -= 15

    opp_pawns = board.pieces(chess.PAWN, not color)
    opp_files = {chess.square_file(sq) for sq in opp_pawns}

    for sq in pawns:
        f    = chess.square_file(sq)
        rank = chess.square_rank(sq)
        blocking = {f - 1, f, f + 1} & opp_files
        if not blocking:
            advancement = rank if color == chess.WHITE else (7 - rank)
            score += 20 + advancement * 10

    return score


def _mobility(board: chess.Board, color: chess.Color) -> int:
    board.turn = color
    return len(list(board.legal_moves))


def evaluate(board: chess.Board) -> int:
    if board.is_checkmate():
        return -CHECKMATE if board.turn == chess.WHITE else CHECKMATE
    if board.is_stalemate() or board.is_insufficient_material() \
            or board.can_claim_draw():
        return DRAW

    endgame = _is_endgame(board)
    score   = 0

    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None:
            continue
        val = PIECE_VALUES[piece.piece_type] + _pst_score(piece, sq, endgame)
        score += val if piece.color == chess.WHITE else -val

    score += _king_safety(board, chess.WHITE) - _king_safety(board, chess.BLACK)

    score += _pawn_structure(board, chess.WHITE) - _pawn_structure(board, chess.BLACK)

    try:
        mob_w = _mobility(board, chess.WHITE)
        mob_b = _mobility(board, chess.BLACK)
        score += (mob_w - mob_b) * 5
    except Exception:
        pass

    return score

