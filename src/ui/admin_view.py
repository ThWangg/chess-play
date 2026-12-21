from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from dwh_etl.etl_lichess import SAMPLE_LICHESS_PGN, run_etl_from_pgn_text
from dwh_etl.olap_queries import get_opening_stats
from src.ui.api_client import (
    ban_user_account,
    fetch_admin_overview,
    fetch_flagged_games,
    fetch_olap_openings,
    run_sample_etl_on_server,
    scan_game_on_server,
)
from src.ui.notifications import show_confirm, show_toast, show_warning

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
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet("background-color: #302e2b; color: #e6e6e6;")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("Quản trị hệ thống")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #ffffff;")
        top.addWidget(title)
        top.addStretch()

        btn_refresh = QPushButton("Làm mới")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setStyleSheet(
            "QPushButton { background-color: #3c3a37; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #4d4a46; }"
        )
        btn_refresh.clicked.connect(self.refresh_all)
        top.addWidget(btn_refresh)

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
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(3)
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

        self._btn_tab_dwh = QPushButton("Thống kê kho dữ liệu")
        self._btn_tab_dwh.setCursor(Qt.PointingHandCursor)
        self._btn_tab_dwh.clicked.connect(lambda: self._switch_subtab(1))
        tab_row.addWidget(self._btn_tab_dwh)
        tab_row.addStretch()
        root.addLayout(tab_row)

        self._sub_stack = QStackedWidget()
        self._sub_stack.addWidget(self._build_cheat_page())
        self._sub_stack.addWidget(self._build_dwh_page())
        root.addWidget(self._sub_stack, stretch=1)

        self._switch_subtab(0)

    def _build_cheat_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        ac_row = QHBoxLayout()
        ac_lbl = QLabel("Danh sách ván đấu")
        ac_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        ac_lbl.setStyleSheet("color: #ffffff;")
        ac_row.addWidget(ac_lbl)
        ac_row.addStretch()

        btn_rescan = QPushButton("Quét chống gian lận")
        btn_rescan.setCursor(Qt.PointingHandCursor)
        btn_rescan.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_rescan.clicked.connect(self._rescan_selected)
        ac_row.addWidget(btn_rescan)

        btn_ban = QPushButton("Khóa người thắng")
        btn_ban.setCursor(Qt.PointingHandCursor)
        btn_ban.setStyleSheet(
            "QPushButton { background-color: #922b21; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #c0392b; }"
        )
        btn_ban.clicked.connect(self._ban_selected)
        ac_row.addWidget(btn_ban)
        lay.addLayout(ac_row)

        self._cheat_table = QTableWidget(0, 7)
        self._cheat_table.setHorizontalHeaderLabels(
            ["Mã trận", "Trắng đấu Đen", "Người thắng", "Sai số TB", "Khớp tối ưu", "Xác suất", "Trạng thái"]
        )
        self._style_table(self._cheat_table)
        self._cheat_table.itemSelectionChanged.connect(self._on_game_selected)
        lay.addWidget(self._cheat_table, stretch=1)

        self._scan_card = QFrame()
        self._scan_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        sc_lay = QVBoxLayout(self._scan_card)
        sc_lay.setContentsMargins(16, 14, 16, 14)
        sc_lay.setSpacing(10)

        sc_head = QHBoxLayout()
        self._scan_title = QLabel("Kết quả phân tích trận đấu")
        self._scan_title.setFont(QFont("Arial", 12, QFont.Bold))
        self._scan_title.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        sc_head.addWidget(self._scan_title)
        sc_head.addStretch()

        self._scan_badge = QLabel("Chưa chọn ván")
        self._scan_badge.setFont(QFont("Arial", 10, QFont.Bold))
        self._scan_badge.setStyleSheet(
            "background-color: #3c3a37; color: #e6e6e6; border: none; "
            "border-radius: 10px; padding: 4px 12px;"
        )
        sc_head.addWidget(self._scan_badge)
        sc_lay.addLayout(sc_head)

        self._prob_bar = QProgressBar()
        self._prob_bar.setRange(0, 100)
        self._prob_bar.setValue(0)
        self._prob_bar.setFixedHeight(10)
        self._prob_bar.setTextVisible(False)
        self._set_prob_bar_color("#81b64c")
        sc_lay.addWidget(self._prob_bar)

        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(10)
        self._scan_metrics: dict[str, QLabel] = {}
        for key, caption in (
            ("prob", "Xác suất gian lận"),
            ("acpl", "Sai số trung bình"),
            ("match", "Khớp nước tối ưu"),
            ("winner", "Người thắng"),
        ):
            tile = QFrame()
            tile.setStyleSheet("background-color: #1e1d1a; border: none; border-radius: 6px;")
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(10, 8, 10, 8)
            tl.setSpacing(2)
            v = QLabel("--")
            v.setAlignment(Qt.AlignCenter)
            v.setFont(QFont("Arial", 13, QFont.Bold))
            v.setStyleSheet("color: #ffffff; border: none; background: transparent;")
            c = QLabel(caption)
            c.setAlignment(Qt.AlignCenter)
            c.setFont(QFont("Arial", 10))
            c.setStyleSheet("color: #9e9b97; border: none; background: transparent;")
            tl.addWidget(v)
            tl.addWidget(c)
            metrics_row.addWidget(tile)
            self._scan_metrics[key] = v
        sc_lay.addLayout(metrics_row)
        lay.addWidget(self._scan_card)

        return page

    def _build_dwh_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        olap_row = QHBoxLayout()
        olap_lbl = QLabel("Thống kê khai cuộc phổ biến")
        olap_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        olap_lbl.setStyleSheet("color: #ffffff;")
        olap_row.addWidget(olap_lbl)
        olap_row.addStretch()

        btn_etl = QPushButton("Nạp dữ liệu mẫu")
        btn_etl.setCursor(Qt.PointingHandCursor)
        btn_etl.setStyleSheet(
            "QPushButton { background-color: #81b64c; color: #ffffff; border: none; "
            "border-radius: 6px; padding: 7px 14px; font-weight: bold; }"
            "QPushButton:hover { background-color: #95c95f; }"
        )
        btn_etl.clicked.connect(self._run_sample_etl)
        olap_row.addWidget(btn_etl)
        lay.addLayout(olap_row)

        self._olap_table = QTableWidget(0, 6)
        self._olap_table.setHorizontalHeaderLabels(
            ["Mã khai cuộc", "Tên khai cuộc", "Số ván", "Elo trung bình", "Trắng thắng", "Số nước TB"]
        )
        self._style_table(self._olap_table)
        lay.addWidget(self._olap_table, stretch=1)
        return page

    def _switch_subtab(self, idx: int) -> None:
        self._sub_stack.setCurrentIndex(idx)
        self._btn_tab_cheat.setStyleSheet(_SUBTAB_ACTIVE if idx == 0 else _SUBTAB_INACTIVE)
        self._btn_tab_dwh.setStyleSheet(_SUBTAB_ACTIVE if idx == 1 else _SUBTAB_INACTIVE)

    def _set_prob_bar_color(self, color: str) -> None:
        self._prob_bar.setStyleSheet(
            f"QProgressBar {{ background-color: #1e1d1a; border: none; border-radius: 5px; }}"
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 5px; }}"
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
                padding: 8px;
                font-weight: bold;
            }
        """)

    def set_server(self, server_url: str) -> None:
        self._server_url = server_url
        self.refresh_all()

    def refresh_all(self) -> None:
        self._load_server_stats()
        self._load_olap_stats()

    def _load_server_stats(self) -> None:
        ov, _ = fetch_admin_overview(self._server_url)
        if ov is None:
            self._conn_banner.setText("Không thể kết nối Server quản trị.")
            self._conn_banner.setVisible(True)
            for k in self._kpi_labels:
                self._kpi_labels[k].setText("0")
            self._games_cache = []
            self._cheat_table.setRowCount(0)
            self._reset_scan_card()
            return

        self._conn_banner.setVisible(False)
        self._kpi_labels["total_users"].setText(str(ov.get("total_users", 0)))
        self._kpi_labels["banned_users"].setText(str(ov.get("banned_users", 0)))
        self._kpi_labels["total_games"].setText(str(ov.get("total_games", 0)))
        self._kpi_labels["flagged_games"].setText(str(ov.get("flagged_games", 0)))
        self._kpi_labels["avg_elo"].setText(str(int(round(float(ov.get("avg_elo", 1200))))))
        self._kpi_labels["active_rooms"].setText(str(ov.get("active_rooms", 0)))

        games, _ = fetch_flagged_games(self._server_url)
        self._games_cache = games
        self._cheat_table.setRowCount(0)
        for g in games:
            self._append_cheat_row(g)
        if games:
            self._cheat_table.selectRow(0)
            self._update_scan_card(games[0])
        else:
            self._reset_scan_card()

    def _winner_vi(self, g: dict) -> str:
        w = g.get("winner", "")
        if w == "white":
            return str(g.get("white_player", "Trắng"))
        if w == "black":
            return str(g.get("black_player", "Đen"))
        return "Hòa"

    def _append_cheat_row(self, g: dict) -> None:
        r = self._cheat_table.rowCount()
        self._cheat_table.insertRow(r)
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

    def _reset_scan_card(self) -> None:
        self._scan_title.setText("Kết quả phân tích trận đấu")
        self._scan_badge.setText("Chưa có dữ liệu")
        self._scan_badge.setStyleSheet(
            "background-color: #3c3a37; color: #e6e6e6; border: none; "
            "border-radius: 10px; padding: 4px 12px;"
        )
        self._prob_bar.setValue(0)
        self._set_prob_bar_color("#81b64c")
        for lbl in self._scan_metrics.values():
            lbl.setText("--")

    def _update_scan_card(self, g: dict) -> None:
        gid = g.get("id", "")
        flagged = bool(g.get("is_cheat_flagged", 0))
        prob = float(g.get("cheat_probability", 0.0)) * 100.0
        acpl = float(g.get("acpl", 0.0))
        match_rate = float(g.get("engine_match_rate", g.get("top1_match_rate", 0.0))) * 100.0

        self._scan_title.setText(
            f"Trận {gid} - {g.get('white_player', '')} đấu {g.get('black_player', '')}"
        )
        if flagged:
            self._scan_badge.setText("Nghi vấn gian lận")
            self._scan_badge.setStyleSheet(
                "background-color: #59201c; color: #f1948a; border: none; "
                "border-radius: 10px; padding: 4px 12px;"
            )
            self._set_prob_bar_color("#e74c3c")
        elif prob >= 40.0:
            self._scan_badge.setText("Cần theo dõi")
            self._scan_badge.setStyleSheet(
                "background-color: #5c3d15; color: #f8c471; border: none; "
                "border-radius: 10px; padding: 4px 12px;"
            )
            self._set_prob_bar_color("#e67e22")
        else:
            self._scan_badge.setText("Hợp lệ")
            self._scan_badge.setStyleSheet(
                "background-color: #2d4a22; color: #a9dfbf; border: none; "
                "border-radius: 10px; padding: 4px 12px;"
            )
            self._set_prob_bar_color("#81b64c")

        self._prob_bar.setValue(int(min(100, max(0, round(prob)))))
        self._scan_metrics["prob"].setText(f"{prob:.1f}%")
        self._scan_metrics["acpl"].setText(f"{acpl:.1f}")
        self._scan_metrics["match"].setText(f"{match_rate:.1f}%")
        self._scan_metrics["winner"].setText(self._winner_vi(g))

    def _on_game_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if 0 <= row < len(self._games_cache):
            self._update_scan_card(self._games_cache[row])

    def _load_olap_stats(self) -> None:
        rows, _ = fetch_olap_openings(self._server_url, limit=15)
        if rows is None:
            rows = get_opening_stats(limit=15)
        self._olap_table.setRowCount(0)
        for row in rows:
            r = self._olap_table.rowCount()
            self._olap_table.insertRow(r)
            vals = [
                str(row.get("eco_code", "")),
                str(row.get("opening_name", "")),
                str(row.get("games_count", 0)),
                str(int(row.get("avg_white_elo", 0))),
                str(row.get("white_wins", 0)),
                str(row.get("avg_plies", 0)),
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                item.setTextAlignment(Qt.AlignCenter)
                self._olap_table.setItem(r, col, item)

    def _rescan_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            show_toast(self, "Vui lòng chọn một ván đấu trước khi quét", "warning")
            return
        g = self._games_cache[row]
        gid = g["id"]
        res, err = scan_game_on_server(self._server_url, gid)
        if err or res is None:
            show_warning(self, "Không thể quét trận đấu", err or "Lỗi kết nối Server.")
            return
        merged = {
            **g,
            "is_cheat_flagged": res.get("is_cheat_flagged", False),
            "cheat_probability": res.get("cheat_probability", 0.0),
            "acpl": res.get("acpl", 0.0),
            "engine_match_rate": res.get("top1_match_rate", 0.0),
        }
        self._games_cache[row] = merged
        self._load_server_stats()
        for idx, item in enumerate(self._games_cache):
            if item.get("id") == gid:
                self._cheat_table.selectRow(idx)
                self._update_scan_card(item)
                break
        show_toast(self, f"Đã hoàn tất quét trận {gid}", "success")

    def _ban_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            show_toast(self, "Vui lòng chọn một ván đấu trước", "warning")
            return
        g = self._games_cache[row]
        winner = g.get("winner")
        target = g.get("white_player") if winner == "white" else (g.get("black_player") if winner == "black" else "")
        if not target:
            show_toast(self, "Ván hòa không có người thắng để khóa", "warning")
            return
        ok = show_confirm(
            self,
            "Xác nhận khóa tài khoản",
            f"Bạn chắc chắn muốn khóa tài khoản {target}?",
            confirm_text="Khóa tài khoản",
            cancel_text="Hủy",
            danger=True,
        )
        if not ok:
            return
        _, err = ban_user_account(self._server_url, target, banned=True)
        if err:
            show_warning(self, "Không thể khóa tài khoản", err)
            return
        self.refresh_all()
        show_toast(self, f"Đã khóa tài khoản {target}", "success")

    def _run_sample_etl(self) -> None:
        res, _ = run_sample_etl_on_server(self._server_url)
        if res is not None:
            self._load_olap_stats()
            show_toast(self, f"Đã nạp thêm {res.get('loaded', 0)} ván vào kho dữ liệu Server", "success")
            return
        loaded = run_etl_from_pgn_text(SAMPLE_LICHESS_PGN, use_multiprocessing=False)
        self._load_olap_stats()
        show_toast(self, f"Đã nạp thêm {loaded} ván mẫu", "info")
