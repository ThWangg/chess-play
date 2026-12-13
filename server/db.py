"""
SQLite Database helper cho Server (Accounts, Elo, Match History).
Không cần cài đặt ngoài — dùng sqlite3 chuẩn của Python.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("CHESS_DB_PATH", Path(__file__).parent / "chess_app.db"))


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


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
                created_at TEXT NOT NULL
            );
            """
        )


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


def register_user(username: str, password: str) -> tuple[dict | None, str]:
    uname = username.strip()
    if len(uname) < 3 or len(password) < 4:
        return None, "Tên đăng nhập >= 3 ký tự và mật khẩu >= 4 ký tự."

    salt = secrets.token_hex(16)
    pw_hash = _hash_password(password, salt)
    now = datetime.now(timezone.utc).isoformat()

    try:
        with closing(_get_conn()) as conn, conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                (uname, pw_hash, salt, now),
            )
        return get_user(uname), ""
    except sqlite3.IntegrityError:
        return None, f"Tài khoản '{uname}' đã tồn tại."


def authenticate_user(username: str, password: str) -> tuple[dict | None, str]:
    uname = username.strip()
    with closing(_get_conn()) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (uname,)
        ).fetchone()
    if row is None:
        return None, "Tài khoản không tồn tại."
    if _hash_password(password, row["salt"]) != row["password_hash"]:
        return None, "Sai mật khẩu."
    return {
        "username": row["username"],
        "elo": row["elo"],
        "wins": row["wins"],
        "losses": row["losses"],
        "draws": row["draws"],
    }, ""


def get_user(username: str) -> dict | None:
    with closing(_get_conn()) as conn:
        row = conn.execute(
            "SELECT username, elo, wins, losses, draws, created_at FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
    return dict(row) if row else None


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
            SELECT id, white_player, black_player, winner, termination, mode, pgn, created_at
            FROM games
            WHERE white_player = ? OR black_player = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (uname, uname, limit),
        ).fetchall()
    return [dict(r) for r in rows]


init_db()
