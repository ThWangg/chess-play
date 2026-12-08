"""
MainWindow: Cửa sổ chính của ứng dụng Chess Desktop.
Điều phối BoardWidget, InfoPanel, GameMenuDialog, AIWorker và GameState.
"""
from __future__ import annotations

import chess
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QWidget,
)

from src.core.constants import AiLevel, EndgameLevel, GameMode
from src.core.game_state import GameState
from src.core.puzzles import (
    find_defender_response,
    find_forced_mate_move,
    get_puzzles_by_level,
)
from src.ai.worker import AIWorker
from src.network.worker import NetworkWorker

from .board_widget import BoardWidget
from .info_panel import InfoPanel
from .game_menu import GameMenuDialog


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("♟ Chess - VKU DACS4")
        self.setMinimumSize(760, 560)

        self._state      = GameState()
        self._worker:     AIWorker | None = None        # thread AI hiện tại
        self._net_worker: NetworkWorker | None = None   # thread mạng Online hiện tại

        self._setup_ui()
        self._setup_shortcuts()

    # ── UI setup ──────────────────────────────────────────────────────────────
    def _setup_ui(self) -> None:
        self.setStyleSheet("""
            QMainWindow { background-color: #1a1a2e; }
            QWidget#central { background-color: #1a1a2e; }
        """)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        layout = QHBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        self.board_widget = BoardWidget()
        layout.addWidget(self.board_widget, stretch=1)

        self.info_panel = InfoPanel()
        self.info_panel.setStyleSheet("""
            QWidget {
                background-color: #16213e;
                color: #e0e0e0;
                border-radius: 10px;
            }
        """)
        layout.addWidget(self.info_panel)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self._update_status_bar()

        # Kết nối signal
        self.board_widget.move_made.connect(self._on_human_move)
        self.info_panel.new_game_clicked.connect(self._show_game_menu)
        self.info_panel.flip_clicked.connect(self.board_widget.flip)
        self.info_panel.undo_clicked.connect(self._undo)
        self.info_panel.resign_clicked.connect(self._resign)
        self.info_panel.hint_clicked.connect(self._on_endgame_hint)
        self.info_panel.next_puzzle_clicked.connect(self._next_endgame_puzzle)

        # Khởi tạo trạng thái ban đầu
        self.info_panel.set_pvp_mode()
        self.info_panel.update_state(self.board_widget.board)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+Z"), self).activated.connect(self._undo)
        QShortcut(QKeySequence("F"),      self).activated.connect(self.board_widget.flip)
        QShortcut(QKeySequence("N"),      self).activated.connect(self._show_game_menu)

    def _update_status_bar(self) -> None:
        self.status_bar.showMessage(
            "Kéo-thả quân cờ để di chuyển  |  "
            "Phím tắt: Ctrl+Z = Hoàn tác,  F = Lật bàn,  N = Ván mới"
        )

    # ── Game Menu ─────────────────────────────────────────────────────────────
    def _show_game_menu(self) -> None:
        """Hiện dialog chọn chế độ chơi."""
        dlg = GameMenuDialog(self)
        if dlg.exec() != GameMenuDialog.Accepted:
            return

        self._cancel_worker()   # Dừng AI / Network thread cũ nếu đang chạy

        # Áp dụng cấu hình mới vào GameState
        self._state.set_mode(
            mode          = dlg.selected_mode,
            ai_level      = dlg.selected_level,
            human_color   = dlg.human_color,
            endgame_level = dlg.selected_endgame_level,
        )

        # Reset bàn cờ và UI
        self.board_widget.reset()
        self.info_panel.clear_history()

        if self._state.is_pve:
            level_name = AiLevel.LABELS.get(self._state.ai_level, "")
            self.info_panel.set_pve_mode(level_name)
            # Nếu người chơi cầm Đen → AI đi trước
            if self._state.human_color == chess.BLACK:
                self.board_widget.flip()
                self._trigger_ai()
        elif self._state.is_endgame:
            self._load_current_puzzle()
        elif self._state.is_online:
            self._start_online_game(dlg)
        else:
            self.info_panel.set_pvp_mode()

        self.info_panel.update_state(self.board_widget.board)

    # ── Người chơi đi ────────────────────────────────────────────────────────
    def _on_human_move(self, move: chess.Move) -> None:
        """Nhận signal từ BoardWidget sau khi người chơi kéo thả xong."""
        board = self.board_widget.board

        # Lấy SAN (board đã push rồi)
        san_str = self._get_san(board, move)
        is_white = (board.turn == chess.BLACK)   # sau push turn đã đổi
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self.info_panel.update_state(board)

        if self._state.is_endgame:
            self._handle_endgame_move(board)
            return

        if self._state.is_online and self._net_worker:
            self._net_worker.send_move(move.uci())

        if board.is_game_over():
            self._show_game_over(board)
            return

        # Nếu PvE và đến lượt AI → kích hoạt worker
        if self._state.is_ai_turn(board):
            self._trigger_ai()

    # ── Đánh trực tuyến (Online PvP) ──────────────────────────────────────────
    def _start_online_game(self, dlg: GameMenuDialog) -> None:
        self.board_widget.setEnabled(False)
        self.info_panel.set_online_waiting("🔄 Đang kết nối máy chủ...")

        self._net_worker = NetworkWorker(
            server_url  = dlg.online_server_url,
            action      = dlg.online_action,
            player_name = dlg.online_player_name,
            room_code   = dlg.online_room_code,
            parent      = self,
        )
        self._net_worker.room_created.connect(self._on_online_room_created)
        self._net_worker.queue_waiting.connect(self.info_panel.set_online_waiting)
        self._net_worker.match_found.connect(self._on_online_match_found)
        self._net_worker.opponent_move.connect(self._on_online_opponent_move)
        self._net_worker.opponent_resigned.connect(self._on_online_opponent_resigned)
        self._net_worker.opponent_left.connect(self._on_online_opponent_left)
        self._net_worker.transport_changed.connect(self._on_online_transport_changed)
        self._net_worker.error_occurred.connect(self._on_online_error)
        self._net_worker.start()

    def _on_online_room_created(self, room_code: str) -> None:
        self._state.room_code = room_code
        self.info_panel.set_online_waiting(
            f"🏠 Mã phòng: {room_code}\nChia sẻ mã này để đối thủ vào!"
        )

    def _on_online_match_found(self, room_code: str, color_str: str, opponent_name: str) -> None:
        my_color = chess.WHITE if color_str == "white" else chess.BLACK
        self._state.room_code = room_code
        self._state.online_color = my_color
        self._state.opponent_name = opponent_name

        self.board_widget.reset()
        self.board_widget.set_allowed_color(my_color)
        if my_color == chess.BLACK:
            self.board_widget.flip()
        self.board_widget.setEnabled(True)
        self.info_panel.clear_history()
        self.info_panel.set_online_mode(room_code, opponent_name, my_color)
        self.info_panel.update_state(self.board_widget.board)

    def _on_online_opponent_move(self, uci: str) -> None:
        if not self._state.is_online:
            return
        board = self.board_widget.board
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            return
        if move not in board.legal_moves:
            return

        san_str = board.san(move)
        self.board_widget.apply_move(move)
        is_white = (board.turn == chess.BLACK)
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self.info_panel.update_state(board)

        if board.is_game_over():
            self._show_game_over(board)

    def _on_online_transport_changed(self, transport: str) -> None:
        if self._state.is_online and self._state.room_code:
            self.info_panel.set_ai_status(f"🔗 Kênh: {transport}")

    def _on_online_opponent_resigned(self) -> None:
        if not self._state.is_online:
            return
        self.board_widget.setEnabled(False)
        self._state.is_game_over = True
        QMessageBox.information(
            self, "Chiến thắng!",
            f"🏳 Đối thủ ({self._state.opponent_name}) đã đầu hàng.\nBạn thắng!",
        )

    def _on_online_opponent_left(self, reason: str) -> None:
        if not self._state.is_online:
            return
        self.board_widget.setEnabled(False)
        self.info_panel.set_ai_status(f"⚠️ {reason}")
        QMessageBox.information(self, "Ngắt kết nối", reason)

    def _on_online_error(self, message: str) -> None:
        self._cancel_worker()
        self._state.set_mode(GameMode.PVP)
        self.board_widget.reset()
        self.board_widget.setEnabled(True)
        self.info_panel.set_pvp_mode()
        QMessageBox.warning(self, "Lỗi kết nối Online", message)

    # ── Thế cờ tàn (Mate in 1–4) ──────────────────────────────────────────────
    def _load_current_puzzle(self) -> None:
        """Nạp thế cờ tàn hiện tại lên bàn cờ."""
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        if not puzzles:
            return
        idx = self._state.puzzle_index % len(puzzles)
        self._state.puzzle_index = idx
        puzzle = puzzles[idx]
        self._state.moves_remaining = puzzle.level

        # Xoay bàn cờ theo phe đi trước
        temp_board = chess.Board(puzzle.fen)
        flip = (temp_board.turn == chess.BLACK)

        self.board_widget.setEnabled(True)
        self.board_widget.load_fen(puzzle.fen, flip=flip)
        self.info_panel.clear_history()

        level_name = EndgameLevel.LABELS.get(self._state.endgame_level, "")
        self.info_panel.set_endgame_mode(
            level_name=level_name,
            puzzle_title=puzzle.title,
            current=idx + 1,
            total=len(puzzles),
            moves_left=puzzle.level,
        )
        self.info_panel.update_state(self.board_widget.board)

    def _handle_endgame_move(self, board: chess.Board) -> None:
        """
        Cho phép người chơi đi hết số nước quy định (N nước).
        - Nếu chiếu hết trong <= N nước -> Thắng.
        - Nếu hết N/N nước (hoặc hòa/hết nước) mà chưa chiếu hết -> Reset bàn cờ lại từ đầu.
        """
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        puzzle = puzzles[self._state.puzzle_index]
        total_moves = puzzle.level

        if board.is_checkmate():
            self._state.solved_puzzles.add(puzzle.id)
            used = total_moves - self._state.moves_remaining + 1
            self.info_panel.set_endgame_status(
                f"✅ Chính xác! Chiếu hết sau {used}/{total_moves} nước!\n{puzzle.title}",
                is_success=True,
            )
            box = QMessageBox(self)
            box.setWindowTitle("Chúc mừng!")
            box.setText(f"✅ Chiếu hết chính xác ({used}/{total_moves} nước)!\nThế cờ: {puzzle.title}")
            btn_next = box.addButton("Bài tiếp theo", QMessageBox.AcceptRole)
            box.addButton("Ở lại", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == btn_next:
                self._next_endgame_puzzle()
            return

        self._state.moves_remaining -= 1
        used = total_moves - self._state.moves_remaining

        if self._state.moves_remaining <= 0 or board.is_game_over():
            self._state.puzzle_attempts += 1
            self.board_widget.setEnabled(False)
            self.info_panel.set_endgame_status(
                f"❌ Đã đi hết {used}/{total_moves} nước nhưng chưa chiếu hết! Đang đặt lại bàn cờ...",
                is_error=True,
            )
            QTimer.singleShot(900, self._reset_endgame_puzzle)
            return

        # Vẫn còn lượt -> Đối thủ phản công/chống đỡ
        self.board_widget.setEnabled(False)
        self.info_panel.set_endgame_status(
            f"Đã đi {used}/{total_moves} nước. Đối thủ đang suy nghĩ...",
        )
        QTimer.singleShot(350, self._play_endgame_defender)

    def _play_endgame_defender(self) -> None:
        """Máy đi nước chống đỡ tốt nhất trong thế cờ tàn."""
        if not self._state.is_endgame:
            return
        board = self.board_widget.board
        if board.is_game_over():
            self._reset_endgame_puzzle()
            return

        resp = find_defender_response(board.copy(), self._state.moves_remaining)
        if resp and resp in board.legal_moves:
            san_str = board.san(resp)
            self.board_widget.apply_move(resp)
            is_white = (board.turn == chess.BLACK)
            self.info_panel.add_move(san_str, board.fullmove_number, is_white)
            self.info_panel.update_state(board)

        if board.is_game_over() and not board.is_checkmate():
            self.board_widget.setEnabled(False)
            self.info_panel.set_endgame_status(
                "❌ Ván cờ kết thúc (Hòa/Bị chiếu bí)! Đang đặt lại bàn cờ...",
                is_error=True,
            )
            QTimer.singleShot(900, self._reset_endgame_puzzle)
            return

        self.board_widget.setEnabled(True)
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        puzzle = puzzles[self._state.puzzle_index]
        used = puzzle.level - self._state.moves_remaining
        self.info_panel.set_endgame_status(
            f"🎯 {puzzle.title}\nĐã đi {used}/{puzzle.level} — Còn {self._state.moves_remaining} nước!"
        )

    def _reset_endgame_puzzle(self) -> None:
        """Đặt lại toàn bộ thế cờ tàn về trạng thái ban đầu khi hết nước mà chưa chiếu hết."""
        if not self._state.is_endgame:
            return
        self._load_current_puzzle()
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        puzzle = puzzles[self._state.puzzle_index]
        self.info_panel.set_endgame_status(
            f"🔄 Đã đặt lại! Hãy thử lại ({puzzle.level} nước)\n🎯 {puzzle.title}",
            is_error=True,
        )

    def _on_endgame_hint(self) -> None:
        """Hiển thị gợi ý quân cờ cần đi và mô tả đòn đánh."""
        if not self._state.is_endgame:
            return
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        puzzle = puzzles[self._state.puzzle_index]
        mate_move = find_forced_mate_move(
            self.board_widget.board.copy(),
            self._state.moves_remaining,
        )
        if mate_move:
            self.board_widget.show_hint(mate_move.from_square)
        self.info_panel.set_endgame_status(f"💡 Gợi ý: {puzzle.hint}")

    def _next_endgame_puzzle(self) -> None:
        """Chuyển sang thế cờ tiếp theo trong cấp độ."""
        if not self._state.is_endgame:
            return
        puzzles = get_puzzles_by_level(self._state.endgame_level)
        self._state.puzzle_index = (self._state.puzzle_index + 1) % len(puzzles)
        self._load_current_puzzle()

    # ── AI Worker ─────────────────────────────────────────────────────────────
    def _trigger_ai(self) -> None:
        """Khởi động AIWorker trong thread riêng."""
        self._cancel_worker()

        self.board_widget.setEnabled(False)
        self.info_panel.set_board_locked(True)

        self._worker = AIWorker(
            board = self.board_widget.board,
            level = self._state.ai_level,
            parent= self,
        )
        self._worker.status_update.connect(self.info_panel.set_ai_status)
        self._worker.move_ready.connect(self._on_ai_move)
        self._worker.thinking_finished.connect(self._on_ai_done)
        self._worker.start()

    def _on_ai_move(self, move: chess.Move) -> None:
        """Nhận nước đi từ AI worker và áp dụng lên bàn cờ."""
        board = self.board_widget.board
        if move not in board.legal_moves:
            return

        # Lấy SAN trước khi push
        san_str = board.san(move)

        self.board_widget.apply_move(move)   # BoardWidget push + repaint
        board = self.board_widget.board

        is_white = (board.turn == chess.BLACK)
        self.info_panel.add_move(san_str, board.fullmove_number, is_white)
        self.info_panel.update_state(board)

        if board.is_game_over():
            self._show_game_over(board)

    def _on_ai_done(self) -> None:
        """Gọi khi AI thread kết thúc — mở khoá bàn cờ."""
        self.board_widget.setEnabled(True)
        self.info_panel.set_board_locked(False)
        self._worker = None

    def _cancel_worker(self) -> None:
        """Dừng AI worker và Network worker hiện tại (nếu có)."""
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(500)
        self._worker = None

        if self._net_worker:
            if self._net_worker.isRunning():
                self._net_worker.stop()
                self._net_worker.wait(800)
            self._net_worker = None

    # ── Undo ─────────────────────────────────────────────────────────────────
    def _undo(self) -> None:
        """
        PvP: Lùi 1 nước.
        PvE: Lùi 2 nước (nước máy + nước người) để trả lại đúng lượt.
        """
        if self._state.is_online:
            return   # Không hoàn tác khi đánh trực tuyến

        if self._state.is_endgame:
            self._load_current_puzzle()
            return

        if self._state.is_pve and self._worker and self._worker.isRunning():
            return   # Không undo khi AI đang tính

        board = self.board_widget.board
        steps = 2 if self._state.is_pve else 1

        for _ in range(steps):
            if not board.move_stack:
                break
            board.pop()
            self.info_panel.pop_last_move()

        self.board_widget._selected   = None
        self.board_widget._legal_dsts = set()
        self.board_widget._last_move  = board.peek() if board.move_stack else None
        self.board_widget.update()
        self.info_panel.update_state(board)

        if self._state.is_pve:
            self.info_panel.set_ai_status("🤖 Máy sẵn sàng")

    # ── Resign ────────────────────────────────────────────────────────────────
    def _resign(self) -> None:
        reply = QMessageBox.question(
            self, "Đầu hàng",
            "Bạn chắc chắn muốn đầu hàng?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        if self._state.is_online and self._net_worker:
            self._net_worker.send_resign()
            self.board_widget.setEnabled(False)
            self._state.is_game_over = True
            QMessageBox.information(self, "Đầu hàng", "🏳 Bạn đã đầu hàng.")
            return

        self._cancel_worker()
        human  = self._state.human_color
        winner = "⬛ Đen (Máy)" if human == chess.WHITE else "⬜ Trắng (Máy)"
        box = QMessageBox(self)
        box.setWindowTitle("Đầu hàng")
        box.setText(f"🏳 Bạn đã đầu hàng.\n{winner} thắng!")
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    # ── Game Over ─────────────────────────────────────────────────────────────
    def _show_game_over(self, board: chess.Board) -> None:
        self._cancel_worker()
        outcome = board.outcome()
        if outcome:
            term = outcome.termination.name.replace("_", " ").title()
            if outcome.winner is chess.WHITE:
                msg = f"⬜ Trắng thắng!\n({term})"
            elif outcome.winner is chess.BLACK:
                msg = f"⬛ Đen thắng!\n({term})"
            else:
                msg = f"🤝 Hòa cờ!\n({term})"
        else:
            msg = f"Kết quả: {board.result()}"

        box = QMessageBox(self)
        box.setWindowTitle("Kết thúc ván đấu")
        box.setText(msg)
        box.setStandardButtons(QMessageBox.Ok)
        box.button(QMessageBox.Ok).setText("Đóng")
        box.exec()

    # ── Helpers ───────────────────────────────────────────────────────────────
    @staticmethod
    def _get_san(board: chess.Board, move: chess.Move) -> str:
        """Lấy SAN an toàn (board đã push rồi)."""
        try:
            tmp = board.copy()
            tmp.pop()
            return tmp.san(move)
        except Exception:
            return move.uci()

    def closeEvent(self, event) -> None:
        self._cancel_worker()
        super().closeEvent(event)
