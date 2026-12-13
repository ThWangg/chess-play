"""
GameState: Trạng thái trung tâm của một ván đấu (3 chế độ: Tìm trận Online, Người vs Máy, Tự tạo bàn đấu).
"""
from __future__ import annotations

import chess
from .constants import AiLevel, GameMode


class GameState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.mode: str = GameMode.PVE
        self.ai_level: int = AiLevel.MEDIUM
        self.human_color: chess.Color = chess.WHITE
        self.move_history: list[tuple[str, bool]] = []
        self.is_game_over: bool = False

        # Trạng thái cho Online P2P (Người vs Người / Tự tạo bàn đấu)
        self.room_code: str = ""
        self.online_color: chess.Color = chess.WHITE
        self.opponent_name: str = ""

    @property
    def is_pve(self) -> bool:
        return self.mode == GameMode.PVE

    @property
    def is_online(self) -> bool:
        return self.mode in (GameMode.ONLINE_MATCH, GameMode.ONLINE_ROOM)

    def is_my_online_turn(self, board: chess.Board) -> bool:
        return self.is_online and board.turn == self.online_color and not self.is_game_over

    @property
    def ai_color(self) -> chess.Color:
        return not self.human_color

    def is_ai_turn(self, board: chess.Board) -> bool:
        return self.is_pve and board.turn == self.ai_color and not self.is_game_over

    def add_move(self, san: str, is_white: bool) -> None:
        self.move_history.append((san, is_white))

    def undo_move(self) -> None:
        if self.move_history:
            self.move_history.pop()

    def undo_two_moves(self) -> None:
        for _ in range(min(2, len(self.move_history))):
            self.move_history.pop()

    def set_mode(
        self,
        mode: str,
        ai_level: int = AiLevel.MEDIUM,
        human_color: chess.Color = chess.WHITE,
    ) -> None:
        self.mode = mode
        self.ai_level = ai_level
        self.human_color = human_color
        self.room_code = ""
        self.opponent_name = ""
        self.move_history.clear()
        self.is_game_over = False
