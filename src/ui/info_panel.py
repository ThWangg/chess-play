"""
InfoPanel: Panel điều khiển bên phải bàn cờ (chuẩn Chess.com, 3 chế độ, bảng 2 cột, không emoji).
"""
from __future__ import annotations

import chess
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class InfoPanel(QWidget):
    new_game_clicked    = Signal()
    flip_clicked        = Signal()
    undo_clicked        = Signal()
    draw_clicked        = Signal()
    resign_clicked      = Signal()
    copy_room_clicked   = Signal()
    chat_sent           = Signal(str)
    ice_restart_clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedWidth(260)
        self._setup_ui()

    def _sep(self) -> QFrame:
        f = QFrame()
        f.setFrameShape(QFrame.HLine)
        f.setFrameShadow(QFrame.Sunken)
        f.setStyleSheet("background-color: #3c3a37;")
        return f

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)
        root.setContentsMargins(12, 12, 12, 12)

        self._mode_label = QLabel("Người vs Máy")
        self._mode_label.setAlignment(Qt.AlignCenter)
        self._mode_label.setFont(QFont("Arial", 10, QFont.Bold))
        self._mode_label.setStyleSheet("color: #bababa; background: transparent;")
        self._mode_label.setWordWrap(True)
        root.addWidget(self._mode_label)

        self._turn_label = QLabel("Lượt: Trắng")
        self._turn_label.setAlignment(Qt.AlignCenter)
        self._turn_label.setFont(QFont("Arial", 12, QFont.Bold))
        self._turn_label.setStyleSheet("color: #ffffff; background: transparent;")
        root.addWidget(self._turn_label)

        self._status_label = QLabel("")
        self._status_label.setAlignment(Qt.AlignCenter)
        self._status_label.setFont(QFont("Arial", 10, QFont.Bold))
        self._status_label.setStyleSheet("color: #e74c3c; background: transparent;")
        self._status_label.setWordWrap(True)
        root.addWidget(self._status_label)

        self._sub_label = QLabel("")
        self._sub_label.setAlignment(Qt.AlignCenter)
        self._sub_label.setFont(QFont("Arial", 10))
        self._sub_label.setStyleSheet(
            "color: #81b64c; padding: 6px; background: #1e1d1a; border-radius: 5px;"
        )
        self._sub_label.setWordWrap(True)
        self._sub_label.setVisible(False)
        root.addWidget(self._sub_label)

        self._btn_copy_room = QPushButton("Sao chép mã phòng")
        self._btn_copy_room.setStyleSheet("""
            QPushButton {
                background-color: #2980b9; color: #ffffff;
                border: none; border-radius: 5px;
                padding: 6px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #3498db; }
        """)
        self._btn_copy_room.clicked.connect(self.copy_room_clicked)
        self._btn_copy_room.setVisible(False)
        root.addWidget(self._btn_copy_room)

        root.addWidget(self._sep())

        hist_label = QLabel("Biên bản nước đi")
        hist_label.setFont(QFont("Arial", 10, QFont.Bold))
        hist_label.setStyleSheet("color: #bababa; background: transparent;")
        root.addWidget(hist_label)

        self._move_table = QTableWidget(0, 3)
        self._move_table.setHorizontalHeaderLabels(["#", "Trắng", "Đen"])
        self._move_table.verticalHeader().setVisible(False)
        self._move_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._move_table.setSelectionMode(QTableWidget.NoSelection)
        self._move_table.setFocusPolicy(Qt.NoFocus)
        hdr = self._move_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Fixed)
        self._move_table.setColumnWidth(0, 34)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        self._move_table.setStyleSheet("""
            QTableWidget {
                background-color: #1e1d1a;
                color: #e6e6e6;
                gridline-color: #2f2d2a;
                font-family: 'Consolas', 'Courier New';
                font-size: 12px;
                border: none;
                border-radius: 6px;
            }
            QHeaderView::section {
                background-color: #21201d;
                color: #9e9b97;
                border: none;
                padding: 4px;
                font-size: 11px;
                font-weight: bold;
            }
        """)
        self._move_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        root.addWidget(self._move_table)

        # Khung Chat P2P trực tiếp (ẩn khi PvE, hiện khi Online P2P)
        self._chat_container = QWidget()
        chat_lay = QVBoxLayout(self._chat_container)
        chat_lay.setContentsMargins(0, 4, 0, 0)
        chat_lay.setSpacing(4)

        chat_lbl = QLabel("Chat P2P (DataChannel)")
        chat_lbl.setFont(QFont("Arial", 9, QFont.Bold))
        chat_lbl.setStyleSheet("color: #bababa; background: transparent;")
        chat_lay.addWidget(chat_lbl)

        self._chat_list = QListWidget()
        self._chat_list.setFixedHeight(96)
        self._chat_list.setFocusPolicy(Qt.NoFocus)
        self._chat_list.setWordWrap(True)
        self._chat_list.setStyleSheet("""
            QListWidget {
                background-color: #1e1d1a;
                color: #e6e6e6;
                border: none;
                border-radius: 5px;
                font-size: 11px;
                padding: 3px;
            }
        """)
        chat_lay.addWidget(self._chat_list)

        chat_row = QHBoxLayout()
        chat_row.setSpacing(4)
        self._chat_input = QLineEdit()
        self._chat_input.setPlaceholderText("Nhắn trực tiếp P2P...")
        self._chat_input.setStyleSheet("""
            QLineEdit {
                background-color: #302e2b; color: #ffffff;
                border: 1px solid #4a4743; border-radius: 4px;
                padding: 4px 6px; font-size: 11px;
            }
        """)
        self._chat_input.returnPressed.connect(self._emit_chat)
        chat_row.addWidget(self._chat_input, stretch=1)

        btn_send_chat = QPushButton("Gửi")
        btn_send_chat.setFixedWidth(48)
        btn_send_chat.setStyleSheet("""
            QPushButton {
                background-color: #81b64c; color: #ffffff;
                border: none; border-radius: 4px; padding: 5px;
                font-size: 11px; font-weight: bold;
            }
            QPushButton:hover { background-color: #95c95f; }
        """)
        btn_send_chat.clicked.connect(self._emit_chat)
        chat_row.addWidget(btn_send_chat)
        chat_lay.addLayout(chat_row)

        self._chat_container.setVisible(False)
        root.addWidget(self._chat_container)

        _BTN_GREEN = """
            QPushButton {
                background-color: #81b64c; color: #ffffff;
                border: none; border-radius: 6px;
                padding: 9px; font-size: 13px; font-weight: bold;
            }
            QPushButton:hover { background-color: #95c95f; }
            QPushButton:pressed { background-color: #6b9a3d; }
        """
        _BTN = """
            QPushButton {
                background-color: #3c3a37; color: #e6e6e6;
                border: none; border-radius: 6px;
                padding: 8px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #4d4a46; }
            QPushButton:pressed { background-color: #2b2926; }
            QPushButton:disabled { background-color: #242220; color: #666; }
        """
        _BTN_RED = """
            QPushButton {
                background-color: #922b21; color: #ffffff;
                border: none; border-radius: 6px;
                padding: 8px; font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #c0392b; }
            QPushButton:disabled { background-color: #3a201e; color: #777; }
        """

        btn_new = QPushButton("Ván mới")
        btn_new.setStyleSheet(_BTN_GREEN)
        btn_new.clicked.connect(self.new_game_clicked)
        root.addWidget(btn_new)

        row1 = QHBoxLayout()
        btn_flip = QPushButton("Lật bàn")
        btn_flip.setStyleSheet(_BTN)
        btn_flip.clicked.connect(self.flip_clicked)
        row1.addWidget(btn_flip)

        self._btn_undo = QPushButton("Hoàn tác")
        self._btn_undo.setStyleSheet(_BTN)
        self._btn_undo.clicked.connect(self.undo_clicked)
        row1.addWidget(self._btn_undo)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        self._btn_draw = QPushButton("Cầu hòa")
        self._btn_draw.setStyleSheet(_BTN)
        self._btn_draw.clicked.connect(self.draw_clicked)
        row2.addWidget(self._btn_draw)

        self._btn_resign = QPushButton("Đầu hàng")
        self._btn_resign.setStyleSheet(_BTN_RED)
        self._btn_resign.clicked.connect(self.resign_clicked)
        row2.addWidget(self._btn_resign)
        root.addLayout(row2)

        self._btn_reconnect = QPushButton("Nối lại P2P (ICE Restart)")
        self._btn_reconnect.setStyleSheet(_BTN)
        self._btn_reconnect.clicked.connect(self.ice_restart_clicked)
        self._btn_reconnect.setVisible(False)
        root.addWidget(self._btn_reconnect)

    def _emit_chat(self) -> None:
        txt = self._chat_input.text().strip()
        if txt:
            self._chat_input.clear()
            self.chat_sent.emit(txt)

    def add_chat_message(self, sender: str, text: str) -> None:
        self._chat_list.addItem(f"{sender}: {text}")
        self._chat_list.scrollToBottom()

    def clear_chat(self) -> None:
        self._chat_list.clear()

    # ── Public API ────────────────────────────────────────────────────────────
    def set_pve_mode(self, level_name: str) -> None:
        self._mode_label.setText(f"Người vs Máy | {level_name}")
        self._sub_label.setVisible(True)
        self._btn_copy_room.setVisible(False)
        self._chat_container.setVisible(False)
        self._btn_reconnect.setVisible(False)
        self._btn_undo.setVisible(True)
        self._btn_draw.setVisible(False)
        self._btn_resign.setVisible(True)
        self.set_ai_status("Máy sẵn sàng")

    def set_online_waiting(self, text: str, show_copy: bool = False) -> None:
        self._mode_label.setText("Tìm trận / Phòng bạn bè (P2P)")
        self._sub_label.setVisible(True)
        self._btn_copy_room.setVisible(show_copy)
        self._chat_container.setVisible(False)
        self._btn_reconnect.setVisible(False)
        self._btn_undo.setVisible(False)
        self._btn_draw.setVisible(False)
        self._btn_resign.setVisible(False)
        self.set_ai_status(text)

    def set_online_mode(
        self,
        room_code: str,
        opponent_name: str,
        my_color: chess.Color,
        transport: str = "Đang kết nối P2P...",
    ) -> None:
        side = "Trắng" if my_color == chess.WHITE else "Đen"
        self._mode_label.setText(
            f"Online P2P | Phòng: {room_code}\nBạn: {side} vs {opponent_name}"
        )
        self._sub_label.setVisible(True)
        self._btn_copy_room.setVisible(False)
        self._chat_container.setVisible(True)
        self._btn_reconnect.setVisible(True)
        self._btn_undo.setVisible(False)
        self._btn_draw.setVisible(True)
        self._btn_resign.setVisible(True)
        self.set_ai_status(f"Kênh: {transport}")

    def set_ai_status(self, text: str) -> None:
        self._sub_label.setStyleSheet(
            "color: #81b64c; padding: 6px; background: #1e1d1a; border-radius: 5px;"
        )
        self._sub_label.setText(text)

    def set_board_locked(self, locked: bool) -> None:
        self._btn_undo.setEnabled(not locked)

    def update_state(self, board: chess.Board) -> None:
        if not board.is_game_over():
            side = "Trắng" if board.turn == chess.WHITE else "Đen"
            self._turn_label.setText(f"Lượt: {side}")
        self._status_label.setText(self._get_status(board))

    def _get_status(self, board: chess.Board) -> str:
        if board.is_checkmate():
            winner = "Trắng" if board.turn == chess.BLACK else "Đen"
            return f"Chiếu bí! {winner} thắng."
        if board.is_stalemate():
            return "Hòa cờ (Stalemate)"
        if board.is_insufficient_material():
            return "Hòa cờ (Thiếu quân)"
        if board.is_seventyfive_moves():
            return "Hòa cờ (75 nước)"
        if board.is_fivefold_repetition():
            return "Hòa cờ (Lặp lại 5 lần)"
        if board.is_fifty_moves():
            return "Hòa cờ (50 nước)"
        if board.is_check():
            return "Chiếu tướng!"
        return ""

    def add_move(self, san: str, fullmove: int, is_white: bool) -> None:
        if is_white:
            r = self._move_table.rowCount()
            self._move_table.insertRow(r)
            num_item = QTableWidgetItem(f"{fullmove}.")
            num_item.setTextAlignment(Qt.AlignCenter)
            w_item = QTableWidgetItem(san)
            self._move_table.setItem(r, 0, num_item)
            self._move_table.setItem(r, 1, w_item)
        else:
            r = self._move_table.rowCount() - 1
            if r < 0:
                self._move_table.insertRow(0)
                r = 0
                self._move_table.setItem(0, 0, QTableWidgetItem("..."))
            self._move_table.setItem(r, 2, QTableWidgetItem(san))
        self._move_table.scrollToBottom()

    def pop_last_move(self) -> None:
        r = self._move_table.rowCount() - 1
        if r < 0:
            return
        black_item = self._move_table.item(r, 2)
        if black_item and black_item.text():
            self._move_table.setItem(r, 2, QTableWidgetItem(""))
        else:
            self._move_table.removeRow(r)

    def clear_history(self) -> None:
        self._move_table.setRowCount(0)
