from __future__ import annotations

import base64

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRectF, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

_TERMINATION_VI = {
    "checkmate": "Chiếu bí",
    "resign": "Đầu hàng",
    "timeout": "Hết giờ",
    "opponent left": "Đối thủ rời phòng",
    "draw by agreement": "Thỏa thuận hòa",
    "stalemate": "Hết nước đi",
    "insufficient material": "Thiếu lực lượng",
    "seventyfive moves": "Luật 75 nước",
    "fivefold repetition": "Lặp thế cờ 5 lần",
    "fifty moves": "Luật 50 nước",
    "threefold repetition": "Lặp thế cờ 3 lần",
    "draw": "Hòa cờ",
    "finished": "Kết thúc",
}

_MODE_VI = {
    "online_match": "Đấu trực tuyến",
    "online_room": "Phòng riêng",
    "online": "Trực tuyến",
    "pve": "Đấu với máy",
}


def format_termination_vi(term: str) -> str:
    key = (term or "").strip().lower()
    return _TERMINATION_VI.get(key, term or "Kết thúc")


def format_mode_vi(mode: str) -> str:
    key = (mode or "").strip().lower()
    return _MODE_VI.get(key, mode or "Trực tuyến")


def build_avatar_pixmap(avatar_b64: str, fallback_name: str, size: int = 36) -> QPixmap:
    out = QPixmap(size, size)
    out.fill(Qt.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    painter.setClipPath(path)

    src = QPixmap()
    loaded = False
    if avatar_b64:
        try:
            raw = base64.b64decode(avatar_b64)
            loaded = src.loadFromData(raw)
        except Exception:
            loaded = False

    if loaded and not src.isNull():
        scaled = src.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x = (scaled.width() - size) // 2
        y = (scaled.height() - size) // 2
        painter.drawPixmap(0, 0, scaled, x, y, size, size)
    else:
        s = float(size)
        painter.fillRect(0, 0, size, size, QColor("#4e4c49"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#cfcdc9"))

        head_r = s * 0.19
        painter.drawEllipse(QRectF(s * 0.50 - head_r, s * 0.18, head_r * 2.0, head_r * 2.0))

        body_rx = s * 0.34
        body_ry = s * 0.27
        painter.drawEllipse(QRectF(s * 0.50 - body_rx, s * 0.62, body_rx * 2.0, body_ry * 2.0))

    painter.end()
    return out


def build_bot_avatar_pixmap(size: int = 32) -> QPixmap:
    out = QPixmap(size, size)
    out.fill(Qt.transparent)

    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)

    clip = QPainterPath()
    clip.addEllipse(0, 0, size, size)
    painter.setClipPath(clip)
    painter.fillRect(0, 0, size, size, QColor("#3c3a37"))

    s = float(size)
    # Antenna
    pen = QPen(QColor("#e6e6e6"), max(1.4, s * 0.06))
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.drawLine(int(s * 0.50), int(s * 0.18), int(s * 0.50), int(s * 0.30))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#81b64c"))
    r_tip = s * 0.075
    painter.drawEllipse(QRectF(s * 0.50 - r_tip, s * 0.12, r_tip * 2, r_tip * 2))

    # Robot head
    painter.setBrush(QColor("#e6e6e6"))
    head_rect = QRectF(s * 0.22, s * 0.30, s * 0.56, s * 0.44)
    painter.drawRoundedRect(head_rect, s * 0.12, s * 0.12)

    # Side ears
    ear_w = s * 0.07
    ear_h = s * 0.16
    painter.drawRoundedRect(QRectF(s * 0.14, s * 0.44, ear_w, ear_h), s * 0.03, s * 0.03)
    painter.drawRoundedRect(QRectF(s * 0.79, s * 0.44, ear_w, ear_h), s * 0.03, s * 0.03)

    # Face visor
    painter.setBrush(QColor("#21201d"))
    visor = QRectF(s * 0.28, s * 0.38, s * 0.44, s * 0.20)
    painter.drawRoundedRect(visor, s * 0.06, s * 0.06)

    # Glowing eyes
    painter.setBrush(QColor("#81b64c"))
    er = s * 0.062
    painter.drawEllipse(QRectF(s * 0.38 - er, s * 0.48 - er, er * 2, er * 2))
    painter.drawEllipse(QRectF(s * 0.62 - er, s * 0.48 - er, er * 2, er * 2))

    # Mouth line
    mouth_pen = QPen(QColor("#21201d"), max(1.3, s * 0.055))
    mouth_pen.setCapStyle(Qt.RoundCap)
    painter.setPen(mouth_pen)
    painter.drawLine(int(s * 0.38), int(s * 0.65), int(s * 0.62), int(s * 0.65))

    painter.end()
    return out


def encode_image_to_avatar_b64(file_path: str, size: int = 128) -> str:
    pix = QPixmap(file_path)
    if pix.isNull():
        return ""
    scaled = pix.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = (scaled.width() - size) // 2
    y = (scaled.height() - size) // 2
    cropped = scaled.copy(x, y, size, size)

    arr = QByteArray()
    buf = QBuffer(arr)
    buf.open(QIODevice.WriteOnly)
    cropped.save(buf, "PNG")
    buf.close()
    return base64.b64encode(bytes(arr)).decode("ascii")


class ToastBanner(QFrame):
    def __init__(self, parent: QWidget, text: str, accent: str = "#81b64c") -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(
            f"QFrame {{ background-color: #21201d; border: 1px solid #3c3a37; "
            f"border-left: 4px solid {accent}; border-radius: 6px; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lbl = QLabel(text)
        lbl.setFont(QFont("Arial", 10, QFont.Bold))
        lbl.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        self.adjustSize()

        max_w = min(380, max(220, parent.width() - 40))
        if self.width() > max_w:
            self.setFixedWidth(max_w)
            self.adjustSize()

        x = max(16, parent.width() - self.width() - 20)
        y = 18
        self.move(QPoint(x, y))
        self.show()
        self.raise_()
        QTimer.singleShot(3200, self.close)


def show_toast(parent: QWidget, text: str, kind: str = "success") -> None:
    colors = {
        "success": "#81b64c",
        "info": "#2980b9",
        "warning": "#e67e22",
        "error": "#c0392b",
    }
    host = parent.window() if parent is not None else parent
    if host is None:
        return
    ToastBanner(host, text, colors.get(kind, "#81b64c"))


class _BaseNoticeDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        accent: str = "#81b64c",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(380)
        self.setMaximumWidth(460)
        self.setStyleSheet("""
            QDialog {
                background-color: #262421;
                color: #e6e6e6;
                border: 1px solid #3c3a37;
            }
            QLabel {
                color: #e6e6e6;
                background: transparent;
            }
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setFixedHeight(4)
        bar.setStyleSheet(f"background-color: {accent}; border: none;")
        outer.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(22, 18, 22, 18)
        body.setSpacing(12)

        title_lbl = QLabel(title)
        title_lbl.setFont(QFont("Arial", 14, QFont.Bold))
        title_lbl.setStyleSheet("color: #ffffff;")
        title_lbl.setWordWrap(True)
        body.addWidget(title_lbl)

        msg_lbl = QLabel(message)
        msg_lbl.setFont(QFont("Arial", 11))
        msg_lbl.setStyleSheet("color: #d6d4d1;")
        msg_lbl.setWordWrap(True)
        body.addWidget(msg_lbl)

        self._btn_row = QHBoxLayout()
        self._btn_row.setSpacing(8)
        self._btn_row.addStretch()
        body.addLayout(self._btn_row)

        outer.addLayout(body)

    def add_action_button(self, text: str, bg: str, hover: str, callback) -> QPushButton:
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(
            f"QPushButton {{ background-color: {bg}; color: #ffffff; border: none; "
            f"border-radius: 6px; padding: 8px 16px; font-size: 12px; font-weight: bold; }}"
            f"QPushButton:hover {{ background-color: {hover}; }}"
        )
        btn.clicked.connect(callback)
        self._btn_row.addWidget(btn)
        return btn


def show_info(parent: QWidget | None, title: str, message: str) -> None:
    dlg = _BaseNoticeDialog(parent, title, message, accent="#81b64c")
    dlg.add_action_button("Đóng", "#81b64c", "#95c95f", dlg.accept)
    dlg.exec()


def show_warning(parent: QWidget | None, title: str, message: str) -> None:
    dlg = _BaseNoticeDialog(parent, title, message, accent="#e67e22")
    dlg.add_action_button("Đã hiểu", "#3c3a37", "#4d4a46", dlg.accept)
    dlg.exec()


def show_confirm(
    parent: QWidget | None,
    title: str,
    message: str,
    confirm_text: str = "Đồng ý",
    cancel_text: str = "Hủy",
    danger: bool = False,
) -> bool:
    accent = "#c0392b" if danger else "#81b64c"
    dlg = _BaseNoticeDialog(parent, title, message, accent=accent)
    dlg.add_action_button(cancel_text, "#3c3a37", "#4d4a46", dlg.reject)
    confirm_bg = "#922b21" if danger else "#81b64c"
    confirm_hover = "#c0392b" if danger else "#95c95f"
    dlg.add_action_button(confirm_text, confirm_bg, confirm_hover, dlg.accept)
    return dlg.exec() == QDialog.Accepted


def show_game_over_dialog(
    parent: QWidget | None,
    title: str,
    message: str,
    replay_text: str = "Chơi lại",
) -> str:
    dlg = _BaseNoticeDialog(parent, title, message, accent="#81b64c")
    result = {"action": "close"}

    def _pick(act: str) -> None:
        result["action"] = act
        dlg.accept()

    dlg.add_action_button("Đóng", "#3c3a37", "#4d4a46", lambda: _pick("close"))
    dlg.add_action_button("Chọn chế độ khác", "#2980b9", "#3498db", lambda: _pick("menu"))
    dlg.add_action_button(replay_text, "#81b64c", "#95c95f", lambda: _pick("replay"))
    dlg.exec()
    return result["action"]


class PlayerProfileDialog(QDialog):
    def __init__(
        self,
        profile: dict,
        parent: QWidget | None = None,
        games: list[dict] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hồ sơ người chơi")
        self.setModal(True)
        self.setFixedWidth(480 if games else 380)
        self.setStyleSheet("""
            QDialog { background-color: #262421; color: #e6e6e6; }
            QLabel { color: #e6e6e6; background: transparent; }
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setFixedHeight(4)
        bar.setStyleSheet("background-color: #81b64c; border: none;")
        outer.addWidget(bar)

        lay = QVBoxLayout()
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)

        disp_name = profile.get("display_name") or profile.get("username") or "Người chơi"
        uname = profile.get("username") or ""
        avatar_b64 = profile.get("avatar_b64") or ""
        elo = profile.get("elo", 1200)
        wins = int(profile.get("wins", 0))
        draws = int(profile.get("draws", 0))
        losses = int(profile.get("losses", 0))
        total = wins + draws + losses
        win_rate = f"{(wins / total * 100.0):.1f}%" if total > 0 else "0%"
        bio = (profile.get("bio") or "").strip()
        is_banned = bool(profile.get("is_banned", 0))

        header = QHBoxLayout()
        header.setSpacing(14)

        av_lbl = QLabel()
        av_lbl.setFixedSize(72, 72)
        av_lbl.setAlignment(Qt.AlignCenter)
        av_lbl.setStyleSheet("padding: 0px; margin: 0px; border: none; background: transparent;")
        av_lbl.setPixmap(build_avatar_pixmap(avatar_b64, disp_name, 72))
        header.addWidget(av_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        name_lbl = QLabel(disp_name)
        name_lbl.setFont(QFont("Arial", 14, QFont.Bold))
        name_lbl.setStyleSheet("color: #ffffff;")
        info_col.addWidget(name_lbl)

        if uname:
            user_lbl = QLabel(f"Tài khoản: {uname}")
            user_lbl.setFont(QFont("Arial", 10))
            user_lbl.setStyleSheet("color: #bababa;")
            info_col.addWidget(user_lbl)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(6)
        elo_lbl = QLabel(f"Elo {elo}")
        elo_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        elo_lbl.setStyleSheet(
            "color: #81b64c; background-color: #1e1d1a; border: 1px solid #3c3a37; "
            "border-radius: 5px; padding: 3px 10px;"
        )
        badge_row.addWidget(elo_lbl)

        if is_banned:
            ban_lbl = QLabel("Đã khóa")
            ban_lbl.setFont(QFont("Arial", 10, QFont.Bold))
            ban_lbl.setStyleSheet(
                "color: #f1948a; background-color: #59201c; border-radius: 5px; padding: 3px 10px;"
            )
            badge_row.addWidget(ban_lbl)
        elif profile.get("role") == "admin":
            adm_lbl = QLabel("Quản trị")
            adm_lbl.setFont(QFont("Arial", 10, QFont.Bold))
            adm_lbl.setStyleSheet(
                "color: #a9dfbf; background-color: #2d4a22; border-radius: 5px; padding: 3px 10px;"
            )
            badge_row.addWidget(adm_lbl)

        badge_row.addStretch()
        info_col.addLayout(badge_row)
        header.addLayout(info_col, stretch=1)
        lay.addLayout(header)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        for label_txt, val, val_color in (
            ("Thắng", str(wins), "#81b64c"),
            ("Hòa", str(draws), "#bababa"),
            ("Thua", str(losses), "#e74c3c"),
            ("Tỷ lệ thắng", win_rate, "#ffffff"),
        ):
            card = QFrame()
            card.setStyleSheet("background-color: #1e1d1a; border-radius: 6px;")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(6, 8, 6, 8)
            cl.setSpacing(2)
            v_lbl = QLabel(val)
            v_lbl.setAlignment(Qt.AlignCenter)
            v_lbl.setFont(QFont("Arial", 13, QFont.Bold))
            v_lbl.setStyleSheet(f"color: {val_color};")
            t_lbl = QLabel(label_txt)
            t_lbl.setAlignment(Qt.AlignCenter)
            t_lbl.setFont(QFont("Arial", 9))
            t_lbl.setStyleSheet("color: #9e9b97;")
            cl.addWidget(v_lbl)
            cl.addWidget(t_lbl)
            stats_row.addWidget(card)
        lay.addLayout(stats_row)

        if bio:
            bio_box = QLabel(bio)
            bio_box.setWordWrap(True)
            bio_box.setFont(QFont("Arial", 10))
            bio_box.setStyleSheet(
                "background-color: #1e1d1a; color: #d6d4d1; border-radius: 6px; padding: 10px;"
            )
            lay.addWidget(bio_box)

        if games:
            recent_lbl = QLabel("Các ván đấu gần đây")
            recent_lbl.setFont(QFont("Arial", 11, QFont.Bold))
            recent_lbl.setStyleSheet("color: #ffffff;")
            lay.addWidget(recent_lbl)

            tbl = QTableWidget(0, 4)
            tbl.setHorizontalHeaderLabels(["Trắng", "Đen", "Kết quả", "Lý do"])
            tbl.verticalHeader().setVisible(False)
            tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            tbl.setEditTriggers(QTableWidget.NoEditTriggers)
            tbl.setSelectionMode(QTableWidget.NoSelection)
            tbl.setFixedHeight(min(220, 34 + min(len(games), 8) * 28))
            tbl.setStyleSheet("""
                QTableWidget {
                    background-color: #1e1d1a;
                    color: #e6e6e6;
                    gridline-color: #302e2b;
                    border: none;
                    border-radius: 6px;
                    font-size: 11px;
                }
                QHeaderView::section {
                    background-color: #21201d;
                    color: #bababa;
                    border: none;
                    padding: 5px;
                    font-weight: bold;
                }
            """)
            for g in games[:8]:
                r = tbl.rowCount()
                tbl.insertRow(r)
                w = g.get("winner", "draw")
                res_txt = "Trắng thắng" if w == "white" else ("Đen thắng" if w == "black" else "Hòa")
                for col, txt in enumerate((
                    g.get("white_player", ""),
                    g.get("black_player", ""),
                    res_txt,
                    format_termination_vi(g.get("termination", "")),
                )):
                    it = QTableWidgetItem(txt)
                    it.setTextAlignment(Qt.AlignCenter)
                    tbl.setItem(r, col, it)
            lay.addWidget(tbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_close = QPushButton("Đóng")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 8px 18px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)

        outer.addLayout(lay)


class AsyncTaskThread(QThread):
    completed = Signal(object)

    def __init__(self, fn, *args, parent=None, **kwargs) -> None:
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            res = self._fn(*self._args, **self._kwargs)
        except Exception as exc:
            res = (None, str(exc))
        self.completed.emit(res)


class GameDetailDialog(QDialog):
    ban_changed = Signal()

    def __init__(
        self,
        game: dict,
        server_url: str,
        on_view_profile,
        on_toggle_ban,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._game = game
        self._server_url = server_url
        self._on_view_profile = on_view_profile
        self._on_toggle_ban = on_toggle_ban
        self.setWindowTitle(f"Chi tiết ván đấu {game.get('id', '')}")
        self.setModal(True)
        self.setFixedWidth(640)
        self.setStyleSheet("""
            QDialog { background-color: #262421; color: #e6e6e6; }
            QLabel { color: #e6e6e6; background: transparent; }
        """)
        self._setup_ui()

    def _setup_ui(self) -> None:
        g = self._game
        flagged = bool(g.get("is_cheat_flagged", 0))
        prob = float(g.get("cheat_probability", 0.0)) * 100.0
        acpl = float(g.get("acpl", 0.0))
        match_rate = float(g.get("engine_match_rate", 0.0)) * 100.0
        ev = g.get("evidence") or {}
        accent = "#c0392b" if flagged else ("#e67e22" if prob >= 40.0 else "#81b64c")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        bar = QFrame()
        bar.setFixedHeight(4)
        bar.setStyleSheet(f"background-color: {accent}; border: none;")
        outer.addWidget(bar)

        lay = QVBoxLayout()
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel(f"Ván đấu mã {g.get('id', '')}")
        title.setFont(QFont("Arial", 15, QFont.Bold))
        title.setStyleSheet("color: #ffffff;")
        head.addWidget(title)
        head.addStretch()

        term_lbl = QLabel(
            f"{format_mode_vi(g.get('mode', ''))} - {format_termination_vi(g.get('termination', ''))}"
        )
        term_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        term_lbl.setStyleSheet("color: #bababa;")
        head.addWidget(term_lbl)
        lay.addLayout(head)

        players_row = QHBoxLayout()
        players_row.setSpacing(12)
        w_prof = g.get("white_profile") or {"username": g.get("white_player", ""), "display_name": g.get("white_player", "")}
        b_prof = g.get("black_profile") or {"username": g.get("black_player", ""), "display_name": g.get("black_player", "")}
        winner = g.get("winner", "draw")
        players_row.addWidget(self._build_player_card("Cầm Trắng", w_prof, winner == "white"))
        players_row.addWidget(self._build_player_card("Cầm Đen", b_prof, winner == "black"))
        lay.addLayout(players_row)

        ev_card = QFrame()
        ev_card.setStyleSheet("background-color: #1e1d1a; border-radius: 8px;")
        ev_lay = QVBoxLayout(ev_card)
        ev_lay.setContentsMargins(14, 12, 14, 12)
        ev_lay.setSpacing(8)

        ev_head = QHBoxLayout()
        ev_t = QLabel("Phân tích chống gian lận")
        ev_t.setFont(QFont("Arial", 11, QFont.Bold))
        ev_t.setStyleSheet("color: #ffffff;")
        ev_head.addWidget(ev_t)
        ev_head.addStretch()

        status_txt = "Nghi vấn gian lận" if flagged else ("Cần theo dõi" if prob >= 40.0 else "Hợp lệ")
        status_bg = "#59201c" if flagged else ("#5c3d15" if prob >= 40.0 else "#2d4a22")
        status_fg = "#f1948a" if flagged else ("#f8c471" if prob >= 40.0 else "#a9dfbf")
        badge = QLabel(status_txt)
        badge.setFont(QFont("Arial", 10, QFont.Bold))
        badge.setStyleSheet(
            f"background-color: {status_bg}; color: {status_fg}; border-radius: 10px; padding: 3px 10px;"
        )
        ev_head.addWidget(badge)
        ev_lay.addLayout(ev_head)

        pbar = QProgressBar()
        pbar.setRange(0, 100)
        pbar.setValue(int(min(100, max(0, round(prob)))))
        pbar.setFixedHeight(8)
        pbar.setTextVisible(False)
        pbar.setStyleSheet(
            f"QProgressBar {{ background-color: #262421; border: none; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ background-color: {accent}; border-radius: 4px; }}"
        )
        ev_lay.addWidget(pbar)

        metric_txt = QLabel(
            f"Xác suất gian lận: {prob:.1f}%   -   Sai số trung bình: {acpl:.1f}   -   "
            f"Khớp nước tối ưu: {match_rate:.1f}%"
        )
        metric_txt.setFont(QFont("Arial", 10, QFont.Bold))
        metric_txt.setStyleSheet("color: #e6e6e6;")
        ev_lay.addWidget(metric_txt)

        lines = [f"- {r}" for r in (ev.get("reasons") or [])]
        sus = ev.get("suspicious_moves") or []
        if sus:
            parts = [f"Nước {m['move_no']} {m['san']} - {m['time_sec']} giây - Sai số {m['cpl']}" for m in sus[:6]]
            lines.append("Nước đi nghi vấn: " + " ; ".join(parts))
        if lines:
            ev_body = QLabel("\n".join(lines))
            ev_body.setWordWrap(True)
            ev_body.setFont(QFont("Arial", 10))
            ev_body.setStyleSheet("color: #d6d4d1;")
            ev_lay.addWidget(ev_body)

        lay.addWidget(ev_card)

        pgn_text = (g.get("pgn") or "").strip()
        if pgn_text:
            pgn_lbl = QLabel("Biên bản nước đi")
            pgn_lbl.setFont(QFont("Arial", 10, QFont.Bold))
            pgn_lbl.setStyleSheet("color: #bababa;")
            lay.addWidget(pgn_lbl)

            pgn_box = QPlainTextEdit()
            pgn_box.setReadOnly(True)
            pgn_box.setPlainText(pgn_text)
            pgn_box.setFixedHeight(90)
            pgn_box.setFont(QFont("Consolas", 9))
            pgn_box.setStyleSheet(
                "background-color: #1e1d1a; color: #cfcdc9; border: 1px solid #3c3a37; "
                "border-radius: 6px; padding: 6px;"
            )
            lay.addWidget(pgn_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_close = QPushButton("Đóng")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 8px 18px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)

        outer.addLayout(lay)

    def _build_player_card(self, side_label: str, prof: dict, is_winner: bool) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            "QFrame { background-color: #1e1d1a; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)

        disp = prof.get("display_name") or prof.get("username") or "Người chơi"
        uname = prof.get("username") or ""
        is_banned = bool(prof.get("is_banned", 0))
        is_admin = prof.get("role") == "admin"

        av = QLabel()
        av.setFixedSize(44, 44)
        av.setAlignment(Qt.AlignCenter)
        av.setStyleSheet("padding: 0px; margin: 0px; border: none; background: transparent;")
        av.setPixmap(build_avatar_pixmap(prof.get("avatar_b64", ""), disp, 44))
        top.addWidget(av)

        info = QVBoxLayout()
        info.setSpacing(2)
        side_txt = f"{side_label} - Thắng" if is_winner else side_label
        s_lbl = QLabel(side_txt)
        s_lbl.setFont(QFont("Arial", 9, QFont.Bold))
        s_lbl.setStyleSheet(
            f"color: {'#81b64c' if is_winner else '#9e9b97'}; border: none; background: transparent;"
        )
        info.addWidget(s_lbl)

        n_lbl = QLabel(disp)
        n_lbl.setFont(QFont("Arial", 11, QFont.Bold))
        n_lbl.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        info.addWidget(n_lbl)

        sub_lbl = QLabel(f"Tài khoản: {uname} - Elo {prof.get('elo', 1200)}")
        sub_lbl.setFont(QFont("Arial", 9))
        sub_lbl.setStyleSheet("color: #bababa; border: none; background: transparent;")
        info.addWidget(sub_lbl)
        top.addLayout(info, stretch=1)
        cl.addLayout(top)

        act_row = QHBoxLayout()
        act_row.setSpacing(6)

        btn_prof = QPushButton("Xem hồ sơ")
        btn_prof.setCursor(Qt.PointingHandCursor)
        btn_prof.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 5px 10px; font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_prof.clicked.connect(lambda: self._on_view_profile(uname))
        act_row.addWidget(btn_prof)

        btn_ban = QPushButton("Mở khóa" if is_banned else "Khóa tài khoản")
        btn_ban.setCursor(Qt.PointingHandCursor)
        if is_admin:
            btn_ban.setEnabled(False)
            btn_ban.setText("Quản trị viên")
            btn_ban.setStyleSheet(
                "QPushButton { background-color: #262421; color: #777777; border: none; "
                "border-radius: 5px; padding: 5px 10px; font-size: 11px; font-weight: bold; }"
            )
        else:
            self._style_ban_btn(btn_ban, is_banned)
            state = {"banned": is_banned}

            def _toggle() -> None:
                target_ban = not state["banned"]
                ok = self._on_toggle_ban(uname, target_ban)
                if ok:
                    state["banned"] = target_ban
                    btn_ban.setText("Mở khóa" if target_ban else "Khóa tài khoản")
                    self._style_ban_btn(btn_ban, target_ban)
                    self.ban_changed.emit()

            btn_ban.clicked.connect(_toggle)

        act_row.addWidget(btn_ban)
        cl.addLayout(act_row)
        return card

    @staticmethod
    def _style_ban_btn(btn: QPushButton, is_banned: bool) -> None:
        if is_banned:
            btn.setStyleSheet(
                "QPushButton { background-color: #2980b9; color: #ffffff; border: none; "
                "border-radius: 5px; padding: 5px 10px; font-size: 11px; font-weight: bold; }"
                "QPushButton:hover { background-color: #3498db; }"
            )
        else:
            btn.setStyleSheet(
                "QPushButton { background-color: #922b21; color: #ffffff; border: none; "
                "border-radius: 5px; padding: 5px 10px; font-size: 11px; font-weight: bold; }"
                "QPushButton:hover { background-color: #c0392b; }"
            )
