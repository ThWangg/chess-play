from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import DEFAULT_SERVER_URL
from src.ui.api_client import fetch_profile, update_profile_account
from src.ui.notifications import (
    AsyncTaskThread,
    PlayerProfileDialog,
    build_avatar_pixmap,
    encode_image_to_avatar_b64,
    format_mode_vi,
    format_termination_vi,
    show_toast,
    show_warning,
)


class ProfileView(QWidget):
    back_to_board = Signal()
    profile_updated = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server_url = DEFAULT_SERVER_URL
        self._username: str | None = None
        self._current_user: dict | None = None
        self._pending_avatar_b64: str | None = None
        self._games_cache: list[dict] = []
        self._req_seq = 0
        self._active_threads: list[AsyncTaskThread] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: #302e2b; color: #e6e6e6;")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("Hồ sơ và lịch sử ván đấu")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #ffffff;")
        top.addWidget(title)
        top.addStretch()

        self._btn_refresh = QPushButton("Làm mới")
        self._btn_refresh.setCursor(Qt.PointingHandCursor)
        self._btn_refresh.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
            "QPushButton:disabled { background-color: #242220; color: #888888; }"
        )
        self._btn_refresh.clicked.connect(self.refresh)
        top.addWidget(self._btn_refresh)

        btn_back = QPushButton("Quay lại bàn cờ")
        btn_back.setCursor(Qt.PointingHandCursor)
        btn_back.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "font-weight: bold; border-radius: 6px; padding: 7px 14px; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_back.clicked.connect(self.back_to_board)
        top.addWidget(btn_back)
        root.addLayout(top)

        profile_card = QFrame()
        profile_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        pc_lay = QHBoxLayout(profile_card)
        pc_lay.setContentsMargins(16, 16, 16, 16)
        pc_lay.setSpacing(18)

        av_col = QVBoxLayout()
        av_col.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        av_col.setSpacing(8)

        self._avatar_lbl = QLabel()
        self._avatar_lbl.setFixedSize(78, 78)
        self._avatar_lbl.setStyleSheet("border: none; background: transparent;")
        av_col.addWidget(self._avatar_lbl, alignment=Qt.AlignCenter)

        btn_avatar = QPushButton("Đổi ảnh đại diện")
        btn_avatar.setCursor(Qt.PointingHandCursor)
        btn_avatar.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 6px 10px; font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_avatar.clicked.connect(self._pick_avatar)
        av_col.addWidget(btn_avatar)
        pc_lay.addLayout(av_col)

        form_col = QVBoxLayout()
        form_col.setSpacing(8)

        self._uname_lbl = QLabel("Tài khoản")
        self._uname_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        self._uname_lbl.setStyleSheet("color: #bababa; border: none; background: transparent;")
        form_col.addWidget(self._uname_lbl)

        input_style = (
            "QLineEdit { background-color: #302e2b; color: #ffffff; border: 1px solid #4a4743; "
            "border-radius: 5px; padding: 7px 10px; font-size: 12px; }"
            "QLineEdit:focus { border: 1px solid #81b64c; }"
        )

        self._disp_edit = QLineEdit()
        self._disp_edit.setPlaceholderText("Tên hiển thị")
        self._disp_edit.setStyleSheet(input_style)
        form_col.addWidget(self._disp_edit)

        self._bio_edit = QLineEdit()
        self._bio_edit.setPlaceholderText("Giới thiệu ngắn")
        self._bio_edit.setStyleSheet(input_style)
        form_col.addWidget(self._bio_edit)

        save_row = QHBoxLayout()
        btn_save = QPushButton("Lưu hồ sơ")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 7px 16px; font-size: 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_save.clicked.connect(self._save_profile)
        save_row.addWidget(btn_save)
        save_row.addStretch()
        form_col.addLayout(save_row)
        pc_lay.addLayout(form_col, stretch=1)

        stats_col = QHBoxLayout()
        stats_col.setSpacing(8)
        self._stat_labels: dict[str, QLabel] = {}
        for key, caption, color in (
            ("elo", "Elo", "#81b64c"),
            ("wins", "Thắng", "#ffffff"),
            ("draws", "Hòa", "#bababa"),
            ("losses", "Thua", "#e74c3c"),
        ):
            box = QFrame()
            box.setFixedSize(78, 72)
            box.setStyleSheet("background-color: #1e1d1a; border: none; border-radius: 6px;")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(4, 8, 4, 8)
            bl.setSpacing(2)
            val_lbl = QLabel("0")
            val_lbl.setAlignment(Qt.AlignCenter)
            val_lbl.setFont(QFont("Arial", 15, QFont.Bold))
            val_lbl.setStyleSheet(f"color: {color}; border: none; background: transparent;")
            cap_lbl = QLabel(caption)
            cap_lbl.setAlignment(Qt.AlignCenter)
            cap_lbl.setFont(QFont("Arial", 10))
            cap_lbl.setStyleSheet("color: #9e9b97; border: none; background: transparent;")
            bl.addWidget(val_lbl)
            bl.addWidget(cap_lbl)
            stats_col.addWidget(box)
            self._stat_labels[key] = val_lbl

        pc_lay.addLayout(stats_col)
        root.addWidget(profile_card)

        hist_row = QHBoxLayout()
        hist_lbl = QLabel("Lịch sử ván đấu")
        hist_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        hist_lbl.setStyleSheet("color: #ffffff;")
        hist_row.addWidget(hist_lbl)
        hist_row.addStretch()

        btn_view_opp = QPushButton("Xem hồ sơ đối thủ")
        btn_view_opp.setCursor(Qt.PointingHandCursor)
        btn_view_opp.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 6px 12px; font-size: 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_view_opp.clicked.connect(self._open_opponent_profile)
        hist_row.addWidget(btn_view_opp)
        root.addLayout(hist_row)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Trắng", "Đen", "Kết quả", "Lý do", "Chế độ", "Thời gian"]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setSelectionMode(QTableWidget.SingleSelection)
        self._table.cellDoubleClicked.connect(lambda _r, _c: self._open_opponent_profile())
        self._table.setStyleSheet("""
            QTableWidget {
                background-color: #262421;
                color: #e6e6e6;
                gridline-color: #3c3a37;
                border: 1px solid #3c3a37;
                border-radius: 8px;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #21201d;
                color: #bababa;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
        """)
        root.addWidget(self._table, stretch=1)

    def set_account(self, server_url: str, username: str | None) -> None:
        self._server_url = server_url
        self._username = username
        self._pending_avatar_b64 = None
        self.refresh()

    def _pick_avatar(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn ảnh đại diện",
            "",
            "Ảnh (*.png *.jpg *.jpeg *.webp)",
        )
        if not path:
            return
        b64 = encode_image_to_avatar_b64(path, size=128)
        if not b64:
            show_warning(self, "Ảnh không hợp lệ", "Không thể đọc tệp ảnh đã chọn.")
            return
        self._pending_avatar_b64 = b64
        disp = self._disp_edit.text().strip() or (self._username or "N")
        self._avatar_lbl.setPixmap(build_avatar_pixmap(b64, disp, 78))

    def _save_profile(self) -> None:
        if not self._username:
            return
        disp = self._disp_edit.text().strip()
        bio = self._bio_edit.text().strip()
        if not disp:
            show_warning(self, "Thiếu thông tin", "Tên hiển thị không được để trống.")
            return
        user, err = update_profile_account(
            self._server_url,
            self._username,
            disp,
            bio,
            avatar_b64=self._pending_avatar_b64,
        )
        if err or user is None:
            show_warning(self, "Không thể lưu hồ sơ", err or "Lỗi kết nối Server.")
            return
        self._current_user = user
        self._pending_avatar_b64 = None
        self._apply_user_card(user)
        self.profile_updated.emit(user)
        show_toast(self, "Đã cập nhật hồ sơ thành công", "success")

    def _apply_user_card(self, user: dict) -> None:
        disp = user.get("display_name") or user.get("username") or ""
        self._uname_lbl.setText(f"Tài khoản: {user.get('username', '')}")
        self._disp_edit.setText(disp)
        self._bio_edit.setText(user.get("bio", ""))
        self._avatar_lbl.setPixmap(build_avatar_pixmap(user.get("avatar_b64", ""), disp, 78))
        self._stat_labels["elo"].setText(str(user.get("elo", 1200)))
        self._stat_labels["wins"].setText(str(user.get("wins", 0)))
        self._stat_labels["draws"].setText(str(user.get("draws", 0)))
        self._stat_labels["losses"].setText(str(user.get("losses", 0)))

    def _run_async(self, fn, callback, *args, **kwargs) -> None:
        t = AsyncTaskThread(fn, *args, parent=self, **kwargs)

        def _done(res) -> None:
            if t in self._active_threads:
                self._active_threads.remove(t)
            t.deleteLater()
            callback(res)

        t.completed.connect(_done)
        self._active_threads.append(t)
        t.start()

    def refresh(self) -> None:
        if not self._username:
            self._table.setRowCount(0)
            return
        self._req_seq += 1
        seq = self._req_seq
        self._btn_refresh.setEnabled(False)
        self._btn_refresh.setText("Đang tải...")

        def _done(result) -> None:
            if seq != self._req_seq:
                return
            self._btn_refresh.setEnabled(True)
            self._btn_refresh.setText("Làm mới")
            user, srv_games, err = result
            if user is None:
                show_warning(self, "Không tải được hồ sơ", err or "Không thể kết nối Server.")
                return

            self._current_user = user
            self._pending_avatar_b64 = None
            self._games_cache = srv_games
            self._apply_user_card(user)
            self.profile_updated.emit(user)

            self._table.setUpdatesEnabled(False)
            self._table.setRowCount(0)
            for g in srv_games:
                row = self._table.rowCount()
                self._table.insertRow(row)
                winner = g.get("winner", "draw")
                res_text = "Trắng thắng" if winner == "white" else ("Đen thắng" if winner == "black" else "Hòa")
                vals = [
                    g.get("white_player", ""),
                    g.get("black_player", ""),
                    res_text,
                    format_termination_vi(g.get("termination", "")),
                    format_mode_vi(g.get("mode", "")),
                    str(g.get("created_at", ""))[:16].replace("T", " "),
                ]
                for col, v in enumerate(vals):
                    item = QTableWidgetItem(v)
                    item.setTextAlignment(Qt.AlignCenter)
                    self._table.setItem(row, col, item)
            self._table.setUpdatesEnabled(True)

        self._run_async(fetch_profile, _done, self._server_url, self._username)

    def _open_opponent_profile(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            show_toast(self, "Vui lòng chọn một ván đấu để xem hồ sơ đối thủ", "warning")
            return
        g = self._games_cache[row]
        w_name = g.get("white_player", "")
        b_name = g.get("black_player", "")
        target = b_name if w_name == self._username else w_name
        if not target:
            return

        def _done(result) -> None:
            user, games, err = result
            if user is None:
                show_warning(self, "Không tải được hồ sơ", err or "Không tìm thấy thông tin đối thủ.")
                return
            PlayerProfileDialog(user, self, games=games).exec()

        self._run_async(fetch_profile, _done, self._server_url, target)
