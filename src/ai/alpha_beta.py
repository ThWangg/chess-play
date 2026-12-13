from __future__ import annotations

import chess

from src.core.constants import INF, CHECKMATE, QDEPTH_MAX
from src.ai.evaluator import evaluate
from src.ai.move_ordering import KillerTable, HistoryTable, order_moves


def _quiescence(
    board:   chess.Board,
    alpha:   int,
    beta:    int,
    qdepth:  int,
) -> int:
    turn_factor = 1 if board.turn == chess.WHITE else -1
    stand_pat   = evaluate(board) * turn_factor

    if stand_pat >= beta:
        return beta
    if stand_pat > alpha:
        alpha = stand_pat

    if qdepth <= 0:
        return alpha

    captures = [m for m in board.legal_moves if board.is_capture(m)]
    captures = order_moves(board, captures)

    for move in captures:
        board.push(move)
        score = -_quiescence(board, -beta, -alpha, qdepth - 1)
        board.pop()

        if score >= beta:
            return beta
        if score > alpha:
            alpha = score

    return alpha


def _negamax(
    board:    chess.Board,
    depth:    int,
    alpha:    int,
    beta:     int,
    killers:  KillerTable,
    history:  HistoryTable,
    use_q:    bool,
    pv_move:  chess.Move | None = None,
) -> int:
    if board.is_game_over():
        if board.is_checkmate():
            return -(CHECKMATE - 50)
        return 0

    if depth == 0:
        if use_q:
            return _quiescence(board, alpha, beta, QDEPTH_MAX)
        turn_factor = 1 if board.turn == chess.WHITE else -1
        return evaluate(board) * turn_factor

    legal   = list(board.legal_moves)
    ordered = order_moves(board, legal, depth, killers, history, pv_move)

    best = -INF
    for move in ordered:
        board.push(move)
        score = -_negamax(board, depth - 1, -beta, -alpha,
                          killers, history, use_q)
        board.pop()

        if score > best:
            best = score

        if score >= beta:
            if not board.is_capture(move):
                killers.store(move, depth)
                history.update(move, depth)
            return beta

        if score > alpha:
            alpha = score

    return best


def find_move_alphabeta(
    board:    chess.Board,
    depth:    int,
    use_q:    bool = False,
    killers:  KillerTable  | None = None,
    history:  HistoryTable | None = None,
    pv_move:  chess.Move   | None = None,
) -> chess.Move | None:
    legal = list(board.legal_moves)
    if not legal:
        return None

    _killers = killers or KillerTable()
    _history = history or HistoryTable()

    best_move  = legal[0]
    best_score = -INF
    alpha      = -INF
    beta       =  INF

    ordered = order_moves(board, legal, depth, _killers, _history, pv_move)

    for move in ordered:
        board.push(move)
        score = -_negamax(board, depth - 1, -beta, -alpha,
                          _killers, _history, use_q)
        board.pop()

        if score > best_score:
            best_score = score
            best_move  = move

        if score > alpha:
            alpha = score

    return best_move

