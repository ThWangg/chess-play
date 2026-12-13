from __future__ import annotations

import chess

from src.core.constants import AiLevel
from src.ai.minimax     import find_move_minimax
from src.ai.alpha_beta  import find_move_alphabeta
from src.ai.negascout   import find_move_iddfs


def get_best_move(board: chess.Board, level: int) -> chess.Move | None:
    working_board = board.copy()

    if level == AiLevel.BEGINNER:
        return find_move_minimax(working_board, level=1)

    if level == AiLevel.EASY:
        return find_move_minimax(working_board, level=2)

    if level == AiLevel.MEDIUM:
        return find_move_alphabeta(
            working_board,
            depth=AiLevel.DEPTH[AiLevel.MEDIUM],
            use_q=False,
        )

    if level == AiLevel.HARD:
        return find_move_alphabeta(
            working_board,
            depth=AiLevel.DEPTH[AiLevel.HARD],
            use_q=True,
        )

    if level == AiLevel.EXPERT:
        return find_move_iddfs(
            working_board,
            max_depth=AiLevel.DEPTH[AiLevel.EXPERT],
            time_limit=AiLevel.TIME_LIMIT[AiLevel.EXPERT],
        )

    return find_move_alphabeta(working_board, depth=3)

