from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import DEFAULT_SERVER_URL
from src.ui.api_client import login_account, register_account

_STYLE = """
QDialog { background-color: #262421; color: #e6e6e6; }
QLabel { color: #d6d4d1; background: transparent; font-size: 12px; }
QLineEdit {
    background-color: #302e2b;
    color: #ffffff;
    border: 1px solid #4a4743;
    border-radius: 6px;
    padding: 8px 10px;
    font-size: 13px;
}
QLineEdit:focus { border: 1px solid #81b64c; }
QPushButton#primary {
    background-color: #81b64c;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton#primary:hover { background-color: #95c95f; }
QPushButton#togglePw {
    background-color: #3c3a37;
    border: none;
    border-radius: 6px;
    padding: 0px;
}
QPushButton#togglePw:hover { background-color: #4d4a46; }
"""

_TAB_ACTIVE = (
    "background-color: #81b64c; color: #ffffff; border: none; "
    "border-radius: 6px; padding: 8px; font-size: 13px; font-weight: bold;"
)
_TAB_INACTIVE = (
    "background-color: #1e1d1a; color: #bababa; border: none; "
    "border-radius: 6px; padding: 8px; font-size: 13px; font-weight: bold;"
)


def _make_eye_icon(is_open: bool, size: int = 20) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    pen = QPen(QColor("#e6e6e6"), 1.7)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    w = float(size)
    h = float(size)
    cy = h * 0.50

    path = QPainterPath()
    path.moveTo(w * 0.12, cy)
    path.quadTo(w * 0.50, h * 0.14, w * 0.88, cy)
    path.quadTo(w * 0.50, h * 0.86, w * 0.12, cy)
    p.drawPath(path)

    r = w * 0.15
    p.drawEllipse(QRectF(w * 0.50 - r, cy - r, r * 2, r * 2))

    if not is_open:
        slash = QPen(QColor("#e6e6e6"), 1.8)
        slash.setCapStyle(Qt.RoundCap)
        p.setPen(slash)
        p.drawLine(QPointF(w * 0.18, h * 0.82), QPointF(w * 0.82, h * 0.18))

    p.end()
    return QIcon(pix)


class AuthDialog(QDialog):
    def __init__(
        self,
        server_url: str = DEFAULT_SERVER_URL,
        parent: QWidget | None = None,
        initial_mode: str = "login",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tài khoản")
        self.setModal(True)
        self.setFixedWidth(380)
        self.setStyleSheet(_STYLE)
        self.user_profile: dict | None = None
        self.server_url: str = server_url or DEFAULT_SERVER_URL
        self._eye_open_icon = _make_eye_icon(True)
        self._eye_closed_icon = _make_eye_icon(False)
        self._setup_ui()
        self._set_mode(1 if initial_mode == "register" else 0)

    def _setup_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top_bar = QFrame()
        top_bar.setFixedHeight(4)
        top_bar.setStyleSheet("background-color: #81b64c; border: none;")
        outer.addWidget(top_bar)

        root = QVBoxLayout()
        root.setSpacing(12)
        root.setContentsMargins(22, 16, 22, 18)

        title = QLabel("Tài khoản Cờ vua")
        title.setFont(QFont("Arial", 15, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #ffffff; font-size: 16px;")
        root.addWidget(title)

        tab_box = QFrame()
        tab_box.setStyleSheet("background-color: #1e1d1a; border-radius: 7px;")
        tab_lay = QHBoxLayout(tab_box)
        tab_lay.setContentsMargins(4, 4, 4, 4)
        tab_lay.setSpacing(4)

        self._btn_tab_login = QPushButton("Đăng nhập")
        self._btn_tab_login.setCursor(Qt.PointingHandCursor)
        self._btn_tab_login.clicked.connect(lambda: self._set_mode(0))
        tab_lay.addWidget(self._btn_tab_login)

        self._btn_tab_reg = QPushButton("Đăng ký")
        self._btn_tab_reg.setCursor(Qt.PointingHandCursor)
        self._btn_tab_reg.clicked.connect(lambda: self._set_mode(1))
        tab_lay.addWidget(self._btn_tab_reg)
        root.addWidget(tab_box)

        self._login_page = self._build_login_page()
        self._register_page = self._build_register_page()

        self._stack = QStackedWidget()
        self._stack.addWidget(self._login_page)
        self._stack.addWidget(self._register_page)
        root.addWidget(self._stack)

        self._err_label = QLabel("")
        self._err_label.setStyleSheet(
            "background-color: #3d1e1c; color: #f1948a; border-radius: 6px; "
            "padding: 8px 10px; font-size: 12px;"
        )
        self._err_label.setWordWrap(True)
        self._err_label.setVisible(False)
        root.addWidget(self._err_label)

        outer.addLayout(root)

    def _password_row(self, placeholder: str) -> tuple[QHBoxLayout, QLineEdit]:
        row = QHBoxLayout()
        row.setSpacing(6)
        edit = QLineEdit()
        edit.setEchoMode(QLineEdit.Password)
        edit.setPlaceholderText(placeholder)
        row.addWidget(edit, stretch=1)

        btn = QPushButton()
        btn.setObjectName("togglePw")
        btn.setFixedSize(36, 36)
        btn.setIcon(self._eye_closed_icon)
        btn.setIconSize(QSize(20, 20))
        btn.setCursor(Qt.PointingHandCursor)

        def _toggle() -> None:
            if edit.echoMode() == QLineEdit.Password:
                edit.setEchoMode(QLineEdit.Normal)
                btn.setIcon(self._eye_open_icon)
            else:
                edit.setEchoMode(QLineEdit.Password)
                btn.setIcon(self._eye_closed_icon)

        btn.clicked.connect(_toggle)
        row.addWidget(btn)
        return row, edit

    def _field_group(self, label_text: str, widget_or_layout) -> QVBoxLayout:
        g = QVBoxLayout()
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(4)
        lbl = QLabel(label_text)
        g.addWidget(lbl)
        if isinstance(widget_or_layout, QWidget):
            g.addWidget(widget_or_layout)
        else:
            g.addLayout(widget_or_layout)
        return g

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 2, 0, 0)
        lay.setSpacing(10)

        self._login_user = QLineEdit()
        self._login_user.setPlaceholderText("Nhập tên đăng nhập")
        lay.addLayout(self._field_group("Tên đăng nhập", self._login_user))

        pw_row, self._login_pass = self._password_row("Nhập mật khẩu")
        self._login_pass.returnPressed.connect(self._on_login)
        lay.addLayout(self._field_group("Mật khẩu", pw_row))

        lay.addSpacing(2)
        btn = QPushButton("Đăng nhập")
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._on_login)
        lay.addWidget(btn)
        return page

    def _build_register_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 2, 0, 0)
        lay.setSpacing(10)

        self._reg_user = QLineEdit()
        self._reg_user.setPlaceholderText("Tối thiểu 3 ký tự")
        lay.addLayout(self._field_group("Tên đăng nhập", self._reg_user))

        self._reg_display = QLineEdit()
        self._reg_display.setPlaceholderText("Tên hiển thị trong trận đấu")
        lay.addLayout(self._field_group("Tên hiển thị", self._reg_display))

        pw_row1, self._reg_pass = self._password_row("Tối thiểu 4 ký tự")
        lay.addLayout(self._field_group("Mật khẩu", pw_row1))

        pw_row2, self._reg_pass2 = self._password_row("Nhập lại mật khẩu")
        self._reg_pass2.returnPressed.connect(self._on_register)
        lay.addLayout(self._field_group("Xác nhận mật khẩu", pw_row2))

        lay.addSpacing(2)
        btn = QPushButton("Tạo tài khoản")
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._on_register)
        lay.addWidget(btn)
        return page

    def _set_mode(self, idx: int) -> None:
        for i in range(self._stack.count()):
            w = self._stack.widget(i)
            if i == idx:
                w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            else:
                w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._stack.setCurrentIndex(idx)
        self._stack.adjustSize()
        self._btn_tab_login.setStyleSheet(_TAB_ACTIVE if idx == 0 else _TAB_INACTIVE)
        self._btn_tab_reg.setStyleSheet(_TAB_ACTIVE if idx == 1 else _TAB_INACTIVE)
        self._show_error("")
        self.adjustSize()

    def _show_error(self, msg: str) -> None:
        self._err_label.setText(msg)
        self._err_label.setVisible(bool(msg))
        self.adjustSize()

    def _on_login(self) -> None:
        uname = self._login_user.text().strip()
        pw = self._login_pass.text()
        if not uname or not pw:
            self._show_error("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.")
            return
        user, err = login_account(self.server_url, uname, pw)
        if err or user is None:
            self._show_error(err or "Đăng nhập thất bại.")
            return
        self.user_profile = user
        self.accept()

    def _on_register(self) -> None:
        uname = self._reg_user.text().strip()
        disp = self._reg_display.text().strip()
        pw = self._reg_pass.text()
        pw2 = self._reg_pass2.text()
        if len(uname) < 3:
            self._show_error("Tên đăng nhập cần ít nhất 3 ký tự.")
            return
        if len(pw) < 4:
            self._show_error("Mật khẩu cần ít nhất 4 ký tự.")
            return
        if pw != pw2:
            self._show_error("Mật khẩu xác nhận không trùng khớp.")
            return
        user, err = register_account(self.server_url, uname, pw, disp)
        if err or user is None:
            self._show_error(err or "Đăng ký thất bại.")
            return
        self.user_profile = user
        self.accept()
