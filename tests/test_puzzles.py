"""
Unit tests cho kho thế cờ tàn (Mate in 1, 2, 3, 4).
Đảm bảo tất cả FEN đều hợp lệ, không giải được ở N-1 nước, và có lời giải ép chiếu hết ở đúng N nước.
"""
import unittest
import chess

from src.core.constants import EndgameLevel
from src.core.puzzles import (
    PUZZLES,
    find_defender_response,
    find_forced_mate_move,
    get_puzzles_by_level,
)


class TestEndgamePuzzles(unittest.TestCase):
    def test_all_levels_populated(self) -> None:
        for level in EndgameLevel.LABELS:
            puzzles = get_puzzles_by_level(level)
            self.assertGreaterEqual(
                len(puzzles), 2, f"Level {level} cần tối thiểu 2 thế cờ"
            )

    def test_all_puzzles_exact_mate_in_n(self) -> None:
        for puzzle in PUZZLES:
            board = chess.Board(puzzle.fen)
            self.assertTrue(
                board.is_valid(), f"FEN không hợp lệ ở {puzzle.id}: {puzzle.fen}"
            )
            self.assertFalse(
                board.is_game_over(), f"Ván cờ đã kết thúc sẵn ở {puzzle.id}"
            )
            # Không được phép giải nhanh hơn cấp độ quy định
            if puzzle.level > 1:
                shorter = find_forced_mate_move(board.copy(), puzzle.level - 1)
                self.assertIsNone(
                    shorter,
                    f"{puzzle.id} giải được sớm ở {puzzle.level - 1} nước ({shorter})",
                )
            # Phải có lời giải ép chiếu hết trong đúng puzzle.level nước
            mate_move = find_forced_mate_move(board.copy(), puzzle.level)
            self.assertIsNotNone(
                mate_move,
                f"Không tìm thấy nước ép chiếu hết trong {puzzle.level} nước ở {puzzle.id}",
            )

    def test_defender_response_valid(self) -> None:
        p = get_puzzles_by_level(EndgameLevel.MATE_2)[0]
        board = chess.Board(p.fen)
        mv = find_forced_mate_move(board.copy(), p.level)
        self.assertIsNotNone(mv)
        board.push(mv)  # type: ignore[arg-type]
        resp = find_defender_response(board.copy(), p.level - 1)
        self.assertIn(resp, board.legal_moves)


if __name__ == "__main__":
    unittest.main()
