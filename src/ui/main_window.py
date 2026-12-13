"""
MainWindow: Giao diện chính phong cách Chess.com (Desktop Python PySide6, không emoji, ẩn Server URL).
3 chế độ: Người vs Người (Tìm trận P2P), Người vs Máy (PvE), Tự tạo bàn đấu (Phòng bạn bè P2P).
"""
from __future__ import annotations

import chess
import chess.pgn
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from src.ai.worker import AIWorker
from src.core.constants import AiLevel, DEFAULT_SERVER_URL, GameMode
from src.core.game_state import GameState
from src.network.worker import NetworkWorker

from .api_client import post_game_result
from .auth_dialog import AuthDialog
from .board_widget import BoardWidget
from .game_menu import GameMenuDialog
from .info_panel import InfoPanel
from .player_bar import PlayerBar
from .profile_view import ProfileView


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Chess - VKU")
        self.setMinimumSize(940, 620)

        self._state = GameState()
        self._worker: AIWorker | None = None
        self._net_worker: NetworkWorker | None = None

        self._server_url: str = DEFAULT_SERVER_URL
        self._user_profile: dict | None = None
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

        # Left Sidebar (Chess.com style)
        sidebar = QWidget()
        sidebar.setFixedWidth(185)
        sidebar.setStyleSheet("background-color: #21201d;")
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 16)
        sb_lay.setSpacing(8)

        brand = QLabel("CHESS VKU")
        brand.setFont(QFont("Arial", 15, QFont.Bold))
        brand.setStyleSheet("color: #81b64c; padding-bottom: 6px;")
        brand.setAlignment(Qt.AlignCenter)
        sb_lay.addWidget(brand)

        _NAV_STYLE = """
            QPushButton {
                background-color: transparent;
                color: #e6e6e6;
                text-align: left;
                padding: 10px 12px;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #302e2b; }
        """
        btn_play = QPushButton("Chơi cờ")
        btn_play.setStyleSheet(_NAV_STYLE)
        btn_play.clicked.connect(lambda: self._switch_page(0))
        sb_lay.addWidget(btn_play)

        btn_new_side = QPushButton("Chọn chế độ")
        btn_new_side.setStyleSheet(_NAV_STYLE)
        btn_new_side.clicked.connect(self._show_game_menu)
        sb_lay.addWidget(btn_new_side)

        btn_profile = QPushButton("Hồ sơ & Lịch sử")
        btn_profile.setStyleSheet(_NAV_STYLE)
        btn_profile.clicked.connect(self._open_profile)
        sb_lay.addWidget(btn_profile)

        sb_lay.addStretch()

        self._acc_label = QLabel("Khách (Guest)")
        self._acc_label.setFont(QFont("Arial", 11, QFont.Bold))
        self._acc_label.setStyleSheet(
            "color: #ffffff; background-color: #262421; padding: 8px; border-radius: 6px;"
        )
        self._acc_label.setWordWrap(True)
        sb_lay.addWidget(self._acc_label)

        self._btn_auth = QPushButton("Đăng nhập / Đăng ký")
        self._btn_auth.setStyleSheet("""
            QPushButton {
                background-color: #81b64c; color: #ffffff;
                border: none; border-radius: 6px; padding: 8px;
                font-size: 12px; font-weight: bold;
            }
            QPushButton:hover { background-color: #95c95f; }
        """)
        self._btn_auth.clicked.connect(self._on_auth_clicked)
        sb_lay.addWidget(self._btn_auth)

        root.addWidget(sidebar)

        # Stacked Pages (0 = Board, 1 = Profile)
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
        self._stack.addWidget(self._profile_view)

        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("background-color: #21201d; color: #bababa;")
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(
            "Kéo-thả hoặc chạm để đi quân | Phím tắt: Ctrl+Z = Hoàn tác, F = Lật bàn, N = Ván mới, Ctrl+L = Xem Log P2P"
        )

        # Signals
        self.board_widget.move_made.connect(self._on_human_move)
        self.info_panel.new_game_clicked.connect(self._show_game_menu)
        self.info_panel.flip_clicked.connect(self._flip_board)
        self.info_panel.undo_clicked.connect(self._undo)
        self.info_panel.draw_clicked.connect(self._offer_draw)
        self.info_panel.resign_clicked.connect(self._resign)
        self.info_panel.copy_room_clicked.connect(self._copy_room_code)
        self.info_panel.chat_sent.connect(self._send_p2p_chat)
        self.info_panel.ice_restart_clicked.connect(self._manual_ice_restart)

        # Mặc định khởi động vào Người vs Máy (Trung bình)
        self._state.set_mode(GameMode.PVE, ai_level=AiLevel.MEDIUM, human_color=chess.WHITE)
        self.board_widget.set_allowed_color(chess.WHITE)
        self.info_panel.set_pve_mode(AiLevel.LABELS[AiLevel.MEDIUM])
        self._refresh_bars_and_status()

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+Z"), self).activated.connect(self._undo)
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
            dlg.setWindowTitle("Log kết nối P2P (Ctrl+L)")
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
            btn_copy = QPushButton("Sao chép Log")
            btn_copy.setStyleSheet(
                "background-color: #81b64c; color: #ffffff; font-weight: bold; border-radius: 5px; padding: 6px 14px;"
            )
            btn_copy.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(self._p2p_logs)))
            btn_row.addWidget(btn_copy)

            btn_clear = QPushButton("Xóa Log")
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
            self._log_text_view.setPlainText("\n".join(self._p2p_logs) or "Chưa có log kết nối P2P.")
            self._log_dialog.show()
            self._log_dialog.raise_()

    def _clear_p2p_logs(self) -> None:
        self._p2p_logs.clear()
        if self._log_text_view is not None:
            self._log_text_view.clear()

    def _switch_page(self, idx: int) -> None:
        self._stack.setCurrentIndex(idx)

    def _open_profile(self) -> None:
        uname = self._user_profile["username"] if self._user_profile else None
        self._profile_view.set_account(self._server_url, uname)
        self._switch_page(1)

    def _copy_room_code(self) -> None:
        if self._state.room_code:
            QApplication.clipboard().setText(self._state.room_code)
            self.status_bar.showMessage(f"Đã sao chép mã phòng: {self._state.room_code}", 3000)

    def _on_auth_clicked(self) -> None:
        if self._user_profile is not None:
            self._user_profile = None
            self._acc_label.setText("Khách (Guest)")
            self._btn_auth.setText("Đăng nhập / Đăng ký")
            self._refresh_bars_and_status()
            return

        dlg = AuthDialog(self._server_url, self)
        if dlg.exec() == AuthDialog.Accepted and dlg.user_profile is not None:
            self._user_profile = dlg.user_profile
            u = dlg.user_profile
            self._acc_label.setText(f"{u['username']}\nElo: {u['elo']}")
            self._btn_auth.setText("Đăng xuất")
            self._refresh_bars_and_status()

    # ── Game Menu & Reset ─────────────────────────────────────────────────────
    def _show_game_menu(self) -> None:
        self._switch_page(0)
        default_name = self._user_profile["username"] if self._user_profile else "Player"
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

    # ── Clocks & PlayerBars ───────────────────────────────────────────────────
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
        self._present_end_dialog("Hết giờ!", f"{w_text} do đối thủ hết thời gian.")

    def _flip_board(self) -> None:
        self.board_widget.flip()
        self._refresh_bars_and_status()

    def _get_player_names(self) -> tuple[str, int | None, str, int | None]:
        my_name = self._user_profile["username"] if self._user_profile else "Bạn"
        my_elo = self._user_profile["elo"] if self._user_profile else None
        if self._state.is_pve:
            lvl_name = AiLevel.LABELS.get(self._state.ai_level, "Máy")
            if self._state.human_color == chess.WHITE:
                return my_name, my_elo, f"Bot ({lvl_name})", None
            return f"Bot ({lvl_name})", None, my_name, my_elo
        opp = self._state.opponent_name or "Đối thủ"
        if self._state.online_color == chess.WHITE:
            return my_name, my_elo, opp, None
        return opp, None, my_name, my_elo

    def _refresh_bars_and_status(self) -> None:
        board = self.board_widget.board
        self.info_panel.update_state(board)

        w_name, w_elo, b_name, b_elo = self._get_player_names()
        flipped = self.board_widget._flip
        w_active = (not self._state.is_game_over) and (board.turn == chess.WHITE)
        b_active = (not self._state.is_game_over) and (board.turn == chess.BLACK)

        w_clock = self._white_sec if self._time_limit_sec > 0 else None
        b_clock = self._black_sec if self._time_limit_sec > 0 else None

        if not flipped:
            self.top_bar.set_player(b_name, b_elo)
            self.top_bar.update_captured(board, chess.BLACK)
            self.top_bar.set_clock(b_clock, b_active)

            self.bottom_bar.set_player(w_name, w_elo)
            self.bottom_bar.update_captured(board, chess.WHITE)
            self.bottom_bar.set_clock(w_clock, w_active)
        else:
            self.top_bar.set_player(w_name, w_elo)
            self.top_bar.update_captured(board, chess.WHITE)
            self.top_bar.set_clock(w_clock, w_active)

            self.bottom_bar.set_player(b_name, b_elo)
            self.bottom_bar.update_captured(board, chess.BLACK)
            self.bottom_bar.set_clock(b_clock, b_active)

    # ── Người chơi đi ────────────────────────────────────────────────────────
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

    # ── Online Pure P2P (Người vs Người / Tự tạo bàn đấu) ────────────────────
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

        self.board_widget.reset()
        self.board_widget.set_allowed_color(my_color)
        if my_color == chess.BLACK and not self.board_widget._flip:
            self.board_widget.flip()
        self.board_widget.setEnabled(False)
        self.info_panel.clear_history()
        self.info_panel.clear_chat()
        self.info_panel.set_online_mode(room_code, opponent_name, my_color)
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
            self.info_panel.set_ai_status(
                f"Phát hiện lệch thứ tự gói tin (seq {seq} != {expected_seq}) - Đang đồng bộ P2P..."
            )
            if self._net_worker:
                self._net_worker.send_sync_request()
            return
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            return
        if move not in board.legal_moves:
            self.info_panel.set_ai_status("Phát hiện lệch bàn cờ (Desync) - Đang đồng bộ P2P...")
            if self._net_worker:
                self._net_worker.send_sync_request()
            return

        san_str = board.san(move)
        self.board_widget.apply_move(move)
        if expected_fen and self._fen_key(board.fen()) != self._fen_key(expected_fen):
            self.info_panel.set_ai_status("Phát hiện lệch FEN Checksum - Đang đồng bộ P2P...")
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
        self.info_panel.set_ai_status(f"Đã tự động đồng bộ bàn cờ P2P (seq {len(rebuilt.move_stack)})")

    def _on_online_transport_changed(self, transport: str) -> None:
        if self._state.is_online and self._state.room_code:
            self.info_panel.set_ai_status(f"Kênh: {transport}")

    def _on_online_draw_offered(self) -> None:
        if not self._state.is_online or self._state.is_game_over:
            return
        reply = QMessageBox.question(
            self,
            "Lời đề nghị hòa cờ",
            f"Đối thủ ({self._state.opponent_name}) xin cầu hòa. Bạn đồng ý không?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        accept = reply == QMessageBox.Yes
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
        reply = QMessageBox.question(
            self,
            "Đề nghị tái đấu",
            f"Đối thủ ({self._state.opponent_name}) muốn chơi ván mới. Đồng ý?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply == QMessageBox.Yes and self._net_worker:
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
        self.info_panel.set_online_mode(
            self._state.room_code, self._state.opponent_name, self._state.online_color, "WebRTC P2P Direct"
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
        self._present_end_dialog(
            "Chiến thắng!",
            f"Đối thủ ({self._state.opponent_name}) đã đầu hàng. Bạn thắng.",
        )

    def _on_online_opponent_left(self, reason: str) -> None:
        if not self._state.is_online:
            return
        self._clock_timer.stop()
        self.board_widget.setEnabled(False)
        self._state.is_game_over = True
        self.info_panel.set_ai_status(reason)
        self._present_end_dialog("Ngắt kết nối", reason)

    def _on_online_error(self, message: str) -> None:
        self._cancel_worker()
        self._clock_timer.stop()
        self._state.set_mode(GameMode.PVE, ai_level=AiLevel.MEDIUM, human_color=chess.WHITE)
        self.board_widget.reset()
        self.board_widget.set_allowed_color(chess.WHITE)
        self.board_widget.setEnabled(True)
        self.info_panel.set_pve_mode(AiLevel.LABELS[AiLevel.MEDIUM])
        self._refresh_bars_and_status()
        QMessageBox.warning(self, "Lỗi kết nối Online", message)

    # ── AI Worker ─────────────────────────────────────────────────────────────
    def _trigger_ai(self) -> None:
        self._cancel_worker()
        self.board_widget.setEnabled(False)
        self.info_panel.set_board_locked(True)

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
        self.info_panel.set_board_locked(False)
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

    # ── Undo / Draw / Resign / Game Over ─────────────────────────────────────
    def _undo(self) -> None:
        if self._state.is_online or self._state.is_game_over:
            return
        if self._state.is_pve and self._worker and self._worker.isRunning():
            return

        board = self.board_widget.board
        for _ in range(2):
            if not board.move_stack:
                break
            board.pop()
            self.info_panel.pop_last_move()

        self.board_widget._selected = None
        self.board_widget._legal_dsts = set()
        self.board_widget._last_move = board.peek() if board.move_stack else None
        self.board_widget.update()
        self._refresh_bars_and_status()
        self.info_panel.set_ai_status("Máy sẵn sàng")

    def _offer_draw(self) -> None:
        if self._state.is_game_over or not self._state.is_online or not self._net_worker:
            return
        self._net_worker.send_draw_offer()
        self.info_panel.set_ai_status("Đã gửi lời đề nghị hòa cờ tới đối thủ.")

    def _resign(self) -> None:
        if self._state.is_game_over:
            self._restart_current_offline_game()
            return
        reply = QMessageBox.question(
            self,
            "Đầu hàng",
            "Bạn chắc chắn muốn đầu hàng và kết thúc ván đấu này?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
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
        opp_side = "Đen (Máy)" if winner == "black" else "Trắng (Máy)"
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
            if outcome.winner is chess.WHITE:
                winner = "white"
                msg = f"Trắng thắng! ({term})"
            elif outcome.winner is chess.BLACK:
                winner = "black"
                msg = f"Đen thắng! ({term})"
            else:
                winner = "draw"
                msg = f"Hòa cờ! ({term})"
        else:
            term = "Finished"
            winner = "draw"
            msg = f"Kết quả: {board.result()}"

        self._record_finished_game(winner, term)
        self._present_end_dialog("Kết thúc ván đấu", msg)

    def _present_end_dialog(self, title: str, message: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(message)
        replay_label = "Đề nghị tái đấu" if self._state.is_online else "Chơi lại (Bàn mới)"
        btn_replay = box.addButton(replay_label, QMessageBox.AcceptRole)
        btn_menu = box.addButton("Chọn chế độ khác", QMessageBox.ActionRole)
        box.addButton("Đóng", QMessageBox.RejectRole)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_replay:
            if self._state.is_online and self._net_worker:
                self._net_worker.send_rematch_offer()
                self.info_panel.set_ai_status("Đã gửi lời đề nghị tái đấu...")
            else:
                self._restart_current_offline_game()
        elif clicked == btn_menu:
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
