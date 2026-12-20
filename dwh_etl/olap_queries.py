"""
OLAP Aggregation Queries trên Data Warehouse Star Schema.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

from dwh_etl.etl_lichess import DEFAULT_DWH_DB, SAMPLE_LICHESS_PGN, run_etl_from_pgn_text


def ensure_sample_dwh(db_path: Path = DEFAULT_DWH_DB) -> None:
    if not db_path.exists():
        run_etl_from_pgn_text(SAMPLE_LICHESS_PGN, db_path=db_path, use_multiprocessing=False)
        return
    with closing(sqlite3.connect(db_path)) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM fact_games").fetchone()[0]
    if cnt == 0:
        run_etl_from_pgn_text(SAMPLE_LICHESS_PGN, db_path=db_path, use_multiprocessing=False)


def get_opening_stats(db_path: Path = DEFAULT_DWH_DB, limit: int = 10) -> list[dict]:
    """Thống kê OLAP: Số ván & tỷ lệ thắng Trắng/Đen theo Khai cuộc (ECO)."""
    ensure_sample_dwh(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT o.eco_code,
                   o.opening_name,
                   COUNT(*) AS games_count,
                   ROUND(AVG(f.white_elo), 0) AS avg_white_elo,
                   SUM(CASE WHEN f.result = '1-0' THEN 1 ELSE 0 END) AS white_wins,
                   SUM(CASE WHEN f.result = '0-1' THEN 1 ELSE 0 END) AS black_wins,
                   ROUND(AVG(f.total_plies), 1) AS avg_plies
            FROM fact_games f
            JOIN dim_openings o ON f.opening_key = o.opening_key
            GROUP BY o.eco_code, o.opening_name
            ORDER BY games_count DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_elo_bracket_summary(db_path: Path = DEFAULT_DWH_DB) -> list[dict]:
    """Thống kê OLAP: Phân bố người chơi theo nhóm Elo."""
    ensure_sample_dwh(db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT elo_bracket, COUNT(*) AS player_count
            FROM dim_players
            GROUP BY elo_bracket
            ORDER BY player_count DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]
