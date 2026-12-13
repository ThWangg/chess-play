from __future__ import annotations

import chess
from src.core.constants import PIECE_VALUES, KILLER_SLOTS


def _mvv_lva(board: chess.Board, move: chess.Move) -> int:
    if not board.is_capture(move):
        return 0
    victim_sq = move.to_square
    if board.is_en_passant(move):
        return 10_000 + PIECE_VALUES[chess.PAWN] * 10 - PIECE_VALUES[chess.PAWN]

    victim   = board.piece_type_at(victim_sq) or chess.PAWN
    attacker = board.piece_type_at(move.from_square) or chess.PAWN
    return 10_000 + PIECE_VALUES[victim] * 10 - PIECE_VALUES[attacker]


class KillerTable:
    def __init__(self, max_depth: int = 32) -> None:
        self._table: list[list[chess.Move | None]] = [
            [None] * KILLER_SLOTS for _ in range(max_depth)
        ]

    def store(self, move: chess.Move, depth: int) -> None:
        if depth >= len(self._table):
            return
        slot = self._table[depth]
        if move not in slot:
            slot[1] = slot[0]
            slot[0] = move

    def is_killer(self, move: chess.Move, depth: int) -> bool:
        if depth >= len(self._table):
            return False
        return move in self._table[depth]

    def score(self, move: chess.Move, depth: int) -> int:
        if not self.is_killer(move, depth):
            return 0
        idx = self._table[depth].index(move)
        return 8_000 - idx * 100


class HistoryTable:
    def __init__(self) -> None:
        self._table: list[list[int]] = [[0] * 64 for _ in range(64)]

    def update(self, move: chess.Move, depth: int) -> None:
        self._table[move.from_square][move.to_square] += depth * depth

    def score(self, move: chess.Move) -> int:
        return self._table[move.from_square][move.to_square]

    def normalize(self) -> None:
        for row in self._table:
            for i in range(64):
                row[i] >>= 1


def order_moves(
    board:   chess.Board,
    moves:   list[chess.Move],
    depth:   int            = 0,
    killers: KillerTable  | None = None,
    history: HistoryTable | None = None,
    pv_move: chess.Move   | None = None,
) -> list[chess.Move]:
    def _score(move: chess.Move) -> int:
        if pv_move and move == pv_move:
            return 200_000

        if board.is_capture(move):
            return 100_000 + _mvv_lva(board, move)

        if move.promotion == chess.QUEEN:
            return 90_000
        if move.promotion:
            return 50_000

        if killers:
            k = killers.score(move, depth)
            if k:
                return k

        if history:
            return history.score(move)

        return 0

    return sorted(moves, key=_score, reverse=True)

