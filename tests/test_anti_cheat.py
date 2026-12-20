"""Unit tests cho phân hệ AI Anti-Cheat (4 nhóm feature, model training, post-game scanner)."""
import tempfile
import unittest
from pathlib import Path

import chess

from ai_anti_cheat.feature_extractor import extract_features_from_pgn
from ai_anti_cheat.scanner import scan_game_for_cheats
from ai_anti_cheat.train_model import train_and_save_model


SAMPLE_PGN = """
[Event "Test Game"]
[White "Player1"]
[Black "Player2"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O 1-0
"""


class TestAntiCheat(unittest.TestCase):
    def test_feature_extractor(self) -> None:
        feats = extract_features_from_pgn(
            SAMPLE_PGN,
            target_color=chess.WHITE,
            move_times=[2.1, 2.2, 2.0, 2.1, 2.3],
        )
        self.assertGreaterEqual(feats.top1_match_rate, 0.0)
        self.assertLessEqual(feats.top1_match_rate, 1.0)
        self.assertGreaterEqual(feats.acpl, 0.0)
        self.assertGreaterEqual(feats.robotic_time_ratio, 0.5)

    def test_model_precision_and_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            m_path = Path(tmp) / "test_model.joblib"
            metrics = train_and_save_model(m_path)
            self.assertTrue(m_path.exists())
            self.assertGreaterEqual(metrics["precision"], 0.90)
            self.assertGreaterEqual(metrics["roc_auc"], 0.90)

    def test_post_game_scanner(self) -> None:
        res = scan_game_for_cheats(SAMPLE_PGN, winner="white")
        self.assertIn("is_cheat_flagged", res)
        self.assertIn("cheat_probability", res)
        self.assertIn("acpl", res)


if __name__ == "__main__":
    unittest.main()
