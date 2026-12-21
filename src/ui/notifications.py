from __future__ import annotations

import base64

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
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
        palette = ["#81b64c", "#2980b9", "#d35400", "#16a085", "#8e44ad", "#c0392b"]
        clean = (fallback_name or "N").strip()
        color_hex = palette[sum(ord(c) for c in clean) % len(palette)]
        painter.fillRect(0, 0, size, size, QColor(color_hex))
        painter.setPen(QColor("#ffffff"))
        font = QFont("Arial", max(10, int(size * 0.42)), QFont.Bold)
        painter.setFont(font)
        initial = clean[0].upper() if clean else "N"
        painter.drawText(out.rect(), Qt.AlignCenter, initial)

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
    def __init__(self, profile: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hồ sơ người chơi")
        self.setModal(True)
        self.setFixedWidth(360)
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
        wins = profile.get("wins", 0)
        draws = profile.get("draws", 0)
        losses = profile.get("losses", 0)
        bio = (profile.get("bio") or "").strip()

        header = QHBoxLayout()
        header.setSpacing(14)

        av_lbl = QLabel()
        av_lbl.setFixedSize(68, 68)
        av_lbl.setPixmap(build_avatar_pixmap(avatar_b64, disp_name, 68))
        header.addWidget(av_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        name_lbl = QLabel(disp_name)
        name_lbl.setFont(QFont("Arial", 14, QFont.Bold))
        name_lbl.setStyleSheet("color: #ffffff;")
        info_col.addWidget(name_lbl)

        if uname and uname != disp_name:
            user_lbl = QLabel(f"Tài khoản: {uname}")
            user_lbl.setFont(QFont("Arial", 10))
            user_lbl.setStyleSheet("color: #bababa;")
            info_col.addWidget(user_lbl)

        elo_lbl = QLabel(f"Elo {elo}")
        elo_lbl.setFont(QFont("Arial", 11, QFont.Bold))
        elo_lbl.setStyleSheet(
            "color: #81b64c; background-color: #1e1d1a; border: 1px solid #3c3a37; "
            "border-radius: 5px; padding: 3px 10px;"
        )
        elo_lbl.setFixedWidth(96)
        elo_lbl.setAlignment(Qt.AlignCenter)
        info_col.addWidget(elo_lbl)
        header.addLayout(info_col, stretch=1)
        lay.addLayout(header)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        for label_txt, val, val_color in (
            ("Thắng", wins, "#81b64c"),
            ("Hòa", draws, "#bababa"),
            ("Thua", losses, "#e74c3c"),
        ):
            card = QFrame()
            card.setStyleSheet("background-color: #1e1d1a; border-radius: 6px; padding: 8px;")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(6, 6, 6, 6)
            cl.setSpacing(2)
            v_lbl = QLabel(str(val))
            v_lbl.setAlignment(Qt.AlignCenter)
            v_lbl.setFont(QFont("Arial", 14, QFont.Bold))
            v_lbl.setStyleSheet(f"color: {val_color};")
            t_lbl = QLabel(label_txt)
            t_lbl.setAlignment(Qt.AlignCenter)
            t_lbl.setFont(QFont("Arial", 10))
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
