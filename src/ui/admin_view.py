from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.ui.api_client import (
    ban_user_account,
    fetch_admin_dashboard,
    fetch_game_detail,
    fetch_profile,
    scan_game_on_server,
)
from src.ui.notifications import (
    AsyncTaskThread,
    GameDetailDialog,
    PlayerProfileDialog,
    show_confirm,
    show_toast,
    show_warning,
)

_SUBTAB_ACTIVE = (
    "background-color: #81b64c; color: #ffffff; border: none; "
    "border-radius: 6px; padding: 7px 16px; font-size: 12px; font-weight: bold;"
)
_SUBTAB_INACTIVE = (
    "background-color: #262421; color: #bababa; border: 1px solid #3c3a37; "
    "border-radius: 6px; padding: 7px 16px; font-size: 12px; font-weight: bold;"
)


class AdminView(QWidget):
    back_to_board = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._server_url: str = ""
        self._games_cache: list[dict] = []
        self._top_players_cache: list[dict] = []
        self._page = 1
        self._page_size = 50
        self._total_pages = 1
        self._total_games = 0
        self._req_seq = 0
        self._detail_seq = 0
        self._active_threads: list[AsyncTaskThread] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: #302e2b; color: #e6e6e6;")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("Quản trị hệ thống")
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
        self._btn_refresh.clicked.connect(self.refresh_all)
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

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self._kpi_labels: dict[str, QLabel] = {}
        for key, caption, color in (
            ("total_users", "Người dùng", "#ffffff"),
            ("banned_users", "Đã khóa", "#e74c3c"),
            ("total_games", "Tổng ván đấu", "#ffffff"),
            ("flagged_games", "Ván nghi vấn", "#e67e22"),
            ("avg_elo", "Elo trung bình", "#81b64c"),
            ("active_rooms", "Phòng trực tuyến", "#3498db"),
        ):
            card = QFrame()
            card.setStyleSheet(
                "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
            )
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 9, 10, 9)
            cl.setSpacing(2)
            val = QLabel("0")
            val.setAlignment(Qt.AlignCenter)
            val.setFont(QFont("Arial", 15, QFont.Bold))
            val.setStyleSheet(f"color: {color}; border: none; background: transparent;")
            cap = QLabel(caption)
            cap.setAlignment(Qt.AlignCenter)
            cap.setFont(QFont("Arial", 10))
            cap.setStyleSheet("color: #bababa; border: none; background: transparent;")
            cl.addWidget(val)
            cl.addWidget(cap)
            kpi_row.addWidget(card)
            self._kpi_labels[key] = val
        root.addLayout(kpi_row)

        self._conn_banner = QLabel("")
        self._conn_banner.setFont(QFont("Arial", 10, QFont.Bold))
        self._conn_banner.setStyleSheet(
            "background-color: #3d1e1c; color: #f1948a; border-radius: 6px; padding: 8px 12px;"
        )
        self._conn_banner.setVisible(False)
        root.addWidget(self._conn_banner)

        tab_row = QHBoxLayout()
        tab_row.setSpacing(8)
        self._btn_tab_cheat = QPushButton("Giám sát gian lận")
        self._btn_tab_cheat.setCursor(Qt.PointingHandCursor)
        self._btn_tab_cheat.clicked.connect(lambda: self._switch_subtab(0))
        tab_row.addWidget(self._btn_tab_cheat)

        self._btn_tab_stats = QPushButton("Thống kê hệ thống")
        self._btn_tab_stats.setCursor(Qt.PointingHandCursor)
        self._btn_tab_stats.clicked.connect(lambda: self._switch_subtab(1))
        tab_row.addWidget(self._btn_tab_stats)
        tab_row.addStretch()
        root.addLayout(tab_row)

        self._sub_stack = QStackedWidget()
        self._sub_stack.addWidget(self._build_cheat_page())
        self._sub_stack.addWidget(self._build_stats_page())
        root.addWidget(self._sub_stack, stretch=1)

        self._switch_subtab(0)

    def _build_cheat_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(8)

        self._game_search = QLineEdit()
        self._game_search.setPlaceholderText("Tìm theo mã trận hoặc tên người chơi")
        self._game_search.setStyleSheet(
            "QLineEdit { background-color: #262421; color: #ffffff; border: 1px solid #4a4743; "
            "border-radius: 6px; padding: 6px 10px; font-size: 12px; }"
            "QLineEdit:focus { border: 1px solid #81b64c; }"
        )
        self._game_search.returnPressed.connect(self._on_filter_changed)
        ctrl_row.addWidget(self._game_search, stretch=1)

        combo_style = (
            "QComboBox { background-color: #262421; color: #ffffff; border: 1px solid #4a4743; "
            "border-radius: 6px; padding: 6px 10px; font-size: 12px; }"
            "QComboBox QAbstractItemView { background-color: #262421; color: #ffffff; "
            "selection-background-color: #81b64c; }"
        )

        self._filter_combo = QComboBox()
        self._filter_combo.addItem("Tất cả ván đấu", userData="all")
        self._filter_combo.addItem("Chỉ ván nghi vấn", userData="flagged")
        self._filter_combo.addItem("Ván hợp lệ", userData="clean")
        self._filter_combo.setStyleSheet(combo_style)
        self._filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        ctrl_row.addWidget(self._filter_combo)

        self._sort_combo = QComboBox()
        self._sort_combo.addItem("Mới nhất trước", userData="newest")
        self._sort_combo.addItem("Mã trận tăng dần", userData="id_asc")
        self._sort_combo.addItem("Nghi vấn cao nhất", userData="risk")
        self._sort_combo.setStyleSheet(combo_style)
        self._sort_combo.currentIndexChanged.connect(self._on_filter_changed)
        ctrl_row.addWidget(self._sort_combo)

        btn_find = QPushButton("Lọc")
        btn_find.setCursor(Qt.PointingHandCursor)
        btn_find.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 6px 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_find.clicked.connect(self._on_filter_changed)
        ctrl_row.addWidget(btn_find)

        btn_detail = QPushButton("Chi tiết ván đấu")
        btn_detail.setCursor(Qt.PointingHandCursor)
        btn_detail.setStyleSheet(
            "QPushButton { background-color: #2980b9; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 6px 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #3498db; }"
        )
        btn_detail.clicked.connect(self._open_selected_game_detail)
        ctrl_row.addWidget(btn_detail)

        btn_rescan = QPushButton("Quét chống gian lận")
        btn_rescan.setCursor(Qt.PointingHandCursor)
        btn_rescan.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 6px 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_rescan.clicked.connect(self._rescan_selected)
        ctrl_row.addWidget(btn_rescan)
        lay.addLayout(ctrl_row)

        self._cheat_table = QTableWidget(0, 7)
        self._cheat_table.setHorizontalHeaderLabels(
            ["Mã trận", "Trắng đấu Đen", "Người thắng", "Sai số TB", "Khớp tối ưu", "Xác suất", "Trạng thái"]
        )
        self._style_table(self._cheat_table)
        self._cheat_table.itemSelectionChanged.connect(self._on_game_selected)
        self._cheat_table.cellDoubleClicked.connect(lambda _r, _c: self._open_selected_game_detail())
        lay.addWidget(self._cheat_table, stretch=1)

        pager = QHBoxLayout()
        pager.setSpacing(10)
        self._btn_prev = QPushButton("Trang trước")
        self._btn_prev.setCursor(Qt.PointingHandCursor)
        self._btn_prev.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 5px; padding: 5px 12px; font-weight: bold; }"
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
            "border-radius: 5px; padding: 5px 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
            "QPushButton:disabled { background-color: #242220; color: #666666; }"
        )
        self._btn_next.clicked.connect(self._next_page)
        pager.addWidget(self._btn_next)
        lay.addLayout(pager)

        self._scan_card = QFrame()
        self._scan_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        sc_lay = QVBoxLayout(self._scan_card)
        sc_lay.setContentsMargins(14, 12, 14, 12)
        sc_lay.setSpacing(8)

        sc_head = QHBoxLayout()
        self._scan_title = QLabel("Kết quả phân tích trận đấu")
        self._scan_title.setFont(QFont("Arial", 11, QFont.Bold))
        self._scan_title.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        sc_head.addWidget(self._scan_title)
        sc_head.addStretch()

        self._scan_badge = QLabel("Chưa chọn ván")
        self._scan_badge.setFont(QFont("Arial", 10, QFont.Bold))
        self._scan_badge.setStyleSheet(
            "background-color: #3c3a37; color: #e6e6e6; border: none; "
            "border-radius: 10px; padding: 3px 12px;"
        )
        sc_head.addWidget(self._scan_badge)
        sc_lay.addLayout(sc_head)

        self._prob_bar = QProgressBar()
        self._prob_bar.setRange(0, 100)
        self._prob_bar.setValue(0)
        self._prob_bar.setFixedHeight(8)
        self._prob_bar.setTextVisible(False)
        self._set_prob_bar_color("#81b64c")
        sc_lay.addWidget(self._prob_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(8)
        self._scan_metrics: dict[str, QLabel] = {}
        for key, caption in (
            ("prob", "Xác suất gian lận"),
            ("acpl", "Sai số trung bình"),
            ("match", "Khớp nước tối ưu"),
            ("timing", "Nhịp đi đều bất thường"),
            ("winner", "Người thắng"),
        ):
            tile = QFrame()
            tile.setStyleSheet("background-color: #1e1d1a; border: none; border-radius: 6px;")
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(8, 6, 8, 6)
            tl.setSpacing(2)
            v = QLabel("--")
            v.setAlignment(Qt.AlignCenter)
            v.setFont(QFont("Arial", 12, QFont.Bold))
            v.setStyleSheet("color: #ffffff; border: none; background: transparent;")
            c = QLabel(caption)
            c.setAlignment(Qt.AlignCenter)
            c.setFont(QFont("Arial", 9))
            c.setStyleSheet("color: #9e9b97; border: none; background: transparent;")
            tl.addWidget(v)
            tl.addWidget(c)
            metrics_row.addWidget(tile)
            self._scan_metrics[key] = v
        sc_lay.addLayout(metrics_row)

        ev_scroll = QScrollArea()
        ev_scroll.setWidgetResizable(True)
        ev_scroll.setMaximumHeight(88)
        ev_scroll.setStyleSheet(
            "QScrollArea { background-color: #1e1d1a; border: none; border-radius: 6px; }"
        )
        self._evidence_lbl = QLabel("Chọn một ván đấu để xem chi tiết bằng chứng phân tích.")
        self._evidence_lbl.setWordWrap(True)
        self._evidence_lbl.setFont(QFont("Arial", 10))
        self._evidence_lbl.setStyleSheet(
            "color: #d6d4d1; background-color: #1e1d1a; padding: 8px 10px; border: none;"
        )
        ev_scroll.setWidget(self._evidence_lbl)
        sc_lay.addWidget(ev_scroll)

        lay.addWidget(self._scan_card)
        return page

    def _build_stats_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)

        elo_card = QFrame()
        elo_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        ec_lay = QVBoxLayout(elo_card)
        ec_lay.setContentsMargins(16, 14, 16, 14)
        ec_lay.setSpacing(10)
        ec_title = QLabel("Phân bố mức Elo người chơi")
        ec_title.setFont(QFont("Arial", 12, QFont.Bold))
        ec_title.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        ec_lay.addWidget(ec_title)

        self._elo_bars: list[tuple[QLabel, QProgressBar, QLabel]] = []
        for label in ("Dưới 1000", "1000 đến 1399", "1400 đến 1799", "1800 đến 2099", "Từ 2100 trở lên"):
            row = QHBoxLayout()
            row.setSpacing(8)
            l_txt = QLabel(label)
            l_txt.setFixedWidth(115)
            l_txt.setStyleSheet("color: #d6d4d1; border: none; background: transparent; font-size: 11px;")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setFixedHeight(12)
            bar.setTextVisible(False)
            bar.setStyleSheet(
                "QProgressBar { background-color: #1e1d1a; border: none; border-radius: 6px; }"
                "QProgressBar::chunk { background-color: #81b64c; border-radius: 6px; }"
            )
            val_lbl = QLabel("0")
            val_lbl.setFixedWidth(78)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet("color: #ffffff; border: none; background: transparent; font-size: 11px; font-weight: bold;")
            row.addWidget(l_txt)
            row.addWidget(bar, stretch=1)
            row.addWidget(val_lbl)
            ec_lay.addLayout(row)
            self._elo_bars.append((l_txt, bar, val_lbl))
        left_col.addWidget(elo_card)

        res_card = QFrame()
        res_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        rc_lay = QVBoxLayout(res_card)
        rc_lay.setContentsMargins(16, 14, 16, 14)
        rc_lay.setSpacing(10)
        rc_title = QLabel("Kết quả ván đấu và tỷ lệ gian lận")
        rc_title.setFont(QFont("Arial", 12, QFont.Bold))
        rc_title.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        rc_lay.addWidget(rc_title)

        res_grid = QHBoxLayout()
        res_grid.setSpacing(8)
        self._res_tiles: dict[str, QLabel] = {}
        for key, caption, color in (
            ("white", "Trắng thắng", "#ffffff"),
            ("black", "Đen thắng", "#d6d4d1"),
            ("draw", "Hòa cờ", "#bababa"),
            ("flag_rate", "Tỷ lệ nghi vấn", "#e67e22"),
        ):
            t = QFrame()
            t.setStyleSheet("background-color: #1e1d1a; border: none; border-radius: 6px;")
            tl = QVBoxLayout(t)
            tl.setContentsMargins(8, 12, 8, 12)
            tl.setSpacing(4)
            v = QLabel("0")
            v.setAlignment(Qt.AlignCenter)
            v.setFont(QFont("Arial", 15, QFont.Bold))
            v.setStyleSheet(f"color: {color}; border: none; background: transparent;")
            c = QLabel(caption)
            c.setAlignment(Qt.AlignCenter)
            c.setFont(QFont("Arial", 10))
            c.setStyleSheet("color: #9e9b97; border: none; background: transparent;")
            tl.addWidget(v)
            tl.addWidget(c)
            res_grid.addWidget(t)
            self._res_tiles[key] = v
        rc_lay.addLayout(res_grid)
        left_col.addWidget(res_card)
        left_col.addStretch()

        lay.addLayout(left_col, stretch=1)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        top_lbl = QLabel("Bảng xếp hạng Elo cao nhất")
        top_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        top_lbl.setStyleSheet("color: #ffffff;")
        right_col.addWidget(top_lbl)

        self._top_table = QTableWidget(0, 6)
        self._top_table.setHorizontalHeaderLabels(["Hạng", "Người chơi", "Elo", "Thắng", "Hòa", "Thua"])
        self._style_table(self._top_table)
        self._top_table.cellDoubleClicked.connect(self._open_top_player_profile)
        right_col.addWidget(self._top_table, stretch=1)

        lay.addLayout(right_col, stretch=1)
        return page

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

    def _switch_subtab(self, idx: int) -> None:
        self._sub_stack.setCurrentIndex(idx)
        self._btn_tab_cheat.setStyleSheet(_SUBTAB_ACTIVE if idx == 0 else _SUBTAB_INACTIVE)
        self._btn_tab_stats.setStyleSheet(_SUBTAB_ACTIVE if idx == 1 else _SUBTAB_INACTIVE)

    def _set_prob_bar_color(self, color: str) -> None:
        self._prob_bar.setStyleSheet(
            f"QProgressBar {{ background-color: #1e1d1a; border: none; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
        )

    @staticmethod
    def _style_table(tbl: QTableWidget) -> None:
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectRows)
        tbl.setSelectionMode(QTableWidget.SingleSelection)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.setStyleSheet("""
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
                padding: 7px;
                font-weight: bold;
            }
        """)

    def set_server(self, server_url: str) -> None:
        self._server_url = server_url
        self._page = 1
        self.refresh_all()

    def refresh_all(self) -> None:
        if not self._server_url:
            return
        self._req_seq += 1
        seq = self._req_seq
        fmode = str(self._filter_combo.currentData() or "all")
        sort_by = str(self._sort_combo.currentData() or "newest")
        search = self._game_search.text().strip()

        self._btn_refresh.setEnabled(False)
        self._btn_refresh.setText("Đang tải...")

        def _on_loaded(result) -> None:
            if seq != self._req_seq:
                return
            self._btn_refresh.setEnabled(True)
            self._btn_refresh.setText("Làm mới")
            data, err = result
            if data is None:
                self._conn_banner.setText(err or "Không thể kết nối Server quản trị.")
                self._conn_banner.setVisible(True)
                return
            self._conn_banner.setVisible(False)
            self._apply_overview(data.get("overview") or {})
            self._apply_stats(data.get("stats") or {})
            self._apply_games_page(data.get("games_page") or {})

        self._run_async(
            fetch_admin_dashboard,
            _on_loaded,
            self._server_url,
            page=self._page,
            page_size=self._page_size,
            filter_mode=fmode,
            search=search,
            sort=sort_by,
        )

    def _on_filter_changed(self) -> None:
        self._page = 1
        self.refresh_all()

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh_all()

    def _next_page(self) -> None:
        if self._page < self._total_pages:
            self._page += 1
            self.refresh_all()

    def _apply_overview(self, ov: dict) -> None:
        self._kpi_labels["total_users"].setText(str(ov.get("total_users", 0)))
        self._kpi_labels["banned_users"].setText(str(ov.get("banned_users", 0)))
        self._kpi_labels["total_games"].setText(str(ov.get("total_games", 0)))
        self._kpi_labels["flagged_games"].setText(str(ov.get("flagged_games", 0)))
        self._kpi_labels["avg_elo"].setText(str(int(round(float(ov.get("avg_elo", 1200))))))
        self._kpi_labels["active_rooms"].setText(str(ov.get("active_rooms", 0)))

    def _apply_stats(self, data: dict) -> None:
        ov = data.get("overview") or {}
        total_u = max(1, int(ov.get("total_users", 1)))
        total_g = max(1, int(ov.get("total_games", 1)))
        flagged_g = int(ov.get("flagged_games", 0))

        dist = data.get("elo_distribution") or []
        for idx, (_lbl, bar, val_lbl) in enumerate(self._elo_bars):
            cnt = int(dist[idx]["count"]) if idx < len(dist) else 0
            pct = int(round(cnt * 100.0 / total_u))
            bar.setValue(pct)
            val_lbl.setText(f"{cnt} - {pct}%")

        res_map = data.get("result_breakdown") or {}
        self._res_tiles["white"].setText(str(res_map.get("white", 0)))
        self._res_tiles["black"].setText(str(res_map.get("black", 0)))
        self._res_tiles["draw"].setText(str(res_map.get("draw", 0)))
        self._res_tiles["flag_rate"].setText(f"{(flagged_g * 100.0 / total_g):.1f}%")

        tops = data.get("top_players") or []
        self._top_players_cache = tops
        self._top_table.setUpdatesEnabled(False)
        self._top_table.setRowCount(len(tops))
        for r, p in enumerate(tops):
            vals = [
                str(r + 1),
                p.get("display_name") or p.get("username") or "",
                str(p.get("elo", 1200)),
                str(p.get("wins", 0)),
                str(p.get("draws", 0)),
                str(p.get("losses", 0)),
            ]
            for col, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setTextAlignment(Qt.AlignCenter)
                self._top_table.setItem(r, col, it)
        self._top_table.setUpdatesEnabled(True)

    def _apply_games_page(self, res: dict) -> None:
        games = res.get("games", [])
        self._total_games = int(res.get("total", len(games)))
        self._page = int(res.get("page", 1))
        self._total_pages = int(res.get("total_pages", 1))
        self._games_cache = games

        self._cheat_table.setUpdatesEnabled(False)
        self._cheat_table.blockSignals(True)
        self._cheat_table.setRowCount(len(games))
        for r, g in enumerate(games):
            flagged = bool(g.get("is_cheat_flagged", 0))
            prob = float(g.get("cheat_probability", 0.0)) * 100.0
            acpl = float(g.get("acpl", 0.0))
            match_rate = float(g.get("engine_match_rate", g.get("top1_match_rate", 0.0))) * 100.0

            vals = [
                str(g.get("id", "")),
                f"{g.get('white_player', '')} đấu {g.get('black_player', '')}",
                self._winner_vi(g),
                f"{acpl:.1f}",
                f"{match_rate:.1f}%",
                f"{prob:.1f}%",
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                item.setTextAlignment(Qt.AlignCenter)
                self._cheat_table.setItem(r, col, item)

            status_item = QTableWidgetItem("Nghi vấn" if flagged else "Sạch")
            status_item.setTextAlignment(Qt.AlignCenter)
            status_item.setForeground(QColor("#e74c3c" if flagged else "#81b64c"))
            self._cheat_table.setItem(r, 6, status_item)
        self._cheat_table.blockSignals(False)
        self._cheat_table.setUpdatesEnabled(True)

        self._page_lbl.setText(
            f"Trang {self._page} / {self._total_pages} - Tổng {self._total_games} ván đấu"
        )
        self._btn_prev.setEnabled(self._page > 1)
        self._btn_next.setEnabled(self._page < self._total_pages)

        if games:
            self._cheat_table.selectRow(0)
            self._load_game_evidence_async(games[0])
        else:
            self._reset_scan_card()

    def _winner_vi(self, g: dict) -> str:
        w = g.get("winner", "")
        if w == "white":
            return str(g.get("white_player", "Trắng"))
        if w == "black":
            return str(g.get("black_player", "Đen"))
        return "Hòa"

    def _reset_scan_card(self) -> None:
        self._scan_title.setText("Kết quả phân tích trận đấu")
        self._scan_badge.setText("Chưa có dữ liệu")
        self._scan_badge.setStyleSheet(
            "background-color: #3c3a37; color: #e6e6e6; border: none; "
            "border-radius: 10px; padding: 3px 12px;"
        )
        self._prob_bar.setValue(0)
        self._set_prob_bar_color("#81b64c")
        for lbl in self._scan_metrics.values():
            lbl.setText("--")
        self._evidence_lbl.setText("Chọn một ván đấu để xem bằng chứng phân tích.")

    def _load_game_evidence_async(self, g: dict) -> None:
        self._update_scan_card(g, loading_evidence=True)
        self._detail_seq += 1
        dseq = self._detail_seq
        gid = int(g["id"])

        def _done(result) -> None:
            if dseq != self._detail_seq:
                return
            detail, _ = result
            if detail is not None:
                self._update_scan_card(detail, loading_evidence=False)

        self._run_async(fetch_game_detail, _done, self._server_url, gid)

    def _update_scan_card(self, g: dict, loading_evidence: bool = False) -> None:
        gid = g.get("id", "")
        flagged = bool(g.get("is_cheat_flagged", 0))
        prob = float(g.get("cheat_probability", 0.0)) * 100.0
        acpl = float(g.get("acpl", 0.0))
        match_rate = float(g.get("engine_match_rate", g.get("top1_match_rate", 0.0))) * 100.0
        ev = g.get("evidence") or {}
        robotic = float(ev.get("robotic_time_ratio", 0.0)) * 100.0

        self._scan_title.setText(
            f"Trận {gid} - {g.get('white_player', '')} đấu {g.get('black_player', '')}"
        )
        if flagged:
            self._scan_badge.setText("Nghi vấn gian lận")
            self._scan_badge.setStyleSheet(
                "background-color: #59201c; color: #f1948a; border: none; "
                "border-radius: 10px; padding: 3px 12px;"
            )
            self._set_prob_bar_color("#e74c3c")
        elif prob >= 40.0:
            self._scan_badge.setText("Cần theo dõi")
            self._scan_badge.setStyleSheet(
                "background-color: #5c3d15; color: #f8c471; border: none; "
                "border-radius: 10px; padding: 3px 12px;"
            )
            self._set_prob_bar_color("#e67e22")
        else:
            self._scan_badge.setText("Hợp lệ")
            self._scan_badge.setStyleSheet(
                "background-color: #2d4a22; color: #a9dfbf; border: none; "
                "border-radius: 10px; padding: 3px 12px;"
            )
            self._set_prob_bar_color("#81b64c")

        self._prob_bar.setValue(int(min(100, max(0, round(prob)))))
        self._scan_metrics["prob"].setText(f"{prob:.1f}%")
        self._scan_metrics["acpl"].setText(f"{acpl:.1f}")
        self._scan_metrics["match"].setText(f"{match_rate:.1f}%")
        self._scan_metrics["timing"].setText(f"{robotic:.0f}%" if robotic > 0 else "--")
        self._scan_metrics["winner"].setText(self._winner_vi(g))

        if loading_evidence:
            self._evidence_lbl.setText("Đang tải chi tiết bằng chứng từ Server...")
            return

        lines: list[str] = []
        for r in (ev.get("reasons") or []):
            lines.append(f"- {r}")
        sus_moves = ev.get("suspicious_moves") or []
        if sus_moves:
            move_parts = [
                f"Nước {m['move_no']} {m['san']} - {m['time_sec']} giây - Sai số {m['cpl']}"
                for m in sus_moves[:6]
            ]
            lines.append("Các nước đi nghi vấn: " + " ; ".join(move_parts))
        self._evidence_lbl.setText("\n".join(lines) if lines else "Chưa có chi tiết bằng chứng cho trận này.")

    def _on_game_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if 0 <= row < len(self._games_cache):
            self._load_game_evidence_async(self._games_cache[row])

    def _open_profile_modal_async(self, username: str) -> None:
        if not username:
            return

        def _done(result) -> None:
            user, games, err = result
            if user is None:
                show_warning(self, "Không tải được hồ sơ", err or "Lỗi kết nối Server.")
                return
            PlayerProfileDialog(user, self, games=games).exec()

        self._run_async(fetch_profile, _done, self._server_url, username)

    def _toggle_ban_user(self, username: str, banned: bool) -> bool:
        action_txt = "khóa" if banned else "mở khóa"
        ok = show_confirm(
            self,
            f"Xác nhận {action_txt} tài khoản",
            f"Bạn chắc chắn muốn {action_txt} tài khoản {username}?",
            confirm_text="Khóa tài khoản" if banned else "Mở khóa",
            cancel_text="Hủy",
            danger=banned,
        )
        if not ok:
            return False
        _, err = ban_user_account(self._server_url, username, banned=banned)
        if err:
            show_warning(self, "Thao tác thất bại", err)
            return False
        show_toast(self, f"Đã {action_txt} tài khoản {username}", "success")
        return True

    def _open_selected_game_detail(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            show_toast(self, "Vui lòng chọn một ván đấu trước", "warning")
            return
        gid = int(self._games_cache[row]["id"])

        def _done(result) -> None:
            detail, err = result
            if detail is None:
                show_warning(self, "Không tải được chi tiết", err or "Lỗi kết nối Server.")
                return
            dlg = GameDetailDialog(
                game=detail,
                server_url=self._server_url,
                on_view_profile=self._open_profile_modal_async,
                on_toggle_ban=self._toggle_ban_user,
                parent=self,
            )
            dlg.ban_changed.connect(self.refresh_all)
            dlg.exec()

        self._run_async(fetch_game_detail, _done, self._server_url, gid)

    def _open_top_player_profile(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._top_players_cache):
            uname = self._top_players_cache[row].get("username", "")
            self._open_profile_modal_async(uname)

    def _rescan_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            show_toast(self, "Vui lòng chọn một ván đấu trước khi quét", "warning")
            return
        g = self._games_cache[row]
        gid = int(g["id"])
        show_toast(self, f"Đang quét phân tích trận {gid}...", "info")

        def _done(result) -> None:
            res, err = result
            if err or res is None:
                show_warning(self, "Không thể quét trận đấu", err or "Lỗi kết nối Server.")
                return
            merged = {
                **g,
                "is_cheat_flagged": res.get("is_cheat_flagged", False),
                "cheat_probability": res.get("cheat_probability", 0.0),
                "acpl": res.get("acpl", 0.0),
                "engine_match_rate": res.get("top1_match_rate", 0.0),
                "evidence": res.get("evidence") or {},
            }
            self._update_scan_card(merged, loading_evidence=False)
            show_toast(self, f"Đã hoàn tất quét trận {gid}", "success")

        self._run_async(scan_game_on_server, _done, self._server_url, gid)
