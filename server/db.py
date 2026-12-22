"""
SQLite Database helper cho Server (Accounts, Elo, Match History).
Không cần cài đặt ngoài — dùng sqlite3 chuẩn của Python.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from server.seed_data import seed_realistic_dataset

DB_PATH = Path(os.environ.get("CHESS_DB_PATH", Path(__file__).parent / "chess_app.db"))


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db() -> None:
    with closing(_get_conn()) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                elo INTEGER NOT NULL DEFAULT 1200,
                wins INTEGER NOT NULL DEFAULT 0,
                losses INTEGER NOT NULL DEFAULT 0,
                draws INTEGER NOT NULL DEFAULT 0,
                role TEXT NOT NULL DEFAULT 'player',
                is_banned INTEGER NOT NULL DEFAULT 0,
                display_name TEXT NOT NULL DEFAULT '',
                avatar_b64 TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                white_player TEXT NOT NULL,
                black_player TEXT NOT NULL,
                winner TEXT NOT NULL,
                termination TEXT NOT NULL,
                mode TEXT NOT NULL,
                pgn TEXT NOT NULL,
                is_cheat_flagged INTEGER NOT NULL DEFAULT 0,
                cheat_probability REAL NOT NULL DEFAULT 0.0,
                acpl REAL NOT NULL DEFAULT 0.0,
                engine_match_rate REAL NOT NULL DEFAULT 0.0,
                cheat_evidence TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_users_elo ON users(elo DESC);
            CREATE INDEX IF NOT EXISTS idx_games_flag_prob ON games(is_cheat_flagged DESC, cheat_probability DESC, id DESC);
            CREATE INDEX IF NOT EXISTS idx_games_white ON games(white_player);
            CREATE INDEX IF NOT EXISTS idx_games_black ON games(black_player);
            """
        )
        _ensure_column(conn, "users", "role", "TEXT NOT NULL DEFAULT 'player'")
        _ensure_column(conn, "users", "is_banned", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "display_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "avatar_b64", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "users", "bio", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "games", "is_cheat_flagged", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "games", "cheat_probability", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "games", "acpl", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "games", "engine_match_rate", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "games", "cheat_evidence", "TEXT NOT NULL DEFAULT ''")

        # Seed 3 tài khoản mặc định: 1 admin và 2 người chơi thường
        seed_accounts = [
            ("admin", "admin123", 2000, "admin", "Quản trị viên"),
            ("player1", "123456", 1200, "player", "Người chơi 1"),
            ("player2", "123456", 1200, "player", "Người chơi 2"),
        ]
        now = datetime.now(timezone.utc).isoformat()
        for uname, raw_pw, elo, role, disp in seed_accounts:
            exists = conn.execute(
                "SELECT 1 FROM users WHERE username = ?", (uname,)
            ).fetchone()
            if not exists:
                salt = secrets.token_hex(16)
                pw_hash = _hash_password(raw_pw, salt)
                conn.execute(
                    """
                    INSERT INTO users (username, password_hash, salt, elo, role, display_name, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (uname, pw_hash, salt, elo, role, disp, now),
                )

        seed_realistic_dataset(conn, num_players=400, num_games=3000, cheat_ratio=0.05)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


def register_user(username: str, password: str, display_name: str = "") -> tuple[dict | None, str]:
    uname = username.strip()
    if len(uname) < 3 or len(password) < 4:
        return None, "Tên đăng nhập cần ít nhất 3 ký tự và mật khẩu ít nhất 4 ký tự."

    disp = display_name.strip() or uname
    salt = secrets.token_hex(16)
    pw_hash = _hash_password(password, salt)
    now = datetime.now(timezone.utc).isoformat()

    try:
        with closing(_get_conn()) as conn, conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, salt, display_name, created_at) VALUES (?, ?, ?, ?, ?)",
                (uname, pw_hash, salt, disp, now),
            )
        return get_user(uname), ""
    except sqlite3.IntegrityError:
        return None, f"Tài khoản {uname} đã tồn tại."


def authenticate_user(username: str, password: str) -> tuple[dict | None, str]:
    uname = username.strip()
    with closing(_get_conn()) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (uname,)
        ).fetchone()
    if row is None:
        return None, "Tài khoản không tồn tại."
    if _hash_password(password, row["salt"]) != row["password_hash"]:
        return None, "Mật khẩu không chính xác."
    if row["is_banned"]:
        return None, "Tài khoản đã bị khóa do vi phạm quy định."
    return {
        "username": row["username"],
        "display_name": row["display_name"] or row["username"],
        "avatar_b64": row["avatar_b64"] or "",
        "bio": row["bio"] or "",
        "elo": row["elo"],
        "wins": row["wins"],
        "losses": row["losses"],
        "draws": row["draws"],
        "role": row["role"],
    }, ""


def get_user(username: str) -> dict | None:
    with closing(_get_conn()) as conn:
        row = conn.execute(
            """
            SELECT username, display_name, avatar_b64, bio, elo, wins, losses, draws, role, is_banned, created_at
            FROM users WHERE username = ?
            """,
            (username.strip(),),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["display_name"] = d.get("display_name") or d["username"]
    d["avatar_b64"] = d.get("avatar_b64") or ""
    d["bio"] = d.get("bio") or ""
    return d


def update_user_profile(
    username: str,
    display_name: str,
    bio: str,
    avatar_b64: str | None = None,
) -> tuple[dict | None, str]:
    uname = username.strip()
    disp = display_name.strip()
    if not disp:
        return None, "Tên hiển thị không được để trống."
    if len(disp) > 40:
        return None, "Tên hiển thị tối đa 40 ký tự."
    clean_bio = bio.strip()[:200]
    if avatar_b64 is not None and len(avatar_b64) > 350_000:
        return None, "Ảnh đại diện quá lớn, vui lòng chọn ảnh nhẹ hơn."

    with closing(_get_conn()) as conn, conn:
        if avatar_b64 is not None:
            cur = conn.execute(
                "UPDATE users SET display_name = ?, bio = ?, avatar_b64 = ? WHERE username = ?",
                (disp, clean_bio, avatar_b64, uname),
            )
        else:
            cur = conn.execute(
                "UPDATE users SET display_name = ?, bio = ? WHERE username = ?",
                (disp, clean_bio, uname),
            )
    if cur.rowcount == 0:
        return None, "Không tìm thấy tài khoản."
    return get_user(uname), ""


def save_game(
    white_player: str,
    black_player: str,
    winner: str,
    termination: str,
    mode: str,
    pgn: str,
) -> dict:
    """Lưu ván đấu và cập nhật Elo (K=32) nếu người chơi có tài khoản."""
    now = datetime.now(timezone.utc).isoformat()
    with closing(_get_conn()) as conn, conn:
        cur = conn.execute(
            """
            INSERT INTO games (white_player, black_player, winner, termination, mode, pgn, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (white_player, black_player, winner, termination, mode, pgn, now),
        )
        game_id = cur.lastrowid

        w_row = conn.execute("SELECT elo FROM users WHERE username = ?", (white_player,)).fetchone()
        b_row = conn.execute("SELECT elo FROM users WHERE username = ?", (black_player,)).fetchone()

        if w_row and b_row and white_player != black_player:
            rw, rb = w_row["elo"], b_row["elo"]
            ew = 1.0 / (1.0 + 10.0 ** ((rb - rw) / 400.0))
            eb = 1.0 - ew
            if winner == "white":
                sw, sb = 1.0, 0.0
                w_col, b_col = "wins", "losses"
            elif winner == "black":
                sw, sb = 0.0, 1.0
                w_col, b_col = "losses", "wins"
            else:
                sw, sb = 0.5, 0.5
                w_col, b_col = "draws", "draws"

            new_rw = max(100, round(rw + 32 * (sw - ew)))
            new_rb = max(100, round(rb + 32 * (sb - eb)))
            conn.execute(f"UPDATE users SET elo = ?, {w_col} = {w_col} + 1 WHERE username = ?", (new_rw, white_player))
            conn.execute(f"UPDATE users SET elo = ?, {b_col} = {b_col} + 1 WHERE username = ?", (new_rb, black_player))
        elif w_row:
            col = "wins" if winner == "white" else ("losses" if winner == "black" else "draws")
            conn.execute(f"UPDATE users SET {col} = {col} + 1 WHERE username = ?", (white_player,))
        elif b_row:
            col = "wins" if winner == "black" else ("losses" if winner == "white" else "draws")
            conn.execute(f"UPDATE users SET {col} = {col} + 1 WHERE username = ?", (black_player,))

    return {"id": game_id, "created_at": now}


def get_user_games(username: str, limit: int = 30) -> list[dict]:
    uname = username.strip()
    with closing(_get_conn()) as conn:
        rows = conn.execute(
            """
            SELECT id, white_player, black_player, winner, termination, mode, pgn,
                   is_cheat_flagged, cheat_probability, acpl, engine_match_rate, created_at
            FROM games
            WHERE white_player = ? OR black_player = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (uname, uname, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def update_game_cheat_scan(
    game_id: int,
    is_flagged: bool,
    cheat_probability: float,
    acpl: float,
    engine_match_rate: float,
    cheat_evidence: dict | None = None,
) -> None:
    with closing(_get_conn()) as conn, conn:
        if cheat_evidence is not None:
            conn.execute(
                """
                UPDATE games
                SET is_cheat_flagged = ?, cheat_probability = ?, acpl = ?,
                    engine_match_rate = ?, cheat_evidence = ?
                WHERE id = ?
                """,
                (
                    1 if is_flagged else 0,
                    cheat_probability,
                    acpl,
                    engine_match_rate,
                    json.dumps(cheat_evidence, ensure_ascii=False),
                    game_id,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE games
                SET is_cheat_flagged = ?, cheat_probability = ?, acpl = ?, engine_match_rate = ?
                WHERE id = ?
                """,
                (1 if is_flagged else 0, cheat_probability, acpl, engine_match_rate, game_id),
            )


def _parse_evidence(raw: str) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_game_by_id(game_id: int) -> dict | None:
    with closing(_get_conn()) as conn:
        row = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["evidence"] = _parse_evidence(d.get("cheat_evidence", ""))
    return d


def get_flagged_games_paginated(
    page: int = 1,
    page_size: int = 50,
    filter_mode: str = "all",
    search: str = "",
) -> dict:
    page = max(1, int(page))
    page_size = min(100, max(10, int(page_size)))
    where_parts: list[str] = []
    params: list = []

    if filter_mode == "flagged":
        where_parts.append("is_cheat_flagged = 1")
    elif filter_mode == "clean":
        where_parts.append("is_cheat_flagged = 0")

    q = search.strip()
    if q:
        if q.isdigit():
            where_parts.append("(id = ? OR white_player LIKE ? OR black_player LIKE ?)")
            like = f"%{q}%"
            params.extend([int(q), like, like])
        else:
            where_parts.append("(white_player LIKE ? OR black_player LIKE ?)")
            like = f"%{q}%"
            params.extend([like, like])

    where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""
    offset = (page - 1) * page_size

    with closing(_get_conn()) as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM games {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT id, white_player, black_player, winner, termination, mode,
                   is_cheat_flagged, cheat_probability, acpl, engine_match_rate, created_at
            FROM games
            {where_sql}
            ORDER BY is_cheat_flagged DESC, cheat_probability DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()

    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "games": [dict(r) for r in rows],
        "total": total,
        "page": min(page, total_pages),
        "page_size": page_size,
        "total_pages": total_pages,
    }


def get_flagged_games(limit: int = 50) -> list[dict]:
    return get_flagged_games_paginated(page=1, page_size=limit)["games"]


def get_players_paginated(
    page: int = 1,
    page_size: int = 50,
    search: str = "",
    sort_by: str = "elo",
) -> dict:
    page = max(1, int(page))
    page_size = min(100, max(10, int(page_size)))
    where_sql = ""
    params: list = []
    q = search.strip()
    if q:
        where_sql = "WHERE username LIKE ? OR display_name LIKE ?"
        like = f"%{q}%"
        params.extend([like, like])

    order_map = {
        "elo": "elo DESC, wins DESC, username ASC",
        "wins": "wins DESC, elo DESC, username ASC",
        "games": "(wins + losses + draws) DESC, elo DESC, username ASC",
    }
    order_sql = order_map.get(sort_by, order_map["elo"])
    offset = (page - 1) * page_size

    with closing(_get_conn()) as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM users {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT username, display_name, avatar_b64, bio, elo, wins, losses, draws, role, is_banned
            FROM users
            {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["display_name"] = d.get("display_name") or d["username"]
        d["avatar_b64"] = d.get("avatar_b64") or ""
        items.append(d)

    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "players": items,
        "total": total,
        "page": min(page, total_pages),
        "page_size": page_size,
        "total_pages": total_pages,
    }


def get_general_stats() -> dict:
    with closing(_get_conn()) as conn:
        ov = get_admin_overview()
        elo_rows = conn.execute(
            """
            SELECT
                SUM(CASE WHEN elo < 1000 THEN 1 ELSE 0 END) AS b1,
                SUM(CASE WHEN elo >= 1000 AND elo < 1400 THEN 1 ELSE 0 END) AS b2,
                SUM(CASE WHEN elo >= 1400 AND elo < 1800 THEN 1 ELSE 0 END) AS b3,
                SUM(CASE WHEN elo >= 1800 AND elo < 2100 THEN 1 ELSE 0 END) AS b4,
                SUM(CASE WHEN elo >= 2100 THEN 1 ELSE 0 END) AS b5
            FROM users
            """
        ).fetchone()
        res_rows = conn.execute(
            """
            SELECT winner, COUNT(*) AS cnt
            FROM games
            GROUP BY winner
            """
        ).fetchall()
        term_rows = conn.execute(
            """
            SELECT termination, COUNT(*) AS cnt
            FROM games
            GROUP BY termination
            ORDER BY cnt DESC
            LIMIT 8
            """
        ).fetchall()
        top_rows = conn.execute(
            """
            SELECT username, display_name, elo, wins, draws, losses, avatar_b64
            FROM users
            WHERE is_banned = 0
            ORDER BY elo DESC, wins DESC
            LIMIT 15
            """
        ).fetchall()

    elo_dist = [
        {"label": "Dưới 1000", "count": int(elo_rows["b1"] or 0)},
        {"label": "1000 đến 1399", "count": int(elo_rows["b2"] or 0)},
        {"label": "1400 đến 1799", "count": int(elo_rows["b3"] or 0)},
        {"label": "1800 đến 2099", "count": int(elo_rows["b4"] or 0)},
        {"label": "Từ 2100 trở lên", "count": int(elo_rows["b5"] or 0)},
    ]
    res_map = {"white": 0, "black": 0, "draw": 0}
    for r in res_rows:
        if r["winner"] in res_map:
            res_map[r["winner"]] = int(r["cnt"])

    top_players = []
    for r in top_rows:
        d = dict(r)
        d["display_name"] = d.get("display_name") or d["username"]
        top_players.append(d)

    return {
        "overview": ov,
        "elo_distribution": elo_dist,
        "result_breakdown": res_map,
        "termination_breakdown": [{"termination": r["termination"], "count": int(r["cnt"])} for r in term_rows],
        "top_players": top_players,
    }


def get_admin_overview() -> dict:
    with closing(_get_conn()) as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        banned_users = conn.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1").fetchone()[0]
        total_games = conn.execute("SELECT COUNT(*) FROM games").fetchone()[0]
        flagged_games = conn.execute("SELECT COUNT(*) FROM games WHERE is_cheat_flagged = 1").fetchone()[0]
        avg_elo = conn.execute("SELECT COALESCE(AVG(elo), 1200) FROM users").fetchone()[0]
    return {
        "total_users": total_users,
        "banned_users": banned_users,
        "total_games": total_games,
        "flagged_games": flagged_games,
        "avg_elo": round(float(avg_elo), 1),
    }


def set_user_banned(username: str, banned: bool) -> bool:
    with closing(_get_conn()) as conn, conn:
        cur = conn.execute(
            "UPDATE users SET is_banned = ? WHERE username = ? AND role != 'admin'",
            (1 if banned else 0, username.strip()),
        )
    return cur.rowcount > 0


init_db()
