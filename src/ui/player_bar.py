"""
PlayerBar: Thanh thông tin người chơi trên/dưới bàn cờ (giống Chess.com, không emoji).
Hiển thị: Tên (Elo), chênh lệch lực lượng (+N), và đồng hồ đếm ngược.
"""
from __future__ import annotations

import chess
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

_START_COUNTS = {
    chess.PAWN: 8,
    chess.KNIGHT: 2,
    chess.BISHOP: 2,
    chess.ROOK: 2,
    chess.QUEEN: 1,
}
_VALS = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
_SYMBOLS = {
    chess.QUEEN: "Q",
    chess.ROOK: "R",
    chess.BISHOP: "B",
    chess.KNIGHT: "N",
    chess.PAWN: "P",
}


class PlayerBar(QWidget):
    def __init__(self, default_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(40)
        self.setStyleSheet(
            "background-color: #262421; border-radius: 6px; padding: 2px 8px;"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(10)

        self._name_lbl = QLabel(default_name)
        self._name_lbl.setFont(QFont("Arial", 11, QFont.Bold))
        self._name_lbl.setStyleSheet("color: #ffffff; background: transparent;")
        layout.addWidget(self._name_lbl)

        self._cap_lbl = QLabel("")
        self._cap_lbl.setFont(QFont("Courier New", 10, QFont.Bold))
        self._cap_lbl.setStyleSheet("color: #bababa; background: transparent;")
        layout.addWidget(self._cap_lbl, stretch=1)

        self._clock_lbl = QLabel("--:--")
        self._clock_lbl.setAlignment(Qt.AlignCenter)
        self._clock_lbl.setFixedWidth(74)
        self._clock_lbl.setFont(QFont("Courier New", 12, QFont.Bold))
        self._set_clock_style(active=False)
        layout.addWidget(self._clock_lbl)

    def set_player(self, name: str, elo: int | None = None) -> None:
        if elo is not None:
            self._name_lbl.setText(f"{name} ({elo})")
        else:
            self._name_lbl.setText(name)

    def set_clock(self, seconds_left: int | None, active: bool) -> None:
        if seconds_left is None:
            self._clock_lbl.setText("--:--")
        else:
            s = max(0, seconds_left)
            m, sec = divmod(s, 60)
            self._clock_lbl.setText(f"{m:02d}:{sec:02d}")
        self._set_clock_style(active=active, low=(seconds_left is not None and seconds_left <= 20))

    def _set_clock_style(self, active: bool, low: bool = False) -> None:
        if active:
            bg = "#922b21" if low else "#ffffff"
            fg = "#ffffff" if low else "#1e1e1e"
        else:
            bg = "#1e1d1a"
            fg = "#8b8987"
        self._clock_lbl.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 4px; padding: 3px 6px;"
        )

    def update_captured(self, board: chess.Board, side: chess.Color) -> None:
        """Hiển thị quân đối thủ bị bên `side` ăn và lợi thế điểm."""
        opp = not side
        captured_parts = []
        my_score = 0
        opp_score = 0
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            my_cnt = len(board.pieces(pt, side))
            opp_cnt = len(board.pieces(pt, opp))
            my_score += my_cnt * _VALS[pt]
            opp_score += opp_cnt * _VALS[pt]
            lost = max(0, _START_COUNTS[pt] - opp_cnt)
            if lost > 0:
                captured_parts.append(_SYMBOLS[pt] * lost)

        diff = my_score - opp_score
        diff_txt = f" (+{diff})" if diff > 0 else ""
        self._cap_lbl.setText(" ".join(captured_parts) + diff_txt)
