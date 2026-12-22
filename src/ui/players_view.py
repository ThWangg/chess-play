from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QComboBox,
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
from src.ui.api_client import fetch_players, fetch_profile
from src.ui.notifications import (
    AsyncTaskThread,
    PlayerProfileDialog,
    build_avatar_pixmap,
    show_toast,
    show_warning,
)


class PlayersView(QWidget):
    back_to_board = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server_url = DEFAULT_SERVER_URL
        self._page = 1
        self._page_size = 50
        self._total_pages = 1
        self._total = 0
        self._req_seq = 0
        self._active_threads: list[AsyncTaskThread] = []
        self._players_cache: list[dict] = []
        self._default_icon = QIcon(build_avatar_pixmap("", "", 24))
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: #302e2b; color: #e6e6e6;")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("Danh sách người chơi")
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
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_back.clicked.connect(self.back_to_board)
        top.addWidget(btn_back)
        root.addLayout(top)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Tìm theo tên hiển thị hoặc tên tài khoản")
        self._search_edit.setStyleSheet(
            "QLineEdit { background-color: #262421; color: #ffffff; border: 1px solid #4a4743; "
            "border-radius: 6px; padding: 7px 10px; font-size: 12px; }"
            "QLineEdit:focus { border: 1px solid #81b64c; }"
        )
        self._search_edit.returnPressed.connect(self._on_search)
        filter_row.addWidget(self._search_edit, stretch=1)

        self._sort_combo = QComboBox()
        self._sort_combo.addItem("Elo cao nhất", userData="elo")
        self._sort_combo.addItem("Nhiều trận thắng nhất", userData="wins")
        self._sort_combo.addItem("Tổng số ván nhiều nhất", userData="games")
        self._sort_combo.setStyleSheet(
            "QComboBox { background-color: #262421; color: #ffffff; border: 1px solid #4a4743; "
            "border-radius: 6px; padding: 6px 10px; font-size: 12px; min-width: 170px; }"
            "QComboBox QAbstractItemView { background-color: #262421; color: #ffffff; "
            "selection-background-color: #81b64c; }"
        )
        self._sort_combo.currentIndexChanged.connect(self._on_search)
        filter_row.addWidget(self._sort_combo)

        btn_search = QPushButton("Tìm kiếm")
        btn_search.setCursor(Qt.PointingHandCursor)
        btn_search.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_search.clicked.connect(self._on_search)
        filter_row.addWidget(btn_search)

        btn_view = QPushButton("Xem hồ sơ")
        btn_view.setCursor(Qt.PointingHandCursor)
        btn_view.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_view.clicked.connect(self._open_selected_profile)
        filter_row.addWidget(btn_view)
        root.addLayout(filter_row)

        self._err_banner = QLabel("")
        self._err_banner.setFont(QFont("Arial", 10, QFont.Bold))
        self._err_banner.setStyleSheet(
            "background-color: #3d1e1c; color: #f1948a; border-radius: 6px; padding: 8px 12px;"
        )
        self._err_banner.setVisible(False)
        root.addWidget(self._err_banner)

        self._table = QTableWidget(0, 9)
        self._table.setHorizontalHeaderLabels(
            ["Hạng", "Người chơi", "Tài khoản", "Elo", "Tổng trận", "Thắng", "Hòa", "Thua", "Tỷ lệ thắng"]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setSelectionMode(QTableWidget.SingleSelection)
        self._table.setIconSize(QSize(24, 24))
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Stretch)
        hdr.setSectionResizeMode(0, QHeaderView.Fixed)
        self._table.setColumnWidth(0, 56)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self._table.setStyleSheet("""
            QTableWidget {
                background-color: #262421;
                color: #e6e6e6;
                gridline-color: #3c3a37;
                border: 1px solid #3c3a37;
                border-radius: 8px;
                font-size: 12px;
            }
            QTableWidget::item:selected {
                background-color: #3b4a2b;
                color: #ffffff;
            }
            QHeaderView::section {
                background-color: #21201d;
                color: #bababa;
                border: none;
                padding: 8px;
                font-weight: bold;
            }
        """)
        self._table.cellDoubleClicked.connect(lambda _r, _c: self._open_selected_profile())
        root.addWidget(self._table, stretch=1)

        pager = QHBoxLayout()
        pager.setSpacing(10)

        self._btn_prev = QPushButton("Trang trước")
        self._btn_prev.setCursor(Qt.PointingHandCursor)
        self._btn_prev.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 6px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
            "QPushButton:disabled { background-color: #242220; color: #666666; }"
        )
        self._btn_prev.clicked.connect(self._prev_page)
        pager.addWidget(self._btn_prev)

        self._page_lbl = QLabel("Trang 1 / 1")
        self._page_lbl.setAlignment(Qt.AlignCenter)
        self._page_lbl.setFont(QFont("Arial", 10, QFont.Bold))
        self._page_lbl.setStyleSheet("color: #bababa;")
        pager.addWidget(self._page_lbl, stretch=1)

        self._btn_next = QPushButton("Trang sau")
        self._btn_next.setCursor(Qt.PointingHandCursor)
        self._btn_next.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 6px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
            "QPushButton:disabled { background-color: #242220; color: #666666; }"
        )
        self._btn_next.clicked.connect(self._next_page)
        pager.addWidget(self._btn_next)
        root.addLayout(pager)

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

    def set_server(self, server_url: str) -> None:
        self._server_url = server_url
        self._page = 1
        self.refresh()

    def _on_search(self) -> None:
        self._page = 1
        self.refresh()

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh()

    def _next_page(self) -> None:
        if self._page < self._total_pages:
            self._page += 1
            self.refresh()

    def refresh(self) -> None:
        self._req_seq += 1
        seq = self._req_seq
        search = self._search_edit.text().strip()
        sort_by = str(self._sort_combo.currentData() or "elo")
        self._btn_refresh.setEnabled(False)
        self._btn_refresh.setText("Đang tải...")

        def _done(result) -> None:
            if seq != self._req_seq:
                return
            self._btn_refresh.setEnabled(True)
            self._btn_refresh.setText("Làm mới")
            res, err = result
            if res is None:
                self._err_banner.setText(err or "Không thể tải danh sách người chơi từ Server.")
                self._err_banner.setVisible(True)
                self._players_cache = []
                self._table.setRowCount(0)
                return

            self._err_banner.setVisible(False)
            players = res.get("players", [])
            self._total = int(res.get("total", len(players)))
            self._page = int(res.get("page", 1))
            self._total_pages = int(res.get("total_pages", 1))
            self._players_cache = players

            start_rank = (self._page - 1) * self._page_size + 1
            self._table.setUpdatesEnabled(False)
            self._table.setRowCount(len(players))
            for idx, p in enumerate(players):
                wins = int(p.get("wins", 0))
                draws = int(p.get("draws", 0))
                losses = int(p.get("losses", 0))
                total_g = wins + draws + losses
                wr = f"{(wins / total_g * 100.0):.1f}%" if total_g > 0 else "0%"

                rank_item = QTableWidgetItem(str(start_rank + idx))
                rank_item.setTextAlignment(Qt.AlignCenter)
                self._table.setItem(idx, 0, rank_item)

                disp = p.get("display_name") or p.get("username") or ""
                av_b64 = p.get("avatar_b64") or ""
                icon = QIcon(build_avatar_pixmap(av_b64, disp, 24)) if av_b64 else self._default_icon
                name_item = QTableWidgetItem(icon, f" {disp}")
                self._table.setItem(idx, 1, name_item)

                vals = [
                    p.get("username", ""),
                    str(p.get("elo", 1200)),
                    str(total_g),
                    str(wins),
                    str(draws),
                    str(losses),
                    wr,
                ]
                for offset, txt in enumerate(vals, start=2):
                    it = QTableWidgetItem(txt)
                    it.setTextAlignment(Qt.AlignCenter)
                    self._table.setItem(idx, offset, it)
            self._table.setUpdatesEnabled(True)

            self._page_lbl.setText(f"Trang {self._page} / {self._total_pages} - Tổng {self._total} người chơi")
            self._btn_prev.setEnabled(self._page > 1)
            self._btn_next.setEnabled(self._page < self._total_pages)

        self._run_async(
            fetch_players,
            _done,
            self._server_url,
            page=self._page,
            page_size=self._page_size,
            search=search,
            sort=sort_by,
        )

    def _open_selected_profile(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._players_cache):
            show_toast(self, "Vui lòng chọn một người chơi để xem hồ sơ", "warning")
            return
        uname = self._players_cache[row].get("username", "")
        if not uname:
            return

        def _done(result) -> None:
            user, games, err = result
            if user is None:
                show_warning(self, "Không tải được hồ sơ", err or "Lỗi kết nối Server.")
                return
            PlayerProfileDialog(user, self, games=games).exec()

        self._run_async(fetch_profile, _done, self._server_url, uname)
