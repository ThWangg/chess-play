from __future__ import annotations

import chess
import chess.pgn
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.ai.worker import AIWorker
from src.core.constants import AiLevel, DEFAULT_SERVER_URL, GameMode
from src.core.game_state import GameState
from src.network.worker import NetworkWorker

from .admin_view import AdminView
from .api_client import fetch_profile, post_game_result
from .auth_dialog import AuthDialog
from .board_widget import BoardWidget
from .game_menu import GameMenuDialog
from .info_panel import InfoPanel
from .notifications import (
    PlayerProfileDialog,
    build_avatar_pixmap,
    format_termination_vi,
    show_confirm,
    show_game_over_dialog,
    show_toast,
    show_warning,
)
from .player_bar import PlayerBar
from .players_view import PlayersView
from .profile_view import ProfileView


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Cờ vua")
        self.setMinimumSize(940, 620)

        self._state = GameState()
        self._worker: AIWorker | None = None
        self._net_worker: NetworkWorker | None = None

        self._server_url: str = DEFAULT_SERVER_URL
        self._user_profile: dict | None = None
        self._opponent_profile: dict | None = None
        self._p2p_logs: list[str] = []
        self._log_dialog: QDialog | None = None
        self._log_text_view: QPlainTextEdit | None = None

        self._time_limit_sec: int = 0
        self._white_sec: int = 0
        self._black_sec: int = 0
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._on_clock_tick)

        self._setup_ui()
        self._setup_shortcuts()

    def _setup_ui(self) -> None:
        self.setStyleSheet("""
            QMainWindow { background-color: #302e2b; }
            QWidget#central { background-color: #302e2b; }
        """)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QWidget()
        sidebar.setFixedWidth(185)
        sidebar.setStyleSheet("background-color: #21201d;")
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 16)
        sb_lay.setSpacing(8)

        brand = QLabel("CỜ VUA")
        brand.setFont(QFont("Arial", 15, QFont.Bold))
        brand.setStyleSheet("color: #81b64c; padding-bottom: 6px;")
        brand.setAlignment(Qt.AlignCenter)
        sb_lay.addWidget(brand)

        self._nav_style_inactive = """
            QPushButton {
                background-color: transparent;
                color: #bababa;
                text-align: left;
                padding: 10px 12px;
                border: none;
                border-left: 3px solid transparent;
                border-radius: 6px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2b2926; color: #ffffff; }
        """
        self._nav_style_active = """
            QPushButton {
                background-color: #302e2b;
                color: #ffffff;
                text-align: left;
                padding: 10px 12px;
                border: none;
                border-left: 3px solid #81b64c;
                border-radius: 6px;
                font-size: 13px;
                font-weight: bold;
            }
        """

        self._btn_play = QPushButton("Chơi cờ")
        self._btn_play.setCursor(Qt.PointingHandCursor)
        self._btn_play.clicked.connect(lambda: self._switch_page(0))
        sb_lay.addWidget(self._btn_play)

        btn_new_side = QPushButton("Chọn chế độ")
        btn_new_side.setCursor(Qt.PointingHandCursor)
        btn_new_side.setStyleSheet(self._nav_style_inactive)
        btn_new_side.clicked.connect(self._show_game_menu)
        sb_lay.addWidget(btn_new_side)

        self._btn_players = QPushButton("Người chơi")
        self._btn_players.setCursor(Qt.PointingHandCursor)
        self._btn_players.clicked.connect(self._open_players)
        sb_lay.addWidget(self._btn_players)

        self._btn_profile = QPushButton("Hồ sơ và lịch sử")
        self._btn_profile.setCursor(Qt.PointingHandCursor)
        self._btn_profile.clicked.connect(self._open_profile)
        sb_lay.addWidget(self._btn_profile)

        self._btn_admin = QPushButton("Quản trị hệ thống")
        self._btn_admin.setCursor(Qt.PointingHandCursor)
        self._btn_admin.clicked.connect(self._open_admin)
        sb_lay.addWidget(self._btn_admin)

        sb_lay.addStretch()

        self._acc_card = QFrame()
        self._acc_card.setStyleSheet(
            "QFrame { background-color: #262421; border: 1px solid #3c3a37; border-radius: 8px; }"
        )
        acc_lay = QHBoxLayout(self._acc_card)
        acc_lay.setContentsMargins(8, 8, 8, 8)
        acc_lay.setSpacing(8)

        self._acc_avatar = QLabel()
        self._acc_avatar.setFixedSize(34, 34)
        self._acc_avatar.setAlignment(Qt.AlignCenter)
        self._acc_avatar.setStyleSheet("padding: 0px; margin: 0px; border: none; background: transparent;")
        acc_lay.addWidget(self._acc_avatar)

        self._acc_label = QLabel("Khách")
        self._acc_label.setFont(QFont("Arial", 10, QFont.Bold))
        self._acc_label.setStyleSheet("color: #ffffff; border: none; background: transparent;")
        self._acc_label.setWordWrap(True)
        acc_lay.addWidget(self._acc_label, stretch=1)
        sb_lay.addWidget(self._acc_card)

        self._btn_login = QPushButton("Đăng nhập")
        self._btn_login.setCursor(Qt.PointingHandCursor)
        self._btn_login.setStyleSheet("""
            QPushButton {
                background-color: #81b64c; color: #ffffff;
                border: none; border-radius: 6px; padding: 8px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #95c95f; }
        """)
        self._btn_login.clicked.connect(lambda: self._open_auth("login"))
        sb_lay.addWidget(self._btn_login)

        self._btn_register = QPushButton("Đăng ký")
        self._btn_register.setCursor(Qt.PointingHandCursor)
        self._btn_register.setStyleSheet("""
            QPushButton {
                background-color: #3c3a37; color: #e6e6e6;
                border: none; border-radius: 6px; padding: 8px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #4d4a46; }
        """)
        self._btn_register.clicked.connect(lambda: self._open_auth("register"))
        sb_lay.addWidget(self._btn_register)

        self._btn_logout = QPushButton("Đăng xuất")
        self._btn_logout.setCursor(Qt.PointingHandCursor)
        self._btn_logout.setStyleSheet("""
            QPushButton {
                background-color: #922b21; color: #ffffff;
                border: none; border-radius: 6px; padding: 8px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #c0392b; }
        """)
        self._btn_logout.clicked.connect(self._on_logout_clicked)
        sb_lay.addWidget(self._btn_logout)

        root.addWidget(sidebar)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, stretch=1)

        play_page = QWidget()
        play_lay = QHBoxLayout(play_page)
        play_lay.setContentsMargins(16, 14, 16, 14)
        play_lay.setSpacing(16)

        board_col = QVBoxLayout()
        board_col.setSpacing(8)
        self.top_bar = PlayerBar("Máy")
        self.board_widget = BoardWidget()
        self.bottom_bar = PlayerBar("Bạn")
        board_col.addWidget(self.top_bar)
        board_col.addWidget(self.board_widget, stretch=1)
        board_col.addWidget(self.bottom_bar)
        play_lay.addLayout(board_col, stretch=1)

        self.info_panel = InfoPanel()
        self.info_panel.setStyleSheet(
            "QWidget { background-color: #262421; color: #e6e6e6; border-radius: 10px; }"
        )
        play_lay.addWidget(self.info_panel)
        self._stack.addWidget(play_page)

        self._profile_view = ProfileView()
        self._profile_view.back_to_board.connect(lambda: self._switch_page(0))
        self._profile_view.profile_updated.connect(self._on_profile_updated)
        self._stack.addWidget(self._profile_view)

        self._admin_view = AdminView()
        self._admin_view.back_to_board.connect(lambda: self._switch_page(0))
        self._stack.addWidget(self._admin_view)

        self._players_view = PlayersView()
        self._players_view.back_to_board.connect(lambda: self._switch_page(0))
        self._stack.addWidget(self._players_view)

        self.top_bar.profile_clicked.connect(lambda: self._open_player_profile(is_top=True))
        self.bottom_bar.profile_clicked.connect(lambda: self._open_player_profile(is_top=False))

        self.board_widget.move_made.connect(self._on_human_move)
        self.info_panel.new_game_clicked.connect(self._show_game_menu)
        self.info_panel.flip_clicked.connect(self._flip_board)
        self.info_panel.draw_clicked.connect(self._offer_draw)
        self.info_panel.resign_clicked.connect(self._resign)
        self.info_panel.copy_room_clicked.connect(self._copy_room_code)
        self.info_panel.chat_sent.connect(self._send_p2p_chat)
        self.info_panel.ice_restart_clicked.connect(self._manual_ice_restart)

        self._state.set_mode(GameMode.PVE, ai_level=AiLevel.MEDIUM, human_color=chess.WHITE)
        self.board_widget.set_allowed_color(chess.WHITE)
        self.info_panel.set_pve_mode(AiLevel.LABELS[AiLevel.MEDIUM])
        self._sync_auth_ui()
        self._switch_page(0)
        self._refresh_bars_and_status()

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("F"), self).activated.connect(self._flip_board)
        QShortcut(QKeySequence("N"), self).activated.connect(self._show_game_menu)
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self._toggle_p2p_log)

    def _append_p2p_log(self, line: str) -> None:
        self._p2p_logs.append(line)
        if len(self._p2p_logs) > 400:
            self._p2p_logs = self._p2p_logs[-400:]
        if self._log_text_view is not None:
            self._log_text_view.appendPlainText(line)

    def _toggle_p2p_log(self) -> None:
        if self._log_dialog is None:
            dlg = QDialog(self)
            dlg.setWindowTitle("Nhật ký kết nối")
            dlg.resize(680, 420)
            dlg.setStyleSheet("background-color: #21201d; color: #e6e6e6;")
            lay = QVBoxLayout(dlg)
            lay.setContentsMargins(12, 12, 12, 12)
            lay.setSpacing(8)

            view = QPlainTextEdit()
            view.setReadOnly(True)
            view.setFont(QFont("Consolas", 10))
            view.setStyleSheet(
                "background-color: #161512; color: #81b64c; border: 1px solid #3c3a37; border-radius: 6px; padding: 6px;"
            )
            lay.addWidget(view, stretch=1)

            btn_row = QHBoxLayout()
            btn_copy = QPushButton("Sao chép nhật ký")
            btn_copy.setStyleSheet(
                "background-color: #81b64c; color: #ffffff; font-weight: bold; border-radius: 5px; padding: 6px 14px;"
            )
            btn_copy.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(self._p2p_logs)))
            btn_row.addWidget(btn_copy)

            btn_clear = QPushButton("Xóa nhật ký")
            btn_clear.setStyleSheet(
                "background-color: #3c3a37; color: #ffffff; font-weight: bold; border-radius: 5px; padding: 6px 14px;"
            )
            btn_clear.clicked.connect(self._clear_p2p_logs)
            btn_row.addWidget(btn_clear)

            btn_row.addStretch()
            btn_close = QPushButton("Đóng")
            btn_close.setStyleSheet(
                "background-color: #3c3a37; color: #ffffff; border-radius: 5px; padding: 6px 14px;"
            )
            btn_close.clicked.connect(dlg.hide)
            btn_row.addWidget(btn_close)
            lay.addLayout(btn_row)

            self._log_dialog = dlg
            self._log_text_view = view

        if self._log_dialog.isVisible():
            self._log_dialog.hide()
        else:
            assert self._log_text_view is not None
            self._log_text_view.setPlainText("\n".join(self._p2p_logs) or "Chưa có nhật ký kết nối.")
            self._log_dialog.show()
            self._log_dialog.raise_()

    def _clear_p2p_logs(self) -> None:
        self._p2p_logs.clear()
        if self._log_text_view is not None:
            self._log_text_view.clear()

    def _switch_page(self, idx: int) -> None:
        self._stack.setCurrentIndex(idx)
        self._btn_play.setStyleSheet(self._nav_style_active if idx == 0 else self._nav_style_inactive)
        self._btn_profile.setStyleSheet(self._nav_style_active if idx == 1 else self._nav_style_inactive)
        self._btn_admin.setStyleSheet(self._nav_style_active if idx == 2 else self._nav_style_inactive)
        self._btn_players.setStyleSheet(self._nav_style_active if idx == 3 else self._nav_style_inactive)

    def _sync_auth_ui(self) -> None:
        is_logged = self._user_profile is not None
        is_admin = bool(is_logged and self._user_profile.get("role") == "admin")

        self._btn_profile.setVisible(is_logged)
        self._btn_admin.setVisible(is_admin)
        self._btn_login.setVisible(not is_logged)
        self._btn_register.setVisible(not is_logged)
        self._btn_logout.setVisible(is_logged)

        if is_logged and self._user_profile is not None:
            u = self._user_profile
            disp = u.get("display_name") or u.get("username") or "Người chơi"
            role_txt = "Quản trị" if is_admin else f"Elo {u.get('elo', 1200)}"
            self._acc_label.setText(f"{disp}\n{role_txt}")
            self._acc_avatar.setPixmap(build_avatar_pixmap(u.get("avatar_b64", ""), disp, 34))
        else:
            self._acc_label.setText("Khách")
            self._acc_avatar.setPixmap(build_avatar_pixmap("", "Khách", 34))

        cur = self._stack.currentIndex()
        if (cur == 1 and not is_logged) or (cur == 2 and not is_admin):
            self._switch_page(0)

    def _on_profile_updated(self, user: dict) -> None:
        if self._user_profile and self._user_profile.get("username") == user.get("username"):
            self._user_profile = user
            self._sync_auth_ui()
            self._refresh_bars_and_status()

    def _open_players(self) -> None:
        self._players_view.set_server(self._server_url)
        self._switch_page(3)

    def _open_profile(self) -> None:
        if not self._user_profile:
            return
        self._profile_view.set_account(self._server_url, self._user_profile["username"])
        self._switch_page(1)

    def _open_admin(self) -> None:
        if not self._user_profile or self._user_profile.get("role") != "admin":
            return
        self._admin_view.set_server(self._server_url)
        self._switch_page(2)

    def _copy_room_code(self) -> None:
        if self._state.room_code:
            QApplication.clipboard().setText(self._state.room_code)
            show_toast(self, f"Đã sao chép mã phòng {self._state.room_code}", "success")

    def _open_auth(self, mode: str = "login") -> None:
        dlg = AuthDialog(self._server_url, self, initial_mode=mode)
        if dlg.exec() == AuthDialog.Accepted and dlg.user_profile is not None:
            self._user_profile = dlg.user_profile
            self._sync_auth_ui()
            self._refresh_bars_and_status()
            disp = self._user_profile.get("display_name") or self._user_profile["username"]
            show_toast(self, f"Xin chào {disp}", "success")

    def _on_logout_clicked(self) -> None:
        if self._user_profile is None:
            return
        ok = show_confirm(
            self,
            "Đăng xuất",
            "Bạn muốn đăng xuất khỏi tài khoản hiện tại?",
            confirm_text="Đăng xuất",
            cancel_text="Hủy",
            danger=True,
        )
        if not ok:
            return
        self._user_profile = None
        self._sync_auth_ui()
        self._refresh_bars_and_status()
        show_toast(self, "Đã đăng xuất tài khoản", "info")

    def _show_game_menu(self) -> None:
        self._switch_page(0)
        default_name = self._user_profile["username"] if self._user_profile else "Người chơi"
        dlg = GameMenuDialog(self, default_name=default_name)
        if dlg.exec() != GameMenuDialog.Accepted:
            return
        self._start_new_from_menu(dlg)

    def _start_new_from_menu(self, dlg: GameMenuDialog) -> None:
        self._cancel_worker()
        self._clock_timer.stop()

        self._state.set_mode(
            mode=dlg.selected_mode,
            ai_level=dlg.selected_level,
            human_color=dlg.human_color,
        )
        self._time_limit_sec = dlg.time_seconds
        self._white_sec = self._time_limit_sec
        self._black_sec = self._time_limit_sec

        self.board_widget.reset()
        self.board_widget.set_allowed_color(None)
        self.board_widget.setEnabled(True)
        self.info_panel.clear_history()
        self._opponent_profile = None

        if self._state.is_pve:
            level_name = AiLevel.LABELS.get(self._state.ai_level, "")
            self.info_panel.set_pve_mode(level_name)
            self.board_widget.set_allowed_color(self._state.human_color)
            if self._state.human_color == chess.BLACK:
                self.board_widget.flip()
                self._trigger_ai()
            if self._time_limit_sec > 0:
                self._clock_timer.start()
        elif self._state.is_online:
            self._start_online_game(dlg)

        self._refresh_bars_and_status()

    def _restart_current_offline_game(self) -> None:
        self._cancel_worker()
        self._clock_timer.stop()
        self._state.is_game_over = False
        self._state.move_history.clear()
        self._white_sec = self._time_limit_sec
        self._black_sec = self._time_limit_sec

        self.board_widget.reset()
        self.board_widget.setEnabled(True)
        self.info_panel.clear_history()

        level_name = AiLevel.LABELS.get(self._state.ai_level, "")
        self.info_panel.set_pve_mode(level_name)
        self.board_widget.set_allowed_color(self._state.human_color)
        if self._state.human_color == chess.BLACK and not self.board_widget._flip:
            self.board_widget.flip()
        if self._state.human_color == chess.BLACK:
            self._trigger_ai()
        if self._time_limit_sec > 0:
            self._clock_timer.start()
        self._refresh_bars_and_status()

    def _on_clock_tick(self) -> None:
        if self._state.is_game_over or self._time_limit_sec <= 0:
            self._clock_timer.stop()
            return
        if self._state.is_online and not self._state.room_code:
            return
        board = self.board_widget.board
        if board.turn == chess.WHITE:
            self._white_sec = max(0, self._white_sec - 1)
            if self._white_sec == 0:
                self._handle_timeout(winner="black")
                return
        else:
            self._black_sec = max(0, self._black_sec - 1)
            if self._black_sec == 0:
                self._handle_timeout(winner="white")
                return
        self._refresh_bars_and_status()

    def _handle_timeout(self, winner: str) -> None:
        self._clock_timer.stop()
        self._cancel_worker()
        self._state.is_game_over = True
        self.board_widget.setEnabled(False)
        w_text = "Trắng thắng" if winner == "white" else "Đen thắng"
        self._record_finished_game(winner, "Timeout")
        self._present_end_dialog("Hết giờ", f"{w_text} do đối thủ hết thời gian.")

    def _flip_board(self) -> None:
        self.board_widget.flip()
        self._refresh_bars_and_status()

    def _get_player_info(self) -> tuple[dict, dict]:
        if self._user_profile:
            me = {
                "username": self._user_profile["username"],
                "display_name": self._user_profile.get("display_name") or self._user_profile["username"],
                "elo": self._user_profile.get("elo", 1200),
                "avatar_b64": self._user_profile.get("avatar_b64", ""),
                "clickable": True,
                "is_me": True,
                "is_bot": False,
            }
        else:
            me = {
                "username": "Bạn",
                "display_name": "Bạn",
                "elo": 1200,
                "avatar_b64": "",
                "clickable": False,
                "is_me": True,
                "is_bot": False,
            }

        if self._state.is_pve:
            lvl_name = AiLevel.LABELS.get(self._state.ai_level, "Máy")
            bot = {
                "username": f"Máy - {lvl_name}",
                "display_name": f"Máy - {lvl_name}",
                "elo": AiLevel.ELO.get(self._state.ai_level, 1200),
                "avatar_b64": "",
                "clickable": False,
                "is_me": False,
                "is_bot": True,
            }
            return (me, bot) if self._state.human_color == chess.WHITE else (bot, me)

        opp_uname = self._state.opponent_name or "Đối thủ"
        if self._opponent_profile:
            opp = {
                "username": self._opponent_profile.get("username") or opp_uname,
                "display_name": self._opponent_profile.get("display_name") or opp_uname,
                "elo": self._opponent_profile.get("elo", 1200),
                "avatar_b64": self._opponent_profile.get("avatar_b64", ""),
                "clickable": True,
                "is_me": False,
                "is_bot": False,
            }
        else:
            opp = {
                "username": opp_uname,
                "display_name": opp_uname,
                "elo": 1200,
                "avatar_b64": "",
                "clickable": bool(self._state.opponent_name),
                "is_me": False,
                "is_bot": False,
            }
        return (me, opp) if self._state.online_color == chess.WHITE else (opp, me)

    def _get_player_names(self) -> tuple[str, int | None, str, int | None]:
        w_info, b_info = self._get_player_info()
        return w_info["username"], w_info["elo"], b_info["username"], b_info["elo"]

    def _open_player_profile(self, is_top: bool) -> None:
        w_info, b_info = self._get_player_info()
        flipped = self.board_widget._flip
        target = (w_info if flipped else b_info) if is_top else (b_info if flipped else w_info)
        if not target.get("clickable"):
            return
        if target.get("is_me") and self._user_profile:
            prof = self._user_profile
            fresh, my_games, _ = fetch_profile(self._server_url, prof["username"])
            if fresh is not None:
                self._user_profile = fresh
                self._sync_auth_ui()
                prof = fresh
            PlayerProfileDialog(prof, self, games=my_games).exec()
            return
        opp_uname = target.get("username", "")
        fresh, opp_games, _ = fetch_profile(self._server_url, opp_uname)
        if fresh is not None:
            self._opponent_profile = fresh
            self._refresh_bars_and_status()
            PlayerProfileDialog(fresh, self, games=opp_games).exec()
        elif self._opponent_profile:
            PlayerProfileDialog(self._opponent_profile, self).exec()
        else:
            PlayerProfileDialog(
                {
                    "username": opp_uname,
                    "display_name": target.get("display_name", opp_uname),
                    "elo": target.get("elo", 1200),
                    "avatar_b64": "",
                    "wins": 0,
                    "draws": 0,
                    "losses": 0,
                    "bio": "",
                },
                self,
            ).exec()

    def _refresh_bars_and_status(self) -> None:
        board = self.board_widget.board
        self.info_panel.update_state(board)

        w_info, b_info = self._get_player_info()
        flipped = self.board_widget._flip
        w_active = (not self._state.is_game_over) and (board.turn == chess.WHITE)
        b_active = (not self._state.is_game_over) and (board.turn == chess.BLACK)

        w_clock = self._white_sec if self._time_limit_sec > 0 else None
        b_clock = self._black_sec if self._time_limit_sec > 0 else None

        if not flipped:
            self.top_bar.set_player(
                b_info["display_name"], b_info["elo"], b_info["avatar_b64"], b_info["clickable"], b_info["is_bot"]
            )
            self.top_bar.update_captured(board, chess.BLACK)
            self.top_bar.set_clock(b_clock, b_active)

            self.bottom_bar.set_player(
                w_info["display_name"], w_info["elo"], w_info["avatar_b64"], w_info["clickable"], w_info["is_bot"]
            )
            self.bottom_bar.update_captured(board, chess.WHITE)
            self.bottom_bar.set_clock(w_clock, w_active)
        else:
            self.top_bar.set_player(
                w_info["display_name"], w_info["elo"], w_info["avatar_b64"], w_info["clickable"], w_info["is_bot"]
            )
            self.top_bar.update_captured(board, chess.WHITE)
            self.top_bar.set_clock(w_clock, w_active)

            self.bottom_bar.set_player(
                b_info["display_name"], b_info["elo"], b_info["avatar_b64"], b_info["clickable"], b_info["is_bot"]
            )
            self.bottom_bar.update_captured(board, chess.BLACK)
            self.bottom_bar.set_clock(b_clock, b_active)

    def _on_human_move(self, move: chess.Move) -> None:
        board = self.board_widget.board
        san_str = self._get_san(board, move)
        is_white = board.turn == chess.BLACK
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self._refresh_bars_and_status()

        if self._state.is_online and self._net_worker:
            self._net_worker.send_move(
                move.uci(),
                seq=len(board.move_stack),
                fen=board.fen(),
            )

        if board.is_game_over():
            self._show_game_over(board)
            return

        if self._state.is_ai_turn(board):
            self._trigger_ai()

    def _start_online_game(self, dlg: GameMenuDialog) -> None:
        self.board_widget.setEnabled(False)
        msg = "Đang tìm đối thủ ngẫu nhiên..." if dlg.online_action == "quick" else "Đang kết nối máy chủ..."
        self.info_panel.set_online_waiting(msg)

        self._net_worker = NetworkWorker(
            server_url=dlg.online_server_url,
            action=dlg.online_action,
            player_name=dlg.online_player_name,
            room_code=dlg.online_room_code,
            parent=self,
        )
        self._net_worker.room_created.connect(self._on_online_room_created)
        self._net_worker.queue_waiting.connect(lambda t: self.info_panel.set_online_waiting(t, show_copy=False))
        self._net_worker.match_found.connect(self._on_online_match_found)
        self._net_worker.p2p_ready.connect(self._on_online_p2p_ready)
        self._net_worker.opponent_move.connect(self._on_online_opponent_move)
        self._net_worker.chat_received.connect(self.info_panel.add_chat_message)
        self._net_worker.sync_requested.connect(self._on_online_sync_requested)
        self._net_worker.sync_state_received.connect(self._on_online_sync_state)
        self._net_worker.reconnecting.connect(self.info_panel.set_ai_status)
        self._net_worker.opponent_resigned.connect(self._on_online_opponent_resigned)
        self._net_worker.draw_offered.connect(self._on_online_draw_offered)
        self._net_worker.draw_accepted.connect(self._on_online_draw_accepted)
        self._net_worker.draw_declined.connect(
            lambda: self.info_panel.set_ai_status("Đối thủ đã từ chối cầu hòa.")
        )
        self._net_worker.rematch_offered.connect(self._on_online_rematch_offered)
        self._net_worker.rematch_accepted.connect(self._reset_online_rematch)
        self._net_worker.opponent_left.connect(self._on_online_opponent_left)
        self._net_worker.transport_changed.connect(self._on_online_transport_changed)
        self._net_worker.error_occurred.connect(self._on_online_error)
        self._net_worker.log_event.connect(self._append_p2p_log)
        self._net_worker.start()

    def _on_online_room_created(self, room_code: str) -> None:
        self._state.room_code = room_code
        self.info_panel.set_online_waiting(
            f"Mã phòng: {room_code}\nGửi mã này cho bạn bè để vào bàn.",
            show_copy=True,
        )

    def _on_online_match_found(self, room_code: str, color_str: str, opponent_name: str) -> None:
        my_color = chess.WHITE if color_str == "white" else chess.BLACK
        self._state.room_code = room_code
        self._state.online_color = my_color
        self._state.opponent_name = opponent_name
        self._state.is_game_over = False

        opp_user, _, _ = fetch_profile(self._server_url, opponent_name)
        self._opponent_profile = opp_user
        opp_disp = (opp_user.get("display_name") or opponent_name) if opp_user else opponent_name

        self.board_widget.reset()
        self.board_widget.set_allowed_color(my_color)
        if my_color == chess.BLACK and not self.board_widget._flip:
            self.board_widget.flip()
        self.board_widget.setEnabled(False)
        self.info_panel.clear_history()
        self.info_panel.clear_chat()
        self.info_panel.set_online_mode(room_code, opp_disp, my_color)
        self._refresh_bars_and_status()

    def _on_online_p2p_ready(self) -> None:
        if not self._state.is_online:
            return
        self.board_widget.setEnabled(True)
        if self._time_limit_sec > 0:
            self._clock_timer.start()

    def _send_p2p_chat(self, text: str) -> None:
        if not self._state.is_online or not self._net_worker:
            return
        self._net_worker.send_chat(text)
        my_name = self._user_profile["username"] if self._user_profile else "Bạn"
        self.info_panel.add_chat_message(my_name, text)

    def _manual_ice_restart(self) -> None:
        if self._state.is_online and self._net_worker:
            self._net_worker.trigger_ice_restart()

    @staticmethod
    def _fen_key(fen: str) -> str:
        return " ".join(fen.split()[:4])

    def _on_online_opponent_move(self, uci: str, seq: int, expected_fen: str) -> None:
        if not self._state.is_online:
            return
        board = self.board_widget.board
        expected_seq = len(board.move_stack) + 1
        if seq > 0 and seq != expected_seq:
            self.info_panel.set_ai_status("Phát hiện lệch thứ tự nước đi - Đang đồng bộ lại")
            if self._net_worker:
                self._net_worker.send_sync_request()
            return
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            return
        if move not in board.legal_moves:
            self.info_panel.set_ai_status("Phát hiện lệch bàn cờ - Đang đồng bộ lại")
            if self._net_worker:
                self._net_worker.send_sync_request()
            return

        san_str = board.san(move)
        self.board_widget.apply_move(move)
        if expected_fen and self._fen_key(board.fen()) != self._fen_key(expected_fen):
            self.info_panel.set_ai_status("Phát hiện lệch trạng thái bàn cờ - Đang đồng bộ lại")
            if self._net_worker:
                self._net_worker.send_sync_request()
            return

        is_white = board.turn == chess.BLACK
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self._refresh_bars_and_status()

        if board.is_game_over():
            self._show_game_over(board)

    def _on_online_sync_requested(self) -> None:
        if not self._state.is_online or not self._net_worker:
            return
        board = self.board_widget.board
        moves_uci = [m.uci() for m in board.move_stack]
        self._net_worker.send_sync_state(moves_uci, board.fen(), len(moves_uci))

    def _on_online_sync_state(self, moves_uci: list, fen: str, seq: int) -> None:
        if not self._state.is_online:
            return
        cur_board = self.board_widget.board
        if seq < len(cur_board.move_stack):
            return
        if seq == len(cur_board.move_stack) and fen and self._fen_key(cur_board.fen()) == self._fen_key(fen):
            return

        rebuilt = chess.Board()
        self.info_panel.clear_history()
        ok = True
        for uci in moves_uci:
            try:
                m = chess.Move.from_uci(str(uci))
                if m in rebuilt.legal_moves:
                    san = rebuilt.san(m)
                    rebuilt.push(m)
                    self.info_panel.add_move(san, rebuilt.fullmove_number, rebuilt.turn == chess.BLACK)
                else:
                    ok = False
                    break
            except ValueError:
                ok = False
                break

        if not ok and fen:
            rebuilt.set_fen(fen)

        self.board_widget.board = rebuilt
        self.board_widget._selected = None
        self.board_widget._legal_dsts = set()
        self.board_widget._last_move = rebuilt.peek() if rebuilt.move_stack else None
        self.board_widget.update()
        self._refresh_bars_and_status()
        self.info_panel.set_ai_status(f"Đã tự động đồng bộ bàn cờ ở nước thứ {len(rebuilt.move_stack)}")

    def _on_online_transport_changed(self, transport: str) -> None:
        if self._state.is_online and self._state.room_code:
            self.info_panel.set_ai_status(f"Kênh: {transport}")

    def _on_online_draw_offered(self) -> None:
        if not self._state.is_online or self._state.is_game_over:
            return
        opp = (self._opponent_profile.get("display_name") if self._opponent_profile else None) or self._state.opponent_name
        accept = show_confirm(
            self,
            "Lời đề nghị hòa cờ",
            f"Đối thủ {opp} xin cầu hòa. Bạn đồng ý không?",
            confirm_text="Đồng ý hòa",
            cancel_text="Từ chối",
        )
        if self._net_worker:
            self._net_worker.send_draw_response(accept)
        if accept:
            self._on_online_draw_accepted()

    def _on_online_draw_accepted(self) -> None:
        self._clock_timer.stop()
        self._state.is_game_over = True
        self.board_widget.setEnabled(False)
        self._record_finished_game("draw", "Draw by agreement")
        self._present_end_dialog("Hòa cờ", "Hai bên đã đồng ý hòa cờ.")

    def _on_online_rematch_offered(self) -> None:
        if not self._state.is_online:
            return
        opp = (self._opponent_profile.get("display_name") if self._opponent_profile else None) or self._state.opponent_name
        ok = show_confirm(
            self,
            "Đề nghị tái đấu",
            f"Đối thủ {opp} muốn chơi ván mới. Bạn đồng ý không?",
            confirm_text="Đồng ý",
            cancel_text="Từ chối",
        )
        if ok and self._net_worker:
            self._net_worker.send_rematch_accept()
            self._reset_online_rematch()

    def _reset_online_rematch(self) -> None:
        self._clock_timer.stop()
        self._state.online_color = not self._state.online_color
        self._state.is_game_over = False
        self._white_sec = self._time_limit_sec
        self._black_sec = self._time_limit_sec
        self.board_widget.reset()
        self.board_widget.set_allowed_color(self._state.online_color)
        if (self._state.online_color == chess.BLACK) != self.board_widget._flip:
            self.board_widget.flip()
        self.board_widget.setEnabled(True)
        self.info_panel.clear_history()
        opp = (self._opponent_profile.get("display_name") if self._opponent_profile else None) or self._state.opponent_name
        self.info_panel.set_online_mode(
            self._state.room_code, opp, self._state.online_color, "Kết nối trực tiếp"
        )
        if self._time_limit_sec > 0:
            self._clock_timer.start()
        self._refresh_bars_and_status()

    def _on_online_opponent_resigned(self) -> None:
        if not self._state.is_online:
            return
        self._clock_timer.stop()
        self.board_widget.setEnabled(False)
        self._state.is_game_over = True
        winner = "white" if self._state.online_color == chess.WHITE else "black"
        self._record_finished_game(winner, "Resign")
        opp = (self._opponent_profile.get("display_name") if self._opponent_profile else None) or self._state.opponent_name
        self._present_end_dialog(
            "Chiến thắng",
            f"Đối thủ {opp} đã đầu hàng. Bạn giành chiến thắng.",
        )

    def _on_online_opponent_left(self, reason: str) -> None:
        if not self._state.is_online or self._state.is_game_over:
            return
        self._clock_timer.stop()
        self.board_widget.setEnabled(False)
        self._state.is_game_over = True
        winner = "white" if self._state.online_color == chess.WHITE else "black"
        self.info_panel.set_ai_status("Đối thủ đã thoát - Bạn thắng")
        self._record_finished_game(winner, "Opponent Left")
        self._present_end_dialog(
            "Chiến thắng",
            f"{reason}\nBạn tự động giành chiến thắng.",
        )

    def _on_online_error(self, message: str) -> None:
        self._cancel_worker()
        self._clock_timer.stop()
        self._opponent_profile = None
        self._state.set_mode(GameMode.PVE, ai_level=AiLevel.MEDIUM, human_color=chess.WHITE)
        self.board_widget.reset()
        self.board_widget.set_allowed_color(chess.WHITE)
        self.board_widget.setEnabled(True)
        self.info_panel.set_pve_mode(AiLevel.LABELS[AiLevel.MEDIUM])
        self._refresh_bars_and_status()
        show_warning(self, "Lỗi kết nối trực tuyến", message)

    def _trigger_ai(self) -> None:
        self._cancel_worker()
        self.board_widget.setEnabled(False)

        self._worker = AIWorker(
            board=self.board_widget.board,
            level=self._state.ai_level,
            parent=self,
        )
        self._worker.status_update.connect(self.info_panel.set_ai_status)
        self._worker.move_ready.connect(self._on_ai_move)
        self._worker.thinking_finished.connect(self._on_ai_done)
        self._worker.start()

    def _on_ai_move(self, move: chess.Move) -> None:
        board = self.board_widget.board
        if move not in board.legal_moves:
            return
        san_str = board.san(move)
        self.board_widget.apply_move(move)
        board = self.board_widget.board
        is_white = board.turn == chess.BLACK
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self._refresh_bars_and_status()

        if board.is_game_over():
            self._show_game_over(board)

    def _on_ai_done(self) -> None:
        self.board_widget.setEnabled(True)
        self._worker = None

    def _cancel_worker(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(500)
        self._worker = None

        if self._net_worker:
            if self._net_worker.isRunning():
                self._net_worker.stop()
                self._net_worker.wait(800)
            self._net_worker = None

    def _offer_draw(self) -> None:
        if self._state.is_game_over or not self._state.is_online or not self._net_worker:
            return
        self._net_worker.send_draw_offer()
        self.info_panel.set_ai_status("Đã gửi lời đề nghị hòa cờ tới đối thủ.")

    def _resign(self) -> None:
        if self._state.is_game_over:
            self._restart_current_offline_game()
            return
        ok = show_confirm(
            self,
            "Đầu hàng",
            "Bạn chắc chắn muốn đầu hàng và kết thúc ván đấu này?",
            confirm_text="Đầu hàng",
            cancel_text="Tiếp tục chơi",
            danger=True,
        )
        if not ok:
            return

        self._clock_timer.stop()
        self._state.is_game_over = True
        self.board_widget.setEnabled(False)

        if self._state.is_online and self._net_worker:
            self._net_worker.send_resign()
            winner = "black" if self._state.online_color == chess.WHITE else "white"
            opp_side = "Đen" if winner == "black" else "Trắng"
            self._record_finished_game(winner, "Resign")
            self._present_end_dialog("Đầu hàng", f"Bạn đã đầu hàng. {opp_side} thắng.")
            return

        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(500)
        self._worker = None
        winner = "black" if self._state.human_color == chess.WHITE else "white"
        opp_side = "Đen" if winner == "black" else "Trắng"
        self._record_finished_game(winner, "Resign")
        self._present_end_dialog("Đầu hàng", f"Bạn đã đầu hàng. {opp_side} thắng.")

    def _show_game_over(self, board: chess.Board) -> None:
        self._clock_timer.stop()
        if not self._state.is_online:
            self._cancel_worker()
        self._state.is_game_over = True
        self.board_widget.setEnabled(False)

        outcome = board.outcome()
        if outcome:
            term = outcome.termination.name.replace("_", " ").title()
            term_vi = format_termination_vi(term)
            if outcome.winner is chess.WHITE:
                winner = "white"
                msg = f"Trắng thắng - {term_vi}"
            elif outcome.winner is chess.BLACK:
                winner = "black"
                msg = f"Đen thắng - {term_vi}"
            else:
                winner = "draw"
                msg = f"Hòa cờ - {term_vi}"
        else:
            term = "Finished"
            winner = "draw"
            msg = f"Kết quả: {board.result()}"

        self._record_finished_game(winner, term)
        self._present_end_dialog("Kết thúc ván đấu", msg)

    def _present_end_dialog(self, title: str, message: str) -> None:
        replay_label = "Đề nghị tái đấu" if self._state.is_online else "Chơi lại"
        action = show_game_over_dialog(self, title, message, replay_text=replay_label)
        if action == "replay":
            if self._state.is_online and self._net_worker:
                self._net_worker.send_rematch_offer()
                self.info_panel.set_ai_status("Đã gửi lời đề nghị tái đấu")
            else:
                self._restart_current_offline_game()
        elif action == "menu":
            self._show_game_menu()

    def _record_finished_game(self, winner: str, termination: str) -> None:
        w_name, _, b_name, _ = self._get_player_names()
        game = chess.pgn.Game.from_board(self.board_widget.board)
        post_game_result(
            server_url=self._server_url,
            white_player=w_name,
            black_player=b_name,
            winner=winner,
            termination=termination,
            mode=self._state.mode,
            pgn=str(game),
        )

    @staticmethod
    def _get_san(board: chess.Board, move: chess.Move) -> str:
        try:
            tmp = board.copy()
            tmp.pop()
            return tmp.san(move)
        except Exception:
            return move.uci()

    def closeEvent(self, event) -> None:
        self._clock_timer.stop()
        self._cancel_worker()
        super().closeEvent(event)
