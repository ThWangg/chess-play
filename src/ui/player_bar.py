from __future__ import annotations

import chess
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from src.ui.notifications import build_avatar_pixmap, build_bot_avatar_pixmap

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
    chess.QUEEN: "H",
    chess.ROOK: "X",
    chess.BISHOP: "T",
    chess.KNIGHT: "M",
    chess.PAWN: "C",
}


class PlayerBar(QWidget):
    profile_clicked = Signal()

    def __init__(self, default_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("playerBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(46)
        self.setStyleSheet(
            "QWidget#playerBar { background-color: #262421; border-radius: 6px; }"
        )
        self._clickable = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)

        self._avatar_lbl = QLabel()
        self._avatar_lbl.setFixedSize(32, 32)
        self._avatar_lbl.setAlignment(Qt.AlignCenter)
        self._avatar_lbl.setStyleSheet("padding: 0px; margin: 0px; border: none; background: transparent;")
        self._avatar_lbl.setPixmap(build_avatar_pixmap("", default_name, 32))
        layout.addWidget(self._avatar_lbl)

        self._name_btn = QPushButton(default_name)
        self._name_btn.setFlat(True)
        self._name_btn.setFont(QFont("Arial", 11, QFont.Bold))
        self._name_btn.setStyleSheet(
            "QPushButton { color: #ffffff; background: transparent; border: none; "
            "text-align: left; padding: 2px 4px; }"
        )
        self._name_btn.clicked.connect(self._on_name_clicked)
        layout.addWidget(self._name_btn)

        self._cap_lbl = QLabel("")
        self._cap_lbl.setFont(QFont("Courier New", 10, QFont.Bold))
        self._cap_lbl.setStyleSheet("color: #bababa; background: transparent;")
        layout.addWidget(self._cap_lbl, stretch=1)

        self._elo_lbl = QLabel("Elo 1200")
        self._elo_lbl.setAlignment(Qt.AlignCenter)
        self._elo_lbl.setFixedWidth(86)
        self._elo_lbl.setFont(QFont("Courier New", 11, QFont.Bold))
        self._elo_lbl.setStyleSheet(
            "background-color: #1e1d1a; color: #81b64c; border: 1px solid #3c3a37; "
            "border-radius: 4px; padding: 3px 6px;"
        )
        layout.addWidget(self._elo_lbl)

        self._clock_lbl = QLabel("--:--")
        self._clock_lbl.setAlignment(Qt.AlignCenter)
        self._clock_lbl.setFixedWidth(74)
        self._clock_lbl.setFont(QFont("Courier New", 12, QFont.Bold))
        self._set_clock_style(active=False)
        layout.addWidget(self._clock_lbl)

    def _on_name_clicked(self) -> None:
        if self._clickable:
            self.profile_clicked.emit()

    def mousePressEvent(self, event) -> None:
        if self._clickable and event.position().x() < self._elo_lbl.x():
            self.profile_clicked.emit()
        super().mousePressEvent(event)

    def set_player(
        self,
        name: str,
        elo: int | None = None,
        avatar_b64: str = "",
        clickable: bool = False,
        is_bot: bool = False,
    ) -> None:
        self._clickable = clickable
        self._name_btn.setText(name)
        if is_bot:
            self._avatar_lbl.setPixmap(build_bot_avatar_pixmap(32))
        else:
            self._avatar_lbl.setPixmap(build_avatar_pixmap(avatar_b64, name, 32))
        if clickable:
            self._name_btn.setCursor(Qt.PointingHandCursor)
            self._avatar_lbl.setCursor(Qt.PointingHandCursor)
            self._name_btn.setStyleSheet(
                "QPushButton { color: #ffffff; background: transparent; border: none; "
                "text-align: left; padding: 2px 4px; }"
                "QPushButton:hover { color: #81b64c; }"
            )
        else:
            self._name_btn.setCursor(Qt.ArrowCursor)
            self._avatar_lbl.setCursor(Qt.ArrowCursor)
            self._name_btn.setStyleSheet(
                "QPushButton { color: #ffffff; background: transparent; border: none; "
                "text-align: left; padding: 2px 4px; }"
            )

        if elo is not None:
            self._elo_lbl.setText(f"Elo {elo}")
        else:
            self._elo_lbl.setText("Elo --")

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
        diff_txt = f" Hơn {diff}" if diff > 0 else ""
        self._cap_lbl.setText(" ".join(captured_parts) + diff_txt)
