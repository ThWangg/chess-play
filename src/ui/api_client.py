from __future__ import annotations

import json
from pathlib import Path
import urllib.error
import urllib.request

LOCAL_HISTORY_PATH = Path(__file__).resolve().parents[2] / "local_history.json"


def _post_json(url: str, payload: dict, timeout: float = 5.0) -> tuple[dict | None, str]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), ""
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            return None, body.get("detail", str(exc))
        except Exception:
            return None, str(exc)
    except Exception as exc:
        return None, f"Không thể kết nối server: {exc}"


def _get_json(url: str, timeout: float = 5.0) -> tuple[dict | None, str]:
    req = urllib.request.Request(
        url,
        headers={"ngrok-skip-browser-warning": "true"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), ""
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            return None, body.get("detail", str(exc))
        except Exception:
            return None, str(exc)
    except Exception as exc:
        return None, f"Không thể kết nối server: {exc}"


def register_account(server_url: str, username: str, password: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    res, err = _post_json(f"{base}/api/register", {"username": username, "password": password})
    return (res.get("user") if res else None), err


def login_account(server_url: str, username: str, password: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    res, err = _post_json(f"{base}/api/login", {"username": username, "password": password})
    return (res.get("user") if res else None), err


def fetch_profile(server_url: str, username: str) -> tuple[dict | None, list[dict], str]:
    base = server_url.strip().rstrip("/")
    res, err = _get_json(f"{base}/api/profile/{username}")
    if res is None:
        return None, [], err
    return res.get("user"), res.get("games", []), ""


def post_game_result(
    server_url: str,
    white_player: str,
    black_player: str,
    winner: str,
    termination: str,
    mode: str,
    pgn: str,
) -> None:
    save_local_game(white_player, black_player, winner, termination, mode, pgn)
    base = server_url.strip().rstrip("/")
    if not base:
        return
    _post_json(
        f"{base}/api/games",
        {
            "white_player": white_player,
            "black_player": black_player,
            "winner": winner,
            "termination": termination,
            "mode": mode,
            "pgn": pgn,
        },
        timeout=2.5,
    )


def save_local_game(
    white_player: str,
    black_player: str,
    winner: str,
    termination: str,
    mode: str,
    pgn: str,
) -> None:
    from datetime import datetime, timezone

    items = load_local_games()
    items.insert(
        0,
        {
            "white_player": white_player,
            "black_player": black_player,
            "winner": winner,
            "termination": termination,
            "mode": mode,
            "pgn": pgn,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        },
    )
    try:
        LOCAL_HISTORY_PATH.write_text(json.dumps(items[:50], ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_local_games() -> list[dict]:
    if not LOCAL_HISTORY_PATH.exists():
        return []
    try:
        return json.loads(LOCAL_HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def fetch_admin_overview(server_url: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _get_json(f"{base}/api/admin/overview")


def fetch_flagged_games(server_url: str, limit: int = 50) -> tuple[list[dict], str]:
    base = server_url.strip().rstrip("/")
    res, err = _get_json(f"{base}/api/admin/flagged-games?limit={limit}")
    if res is None:
        return [], err
    return res.get("games", []), ""


def ban_user_account(server_url: str, username: str, banned: bool = True) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _post_json(f"{base}/api/admin/ban", {"username": username, "banned": banned})


def scan_game_on_server(server_url: str, game_id: int) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _post_json(f"{base}/api/admin/scan-game/{game_id}", {})
