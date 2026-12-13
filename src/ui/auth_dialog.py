"""
AuthDialog: Đăng nhập / Đăng ký tài khoản (ẩn Server URL, dùng trực tiếp DEFAULT_SERVER_URL).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.constants import DEFAULT_SERVER_URL
from src.ui.api_client import login_account, register_account

_STYLE = """
QDialog { background-color: #262421; color: #e6e6e6; }
QLabel { color: #e6e6e6; background: transparent; }
QLineEdit {
    background-color: #302e2b;
    color: #ffffff;
    border: 1px solid #4a4743;
    border-radius: 5px;
    padding: 7px 10px;
    font-size: 13px;
}
QPushButton {
    background-color: #3c3a37;
    color: #ffffff;
    border: none;
    border-radius: 5px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: bold;
}
QPushButton:hover { background-color: #4c4945; }
QPushButton#primary { background-color: #81b64c; color: #ffffff; }
QPushButton#primary:hover { background-color: #95c95f; }
"""


class AuthDialog(QDialog):
    def __init__(self, server_url: str = DEFAULT_SERVER_URL, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tài khoản - Chess VKU")
        self.setModal(True)
        self.setMinimumWidth(340)
        self.setStyleSheet(_STYLE)
        self.user_profile: dict | None = None
        self.server_url: str = server_url or DEFAULT_SERVER_URL
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(20, 18, 20, 18)

        title = QLabel("Đăng nhập / Đăng ký")
        title.setFont(QFont("Arial", 15, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        root.addWidget(QLabel("Tên đăng nhập (>= 3 ký tự):"))
        self._user_edit = QLineEdit()
        self._user_edit.setPlaceholderText("VD: quang24ite")
        root.addWidget(self._user_edit)

        root.addWidget(QLabel("Mật khẩu (>= 4 ký tự):"))
        self._pass_edit = QLineEdit()
        self._pass_edit.setEchoMode(QLineEdit.Password)
        self._pass_edit.setPlaceholderText("Nhập mật khẩu...")
        root.addWidget(self._pass_edit)

        self._err_label = QLabel("")
        self._err_label.setStyleSheet("color: #e74c3c; font-size: 12px;")
        self._err_label.setWordWrap(True)
        root.addWidget(self._err_label)

        row = QHBoxLayout()
        btn_reg = QPushButton("Đăng ký")
        btn_reg.clicked.connect(self._on_register)
        row.addWidget(btn_reg)

        btn_login = QPushButton("Đăng nhập")
        btn_login.setObjectName("primary")
        btn_login.clicked.connect(self._on_login)
        row.addWidget(btn_login)
        root.addLayout(row)

    def _on_login(self) -> None:
        user, err = login_account(self.server_url, self._user_edit.text(), self._pass_edit.text())
        if err or user is None:
            self._err_label.setText(err or "Đăng nhập thất bại.")
            return
        self.user_profile = user
        self.accept()

    def _on_register(self) -> None:
        user, err = register_account(self.server_url, self._user_edit.text(), self._pass_edit.text())
        if err or user is None:
            self._err_label.setText(err or "Đăng ký thất bại.")
            return
        self.user_profile = user
        self.accept()
