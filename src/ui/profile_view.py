"""
ProfileView: Màn hình Hồ sơ người chơi & Lịch sử đấu (phong cách Chess.com, không emoji).
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import DEFAULT_SERVER_URL
from src.ui.api_client import fetch_profile, load_local_games


class ProfileView(QWidget):
    back_to_board = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server_url = DEFAULT_SERVER_URL
        self._username: str | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("Hồ sơ & Lịch sử ván đấu")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #ffffff;")
        top.addWidget(title)
        top.addStretch()

        btn_refresh = QPushButton("Làm mới")
        btn_refresh.setStyleSheet(
            "background-color: #3c3a37; color: #ffffff; border-radius: 5px; padding: 6px 14px;"
        )
        btn_refresh.clicked.connect(self.refresh)
        top.addWidget(btn_refresh)

        btn_back = QPushButton("Quay lại bàn cờ")
        btn_back.setStyleSheet(
            "background-color: #81b64c; color: #ffffff; font-weight: bold; border-radius: 5px; padding: 6px 14px;"
        )
        btn_back.clicked.connect(self.back_to_board)
        top.addWidget(btn_back)
        root.addLayout(top)

        self._stats_label = QLabel("Chế độ Khách (chưa đăng nhập). Hiển thị lịch sử cục bộ.")
        self._stats_label.setFont(QFont("Arial", 11))
        self._stats_label.setStyleSheet(
            "background-color: #262421; color: #e0e0e0; border-radius: 8px; padding: 12px;"
        )
        root.addWidget(self._stats_label)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Trắng", "Đen", "Kết quả", "Lý do", "Chế độ", "Thời gian"]
        )
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setStyleSheet("""
            QTableWidget {
                background-color: #262421;
                color: #e6e6e6;
                gridline-color: #3c3a37;
                border-radius: 8px;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #21201d;
                color: #bababa;
                padding: 6px;
                border: none;
                font-weight: bold;
            }
        """)
        root.addWidget(self._table, stretch=1)

    def set_account(self, server_url: str, username: str | None) -> None:
        self._server_url = server_url
        self._username = username
        self.refresh()

    def refresh(self) -> None:
        games: list[dict] = []
        if self._username:
            user, srv_games, err = fetch_profile(self._server_url, self._username)
            if user is not None:
                total = user["wins"] + user["losses"] + user["draws"]
                self._stats_label.setText(
                    f"Tài khoản: {user['username']}   |   Elo: {user['elo']}   |   "
                    f"Tổng trận: {total}   |   Thắng: {user['wins']}   Hòa: {user['draws']}   Thua: {user['losses']}"
                )
                games = srv_games
            else:
                self._stats_label.setText(
                    f"Tài khoản: {self._username} (Không tải được dữ liệu server: {err})"
                )
                games = load_local_games()
        else:
            self._stats_label.setText("Chế độ Khách (chưa đăng nhập). Hiển thị lịch sử ván đấu cục bộ trên máy.")
            games = load_local_games()

        self._table.setRowCount(0)
        for g in games:
            row = self._table.rowCount()
            self._table.insertRow(row)
            winner = g.get("winner", "draw")
            res_text = "1 - 0" if winner == "white" else ("0 - 1" if winner == "black" else "1/2 - 1/2")
            vals = [
                g.get("white_player", ""),
                g.get("black_player", ""),
                res_text,
                g.get("termination", ""),
                g.get("mode", ""),
                str(g.get("created_at", ""))[:16],
            ]
            for col, v in enumerate(vals):
                item = QTableWidgetItem(v)
                item.setTextAlignment(Qt.AlignCenter)
                self._table.setItem(row, col, item)
