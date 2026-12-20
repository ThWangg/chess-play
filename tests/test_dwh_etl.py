"""Unit tests cho Data Warehouse (Star Schema ETL + OLAP Queries)."""
import tempfile
import unittest
from pathlib import Path

from dwh_etl.etl_lichess import SAMPLE_LICHESS_PGN, run_etl_from_pgn_text
from dwh_etl.olap_queries import get_elo_bracket_summary, get_opening_stats


class TestDwhEtl(unittest.TestCase):
    def test_etl_and_olap_queries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_dwh.db"
            loaded = run_etl_from_pgn_text(
                SAMPLE_LICHESS_PGN, db_path=db_path, use_multiprocessing=False
            )
            self.assertEqual(loaded, 3)

            openings = get_opening_stats(db_path=db_path)
            self.assertEqual(len(openings), 3)

            brackets = get_elo_bracket_summary(db_path=db_path)
            self.assertGreaterEqual(len(brackets), 2)


if __name__ == "__main__":
    unittest.main()
