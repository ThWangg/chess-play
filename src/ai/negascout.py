from __future__ import annotations

import time
import chess

from src.core.constants import INF, CHECKMATE, QDEPTH_MAX
from src.ai.evaluator import evaluate
from src.ai.move_ordering import KillerTable, HistoryTable, order_moves


class _SearchContext:
    def __init__(self, time_limit: float) -> None:
        self.deadline    = time.monotonic() + time_limit
        self.cancelled   = False
        self.killers     = KillerTable(max_depth=64)
        self.history     = HistoryTable()
        self.nodes       = 0

    def check_time(self) -> bool:
        if self.nodes % 2048 == 0:
            if time.monotonic() >= self.deadline:
                self.cancelled = True
        return self.cancelled


def _quiescence(board: chess.Board, alpha: int, beta: int, qdepth: int) -> int:
    turn_factor = 1 if board.turn == chess.WHITE else -1
    stand_pat   = evaluate(board) * turn_factor

    if stand_pat >= beta:
        return beta
    if stand_pat > alpha:
        alpha = stand_pat
    if qdepth <= 0:
        return alpha

    captures = [m for m in board.legal_moves if board.is_capture(m)]
    for move in order_moves(board, captures):
        board.push(move)
        score = -_quiescence(board, -beta, -alpha, qdepth - 1)
        board.pop()
        if score >= beta:
            return beta
        if score > alpha:
            alpha = score

    return alpha


def _negascout(
    board:   chess.Board,
    depth:   int,
    alpha:   int,
    beta:    int,
    ctx:     _SearchContext,
    pv_move: chess.Move | None = None,
) -> int:
    ctx.nodes += 1

    if ctx.check_time():
        return 0

    if board.is_game_over():
        if board.is_checkmate():
            return -(CHECKMATE - depth)
        return 0

    if depth == 0:
        return _quiescence(board, alpha, beta, QDEPTH_MAX)

    legal   = list(board.legal_moves)
    ordered = order_moves(board, legal, depth, ctx.killers, ctx.history, pv_move)

    is_pv_node = True

    for move in ordered:
        board.push(move)

        if is_pv_node:
            score = -_negascout(board, depth - 1, -beta, -alpha, ctx)
        else:
            score = -_negascout(board, depth - 1, -alpha - 1, -alpha, ctx)
            if alpha < score < beta:
                score = -_negascout(board, depth - 1, -beta, -score, ctx)

        board.pop()

        if ctx.cancelled:
            return 0

        if score >= beta:
            if not board.is_capture(move):
                ctx.killers.store(move, depth)
                ctx.history.update(move, depth)
            return beta

        if score > alpha:
            alpha      = score
            is_pv_node = False

    return alpha


def find_move_iddfs(
    board:      chess.Board,
    max_depth:  int   = 10,
    time_limit: float = 3.0,
) -> chess.Move | None:
    legal = list(board.legal_moves)
    if not legal:
        return None
    if len(legal) == 1:
        return legal[0]

    ctx      = _SearchContext(time_limit)
    best_move: chess.Move = legal[0]
    pv_move:  chess.Move | None = None

    for depth in range(1, max_depth + 1):
        if ctx.cancelled:
            break

        depth_best_move  = best_move
        depth_best_score = -INF
        alpha            = -INF
        beta             =  INF

        ordered = order_moves(board, legal, depth,
                              ctx.killers, ctx.history, pv_move)

        for move in ordered:
            if ctx.cancelled:
                break
            board.push(move)
            score = -_negascout(board, depth - 1, -beta, -alpha, ctx, None)
            board.pop()

            if score > depth_best_score:
                depth_best_score = score
                depth_best_move  = move

            if score > alpha:
                alpha   = score
                pv_move = move

        if not ctx.cancelled:
            best_move = depth_best_move

    ctx.history.normalize()
    return best_move

