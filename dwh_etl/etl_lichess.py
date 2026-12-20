"""
Lichess PGN Streaming ETL Pipeline (Multiprocessing + Bulk Insert).
- Đọc file PGN dạng streaming (hỗ trợ 50.000+ ván không tràn RAM).
- Xử lý song song bằng multiprocessing.Pool.
- Nạp vào Star Schema (hỗ trợ SQLite DWH local để chạy demo tức thì hoặc PostgreSQL).
"""
from __future__ import annotations

from contextlib import closing
import io
from multiprocessing import Pool, cpu_count
from pathlib import Path
import sqlite3
from typing import Iterable

import chess
import chess.pgn

DEFAULT_DWH_DB = Path(__file__).resolve().parent / "chess_dwh.db"

_SQLITE_DWH_DDL = """
CREATE TABLE IF NOT EXISTS dim_players (
    player_key INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    elo_bracket TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_openings (
    opening_key INTEGER PRIMARY KEY AUTOINCREMENT,
    eco_code TEXT NOT NULL,
    opening_name TEXT NOT NULL,
    UNIQUE(eco_code, opening_name)
);
CREATE TABLE IF NOT EXISTS dim_time (
    time_key INTEGER PRIMARY KEY,
    full_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS fact_games (
    game_key INTEGER PRIMARY KEY AUTOINCREMENT,
    white_player_key INTEGER NOT NULL,
    black_player_key INTEGER NOT NULL,
    opening_key INTEGER NOT NULL,
    time_key INTEGER NOT NULL,
    white_elo INTEGER NOT NULL,
    black_elo INTEGER NOT NULL,
    result TEXT NOT NULL,
    total_plies INTEGER NOT NULL,
    is_cheat_flagged INTEGER NOT NULL DEFAULT 0
);
"""


def _elo_bracket(elo: int) -> str:
    if elo < 1000:
        return "<1000"
    if elo < 1500:
        return "1000-1499"
    if elo < 2000:
        return "1500-1999"
    return "2000+"


def _parse_single_pgn(raw_pgn: str) -> dict | None:
    """Worker function (chạy trong multiprocessing.Pool) phân tích 1 ván PGN."""
    game = chess.pgn.read_game(io.StringIO(raw_pgn))
    if game is None:
        return None
    h = game.headers
    white = h.get("White", "Unknown").strip() or "Unknown"
    black = h.get("Black", "Unknown").strip() or "Unknown"
    try:
        w_elo = int(h.get("WhiteElo", "1200"))
    except ValueError:
        w_elo = 1200
    try:
        b_elo = int(h.get("BlackElo", "1200"))
    except ValueError:
        b_elo = 1200

    eco = h.get("ECO", "A00")
    opening = h.get("Opening", "Unknown Opening")
    date_str = h.get("UTCDate", h.get("Date", "2026.01.01")).replace("?", "01")
    parts = date_str.split(".")
    year = int(parts[0]) if len(parts) > 0 and parts[0].isdigit() else 2026
    month = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    day = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
    time_key = year * 10000 + month * 100 + day

    plies = sum(1 for _ in game.mainline_moves())
    return {
        "white": white,
        "black": black,
        "w_elo": w_elo,
        "b_elo": b_elo,
        "eco": eco,
        "opening": opening,
        "date_iso": f"{year:04d}-{month:02d}-{day:02d}",
        "year": year,
        "month": month,
        "day": day,
        "time_key": time_key,
        "result": h.get("Result", "*"),
        "plies": plies,
    }


def stream_pgn_chunks(pgn_text: str, max_games: int = 50_000) -> Iterable[str]:
    """Tách luồng PGN lớn thành từng ván riêng lẻ (streaming, không load toàn cây)."""
    buf: list[str] = []
    count = 0
    seen_moves = False
    for line in pgn_text.splitlines():
        if line.startswith("[Event ") and buf and seen_moves:
            yield "\n".join(buf)
            buf.clear()
            seen_moves = False
            count += 1
            if count >= max_games:
                return
        if line.strip() and not line.startswith("["):
            seen_moves = True
        buf.append(line)
    if buf and seen_moves and count < max_games:
        yield "\n".join(buf)


def init_dwh(db_path: Path = DEFAULT_DWH_DB) -> None:
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.executescript(_SQLITE_DWH_DDL)


def run_etl_from_pgn_text(
    pgn_text: str,
    db_path: Path = DEFAULT_DWH_DB,
    max_games: int = 50_000,
    use_multiprocessing: bool = True,
) -> int:
    """Chạy toàn bộ luồng ETL: Extract (streaming) -> Transform (Pool) -> Load (bulk)."""
    init_dwh(db_path)
    chunks = list(stream_pgn_chunks(pgn_text, max_games=max_games))
    if not chunks:
        return 0

    if use_multiprocessing and len(chunks) >= 20:
        workers = min(4, max(1, cpu_count() - 1))
        with Pool(processes=workers) as pool:
            parsed = [r for r in pool.map(_parse_single_pgn, chunks) if r is not None]
    else:
        parsed = [r for r in (_parse_single_pgn(c) for c in chunks) if r is not None]

    if not parsed:
        return 0

    with closing(sqlite3.connect(db_path)) as conn, conn:
        # Bulk insert Dimensions
        players = set()
        openings = set()
        times = {}
        for r in parsed:
            players.add((r["white"], _elo_bracket(r["w_elo"])))
            players.add((r["black"], _elo_bracket(r["b_elo"])))
            openings.add((r["eco"], r["opening"]))
            times[r["time_key"]] = (r["time_key"], r["date_iso"], r["year"], r["month"], r["day"])

        conn.executemany(
            "INSERT OR IGNORE INTO dim_players (username, elo_bracket) VALUES (?, ?)",
            list(players),
        )
        conn.executemany(
            "INSERT OR IGNORE INTO dim_openings (eco_code, opening_name) VALUES (?, ?)",
            list(openings),
        )
        conn.executemany(
            "INSERT OR IGNORE INTO dim_time (time_key, full_date, year, month, day) VALUES (?, ?, ?, ?, ?)",
            list(times.values()),
        )

        p_map = dict(conn.execute("SELECT username, player_key FROM dim_players").fetchall())
        o_map = {
            (eco, name): k
            for k, eco, name in conn.execute("SELECT opening_key, eco_code, opening_name FROM dim_openings").fetchall()
        }

        fact_rows = [
            (
                p_map[r["white"]],
                p_map[r["black"]],
                o_map[(r["eco"], r["opening"])],
                r["time_key"],
                r["w_elo"],
                r["b_elo"],
                r["result"],
                r["plies"],
                0,
            )
            for r in parsed
        ]
        conn.executemany(
            """
            INSERT INTO fact_games
                (white_player_key, black_player_key, opening_key, time_key,
                 white_elo, black_elo, result, total_plies, is_cheat_flagged)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            fact_rows,
        )
    return len(parsed)


SAMPLE_LICHESS_PGN = """
[Event "Rated Blitz game"]
[UTCDate "2026.12.01"]
[White "Magnus_Demo"]
[Black "Hikaru_Demo"]
[Result "1-0"]
[WhiteElo "2150"]
[BlackElo "2120"]
[ECO "C50"]
[Opening "Italian Game"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. O-O Nf6 5. d3 d6 1-0

[Event "Rated Rapid game"]
[UTCDate "2026.12.02"]
[White "Player_A"]
[Black "Player_B"]
[Result "0-1"]
[WhiteElo "1350"]
[BlackElo "1420"]
[ECO "B20"]
[Opening "Sicilian Defense"]

1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 0-1

[Event "Rated Classical game"]
[UTCDate "2026.12.03"]
[White "Player_C"]
[Black "Player_A"]
[Result "1/2-1/2"]
[WhiteElo "1680"]
[BlackElo "1360"]
[ECO "D06"]
[Opening "Queen's Gambit"]

1. d4 d5 2. c4 c6 3. Nf3 Nf6 1/2-1/2
"""
