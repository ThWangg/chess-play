"""
AdminView: Tab Quản trị viên tích hợp ngay trong Windows Desktop App.
- Thống kê tổng quan hệ thống (Users, Games, Flagged Cheats, Online Rooms).
- Bảng giám sát gian lận (AI Anti-Cheat) + Quét lại + Khóa tài khoản.
- Bảng phân tích OLAP từ Data Warehouse (Star Schema) + Chạy ETL mẫu.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ai_anti_cheat.scanner import scan_game_for_cheats
from dwh_etl.etl_lichess import SAMPLE_LICHESS_PGN, run_etl_from_pgn_text
from dwh_etl.olap_queries import get_opening_stats
from src.ui.api_client import (
    ban_user_account,
    fetch_admin_overview,
    fetch_flagged_games,
    load_local_games,
    scan_game_on_server,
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
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # Header
        top = QHBoxLayout()
        title = QLabel("🛡 Quản Trị Hệ Thống, AI Anti-Cheat && DWH OLAP")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setStyleSheet("color: #81b64c;")
        top.addWidget(title)
        top.addStretch()

        btn_refresh = QPushButton("Làm mới")
        btn_refresh.setStyleSheet(
            "background-color: #2980b9; color: #ffffff; border: none; border-radius: 6px;"
            "padding: 7px 14px; font-weight: bold;"
        )
        btn_refresh.clicked.connect(self.refresh_all)
        top.addWidget(btn_refresh)

        btn_back = QPushButton("Quay lại bàn cờ")
        btn_back.setStyleSheet(
            "background-color: #3c3a37; color: #ffffff; border: none; border-radius: 6px;"
            "padding: 7px 14px; font-weight: bold;"
        )
        btn_back.clicked.connect(self.back_to_board)
        top.addWidget(btn_back)
        root.addLayout(top)

        # Overview Summary
        self._summary_lbl = QLabel("Đang tải thống kê...")
        self._summary_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        self._summary_lbl.setStyleSheet(
            "background-color: #262421; padding: 12px; border-radius: 8px; color: #ffffff;"
        )
        root.addWidget(self._summary_lbl)

        # Section 1: Anti-Cheat Table
        ac_row = QHBoxLayout()
        ac_lbl = QLabel("Giám sát Fair Play (AI Anti-Cheat)")
        ac_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        ac_row.addWidget(ac_lbl)
        ac_row.addStretch()

        btn_rescan = QPushButton("Quét AI dòng chọn")
        btn_rescan.setStyleSheet(
            "background-color: #81b64c; color: #ffffff; border: none; border-radius: 5px;"
            "padding: 5px 12px; font-weight: bold;"
        )
        btn_rescan.clicked.connect(self._rescan_selected)
        ac_row.addWidget(btn_rescan)

        btn_ban = QPushButton("Khóa người thắng dòng chọn")
        btn_ban.setStyleSheet(
            "background-color: #922b21; color: #ffffff; border: none; border-radius: 5px;"
            "padding: 5px 12px; font-weight: bold;"
        )
        btn_ban.clicked.connect(self._ban_selected)
        ac_row.addWidget(btn_ban)
        root.addLayout(ac_row)

        self._cheat_table = QTableWidget(0, 7)
        self._cheat_table.setHorizontalHeaderLabels(
            ["ID", "Trắng vs Đen", "Thắng", "ACPL", "Khớp Top-1", "Xác suất Gian lận", "Trạng thái"]
        )
        self._style_table(self._cheat_table)
        root.addWidget(self._cheat_table, stretch=1)

        # Section 2: DWH OLAP Table
        olap_row = QHBoxLayout()
        olap_lbl = QLabel("Phân tích Data Warehouse (Star Schema OLAP - Top Khai cuộc)")
        olap_lbl.setFont(QFont("Arial", 12, QFont.Bold))
        olap_row.addWidget(olap_lbl)
        olap_row.addStretch()

        btn_etl = QPushButton("Chạy ETL Lichess mẫu")
        btn_etl.setStyleSheet(
            "background-color: #3c3a37; color: #ffffff; border: none; border-radius: 5px;"
            "padding: 5px 12px; font-weight: bold;"
        )
        btn_etl.clicked.connect(self._run_sample_etl)
        olap_row.addWidget(btn_etl)
        root.addLayout(olap_row)

        self._olap_table = QTableWidget(0, 6)
        self._olap_table.setHorizontalHeaderLabels(
            ["ECO", "Tên Khai cuộc", "Số ván", "Elo TB", "Trắng thắng", "Số nước TB"]
        )
        self._style_table(self._olap_table)
        root.addWidget(self._olap_table, stretch=1)

    @staticmethod
    def _style_table(tbl: QTableWidget) -> None:
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectRows)
        tbl.setSelectionMode(QTableWidget.SingleSelection)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.setStyleSheet("""
            QTableWidget {
                background-color: #21201d; color: #e6e6e6;
                gridline-color: #3c3a37; border: none; border-radius: 6px;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #262421; color: #bababa;
                border: none; padding: 6px; font-weight: bold;
            }
        """)

    def set_server(self, server_url: str) -> None:
        self._server_url = server_url
        self.refresh_all()

    def refresh_all(self) -> None:
        self._load_server_stats()
        self._load_olap_stats()

    def _load_server_stats(self) -> None:
        ov, err = fetch_admin_overview(self._server_url)
        if ov is None:
            local_games = load_local_games()
            self._summary_lbl.setText(
                f"Chế độ Offline/Local ({len(local_games)} ván cục bộ) — Server chưa bật hoặc chưa deploy Admin API."
            )
            self._games_cache = []
            self._cheat_table.setRowCount(0)
            for idx, g in enumerate(local_games[:30], start=1):
                pgn = g.get("pgn", "")
                winner = g.get("winner", "draw")
                scan = scan_game_for_cheats(pgn, winner) if pgn and winner in ("white", "black") else {
                    "is_cheat_flagged": False, "cheat_probability": 0.0, "acpl": 0.0, "top1_match_rate": 0.0
                }
                row_data = {**g, "id": f"Local#{idx}", "is_local": True, **scan}
                self._games_cache.append(row_data)
                self._append_cheat_row(row_data)
            return

        self._summary_lbl.setText(
            f"Người dùng: {ov.get('total_users', 0)} (Bị khóa: {ov.get('banned_users', 0)})   |   "
            f"Tổng ván: {ov.get('total_games', 0)}   |   "
            f"Gắn cờ Gian lận: {ov.get('flagged_games', 0)}   |   "
            f"Elo TB: {ov.get('avg_elo', 1200)}   |   "
            f"Phòng Online: {ov.get('active_rooms', 0)}"
        )

        games, _ = fetch_flagged_games(self._server_url)
        self._games_cache = games
        self._cheat_table.setRowCount(0)
        for g in games:
            self._append_cheat_row(g)

    def _append_cheat_row(self, g: dict) -> None:
        r = self._cheat_table.rowCount()
        self._cheat_table.insertRow(r)
        flagged = bool(g.get("is_cheat_flagged", 0))
        prob = float(g.get("cheat_probability", 0.0)) * 100.0
        acpl = float(g.get("acpl", 0.0))
        match_rate = float(g.get("engine_match_rate", g.get("top1_match_rate", 0.0))) * 100.0

        self._cheat_table.setItem(r, 0, QTableWidgetItem(str(g.get("id", ""))))
        self._cheat_table.setItem(
            r, 1, QTableWidgetItem(f"{g.get('white_player')} vs {g.get('black_player')}")
        )
        self._cheat_table.setItem(r, 2, QTableWidgetItem(str(g.get("winner", ""))))
        self._cheat_table.setItem(r, 3, QTableWidgetItem(f"{acpl:.1f}"))
        self._cheat_table.setItem(r, 4, QTableWidgetItem(f"{match_rate:.1f}%"))
        self._cheat_table.setItem(r, 5, QTableWidgetItem(f"{prob:.1f}%"))

        status_item = QTableWidgetItem("⚠ GIAN LẬN" if flagged else "Sạch")
        status_item.setForeground(QColor("#e74c3c" if flagged else "#81b64c"))
        self._cheat_table.setItem(r, 6, status_item)

    def _load_olap_stats(self) -> None:
        rows = get_opening_stats(limit=15)
        self._olap_table.setRowCount(0)
        for row in rows:
            r = self._olap_table.rowCount()
            self._olap_table.insertRow(r)
            self._olap_table.setItem(r, 0, QTableWidgetItem(str(row.get("eco_code", ""))))
            self._olap_table.setItem(r, 1, QTableWidgetItem(str(row.get("opening_name", ""))))
            self._olap_table.setItem(r, 2, QTableWidgetItem(str(row.get("games_count", 0))))
            self._olap_table.setItem(r, 3, QTableWidgetItem(str(int(row.get("avg_white_elo", 0)))))
            self._olap_table.setItem(r, 4, QTableWidgetItem(str(row.get("white_wins", 0))))
            self._olap_table.setItem(r, 5, QTableWidgetItem(str(row.get("avg_plies", 0))))

    def _rescan_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            return
        g = self._games_cache[row]
        gid = g["id"]
        if g.get("is_local"):
            res = scan_game_for_cheats(g.get("pgn", ""), g.get("winner", ""))
        else:
            res, err = scan_game_on_server(self._server_url, gid)
            if err:
                QMessageBox.warning(self, "Lỗi", err)
                return
            self.refresh_all()
        QMessageBox.information(
            self,
            "Kết quả quét AI",
            f"Ván {gid}: Xác suất gian lận = {res.get('cheat_probability', 0)*100:.1f}%\n"
            f"ACPL = {res.get('acpl', 0)} | Khớp Top-1 = {res.get('top1_match_rate', 0)*100:.1f}%",
        )

    def _ban_selected(self) -> None:
        row = self._cheat_table.currentRow()
        if row < 0 or row >= len(self._games_cache):
            return
        g = self._games_cache[row]
        winner = g.get("winner")
        target = g.get("white_player") if winner == "white" else g.get("black_player")
        if not target:
            return
        _, err = ban_user_account(self._server_url, target, banned=True)
        if err:
            QMessageBox.warning(self, "Lỗi", err)
            return
        self.refresh_all()
        QMessageBox.information(self, "Đã khóa", f"Đã khóa tài khoản '{target}'.")

    def _run_sample_etl(self) -> None:
        loaded = run_etl_from_pgn_text(SAMPLE_LICHESS_PGN, use_multiprocessing=False)
        self._load_olap_stats()
        QMessageBox.information(self, "ETL Hoàn tất", f"Đã nạp thêm {loaded} ván vào Star Schema DWH.")
