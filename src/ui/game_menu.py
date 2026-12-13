"""
GameMenuDialog: Chọn đúng 3 chế độ chơi (chuẩn Chess.com, ẩn link Server, không emoji):
1. Người vs Người (Tìm trận tự động Online P2P)
2. Người vs Máy (PvE)
3. Tự tạo bàn đấu (Phòng riêng bạn bè Online P2P)
"""
from __future__ import annotations

import chess
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import AiLevel, DEFAULT_SERVER_URL, GameMode

_DIALOG_STYLE = """
QDialog { background-color: #262421; color: #e6e6e6; }
QLabel { color: #e6e6e6; background: transparent; }
QRadioButton { color: #e6e6e6; font-size: 13px; spacing: 8px; background: transparent; }
QRadioButton::indicator { width: 16px; height: 16px; }
QComboBox, QLineEdit {
    background-color: #302e2b;
    color: #ffffff;
    border: 1px solid #4a4743;
    border-radius: 5px;
    padding: 5px 10px;
    font-size: 13px;
    min-height: 28px;
}
QComboBox QAbstractItemView {
    background-color: #302e2b;
    color: #ffffff;
    selection-background-color: #81b64c;
}
QDialogButtonBox QPushButton {
    background-color: #81b64c;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-size: 13px;
    font-weight: bold;
    min-width: 90px;
}
QDialogButtonBox QPushButton:hover { background-color: #95c95f; }
"""


class GameMenuDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        default_name: str = "Player",
    ) -> None:
        super().__init__(parent)
        self._default_name = default_name
        self.setWindowTitle("Bắt đầu ván mới")
        self.setModal(True)
        self.setMinimumWidth(390)
        self.setStyleSheet(_DIALOG_STYLE)
        self._setup_ui()

    def _sep(self) -> QFrame:
        f = QFrame()
        f.setFrameShape(QFrame.HLine)
        f.setFrameShadow(QFrame.Sunken)
        f.setStyleSheet("background-color: #3c3a37;")
        return f

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(22, 18, 22, 18)

        title = QLabel("Chọn Chế Độ Chơi")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont("Arial", 15, QFont.Bold))
        root.addWidget(title)
        root.addWidget(self._sep())

        mode_label = QLabel("Chế độ:")
        mode_label.setFont(QFont("Arial", 11, QFont.Bold))
        root.addWidget(mode_label)

        self._rb_match = QRadioButton("Người vs Người (Tìm trận tự động)")
        self._rb_pve   = QRadioButton("Người vs Máy")
        self._rb_room  = QRadioButton("Tự tạo bàn đấu (Chơi với bạn bè)")
        self._rb_match.setChecked(True)

        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self._rb_match)
        self._mode_group.addButton(self._rb_pve)
        self._mode_group.addButton(self._rb_room)
        root.addWidget(self._rb_match)
        root.addWidget(self._rb_pve)
        root.addWidget(self._rb_room)

        # Thời gian mỗi bên
        t_lbl = QLabel("Thời gian mỗi bên:")
        t_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        root.addWidget(t_lbl)
        self._time_combo = QComboBox()
        self._time_combo.addItem("Không giới hạn", userData=0)
        self._time_combo.addItem("10 phút (Rapid)", userData=600)
        self._time_combo.addItem("5 phút (Blitz)", userData=300)
        self._time_combo.addItem("3 phút (Blitz)", userData=180)
        self._time_combo.setCurrentIndex(1)
        root.addWidget(self._time_combo)

        root.addWidget(self._sep())

        # Section 1: Tìm trận nhanh (Online Match)
        self._match_section = QWidget()
        m_lay = QVBoxLayout(self._match_section)
        m_lay.setContentsMargins(0, 0, 0, 0)
        m_lay.setSpacing(6)
        m_desc = QLabel("Hệ thống tự tìm đối thủ ngẫu nhiên và ghép nối trực tiếp P2P.")
        m_desc.setStyleSheet("color: #bababa; font-size: 12px;")
        m_desc.setWordWrap(True)
        m_lay.addWidget(m_desc)
        root.addWidget(self._match_section)

        # Section 2: Người vs Máy (PvE)
        self._ai_section = QWidget()
        ai_layout = QVBoxLayout(self._ai_section)
        ai_layout.setContentsMargins(0, 0, 0, 0)
        ai_layout.setSpacing(8)

        level_label = QLabel("Cấp độ AI:")
        level_label.setFont(QFont("Arial", 11, QFont.Bold))
        ai_layout.addWidget(level_label)

        self._level_combo = QComboBox()
        for lvl, name in AiLevel.LABELS.items():
            self._level_combo.addItem(name, userData=lvl)
        self._level_combo.setCurrentIndex(2)
        ai_layout.addWidget(self._level_combo)

        color_label = QLabel("Cầm quân:")
        color_label.setFont(QFont("Arial", 11, QFont.Bold))
        ai_layout.addWidget(color_label)

        color_row = QHBoxLayout()
        self._rb_white = QRadioButton("Trắng (đi trước)")
        self._rb_black = QRadioButton("Đen")
        self._rb_white.setChecked(True)
        self._color_group = QButtonGroup(self)
        self._color_group.addButton(self._rb_white)
        self._color_group.addButton(self._rb_black)
        color_row.addWidget(self._rb_white)
        color_row.addWidget(self._rb_black)
        ai_layout.addLayout(color_row)
        root.addWidget(self._ai_section)

        # Section 3: Tự tạo bàn đấu (Friend Room)
        self._room_section = QWidget()
        r_layout = QVBoxLayout(self._room_section)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(8)

        act_lbl = QLabel("Tùy chọn bàn đấu:")
        act_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        r_layout.addWidget(act_lbl)

        self._rb_create = QRadioButton("Tạo phòng mới (lấy mã 6 ký tự gửi bạn bè)")
        self._rb_join = QRadioButton("Nhập mã phòng của bạn bè")
        self._rb_create.setChecked(True)
        self._room_act_group = QButtonGroup(self)
        self._room_act_group.addButton(self._rb_create)
        self._room_act_group.addButton(self._rb_join)
        r_layout.addWidget(self._rb_create)
        r_layout.addWidget(self._rb_join)

        self._room_code_input = QLineEdit()
        self._room_code_input.setPlaceholderText("Nhập mã phòng (VD: A1B2C3)...")
        self._room_code_input.setMaxLength(8)
        self._room_code_input.setVisible(False)
        r_layout.addWidget(self._room_code_input)
        self._rb_join.toggled.connect(self._room_code_input.setVisible)

        root.addWidget(self._room_section)
        root.addWidget(self._sep())

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("Bắt đầu")
        btns.button(QDialogButtonBox.Cancel).setText("Hủy")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)

        self._rb_match.toggled.connect(self._on_mode_changed)
        self._rb_pve.toggled.connect(self._on_mode_changed)
        self._rb_room.toggled.connect(self._on_mode_changed)
        self._on_mode_changed(True)

    def _on_mode_changed(self, _checked: bool) -> None:
        self._match_section.setVisible(self._rb_match.isChecked())
        self._ai_section.setVisible(self._rb_pve.isChecked())
        self._room_section.setVisible(self._rb_room.isChecked())
        self.adjustSize()

    @property
    def selected_mode(self) -> str:
        if self._rb_pve.isChecked():
            return GameMode.PVE
        if self._rb_room.isChecked():
            return GameMode.ONLINE_ROOM
        return GameMode.ONLINE_MATCH

    @property
    def selected_level(self) -> int:
        return int(self._level_combo.currentData())

    @property
    def human_color(self) -> chess.Color:
        return chess.WHITE if self._rb_white.isChecked() else chess.BLACK

    @property
    def time_seconds(self) -> int:
        return int(self._time_combo.currentData())

    @property
    def online_server_url(self) -> str:
        return DEFAULT_SERVER_URL

    @property
    def online_player_name(self) -> str:
        return self._default_name

    @property
    def online_action(self) -> str:
        if self._rb_match.isChecked():
            return "quick"
        if self._rb_join.isChecked():
            return "join"
        return "create"

    @property
    def online_room_code(self) -> str:
        return self._room_code_input.text().strip().upper()
