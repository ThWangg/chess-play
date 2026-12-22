from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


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
        return None, f"Không thể kết nối Server: {exc}"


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
        return None, f"Không thể kết nối Server: {exc}"


def register_account(
    server_url: str,
    username: str,
    password: str,
    display_name: str = "",
) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    res, err = _post_json(
        f"{base}/api/register",
        {"username": username, "password": password, "display_name": display_name},
    )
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


def update_profile_account(
    server_url: str,
    username: str,
    display_name: str,
    bio: str,
    avatar_b64: str | None = None,
) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    payload: dict = {"display_name": display_name, "bio": bio}
    if avatar_b64 is not None:
        payload["avatar_b64"] = avatar_b64
    res, err = _post_json(f"{base}/api/profile/{username}", payload)
    return (res.get("user") if res else None), err


def post_game_result(
    server_url: str,
    white_player: str,
    black_player: str,
    winner: str,
    termination: str,
    mode: str,
    pgn: str,
) -> None:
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


def fetch_admin_overview(server_url: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _get_json(f"{base}/api/admin/overview")


def fetch_admin_dashboard(
    server_url: str,
    page: int = 1,
    page_size: int = 50,
    filter_mode: str = "all",
    search: str = "",
    sort: str = "newest",
) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    qs = urllib.parse.urlencode(
        {
            "page": page,
            "page_size": page_size,
            "filter_mode": filter_mode,
            "search": search,
            "sort": sort,
        }
    )
    return _get_json(f"{base}/api/admin/dashboard?{qs}", timeout=8.0)


def fetch_flagged_games(
    server_url: str,
    page: int = 1,
    page_size: int = 50,
    filter_mode: str = "all",
    search: str = "",
    sort: str = "newest",
) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    qs = urllib.parse.urlencode(
        {
            "page": page,
            "page_size": page_size,
            "filter_mode": filter_mode,
            "search": search,
            "sort": sort,
        }
    )
    return _get_json(f"{base}/api/admin/flagged-games?{qs}", timeout=8.0)


def fetch_game_detail(server_url: str, game_id: int) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    res, err = _get_json(f"{base}/api/admin/game/{game_id}")
    if res is None:
        return None, err
    return res.get("game"), ""


def fetch_players(
    server_url: str,
    page: int = 1,
    page_size: int = 50,
    search: str = "",
    sort: str = "elo",
) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    qs = urllib.parse.urlencode(
        {"page": page, "page_size": page_size, "search": search, "sort": sort}
    )
    return _get_json(f"{base}/api/players?{qs}")


def fetch_admin_stats(server_url: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _get_json(f"{base}/api/admin/stats")


def ban_user_account(server_url: str, username: str, banned: bool = True) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _post_json(f"{base}/api/admin/ban", {"username": username, "banned": banned})


def scan_game_on_server(server_url: str, game_id: int) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    return _post_json(f"{base}/api/admin/scan-game/{game_id}", {})


def fetch_olap_openings(server_url: str, limit: int = 15) -> tuple[list[dict] | None, str]:
    base = server_url.strip().rstrip("/")
    if not base:
        return None, "Thiếu địa chỉ Server"
    res, err = _get_json(f"{base}/api/admin/olap/openings?limit={limit}")
    if res is None:
        return None, err
    return res.get("openings", []), ""


def run_sample_etl_on_server(server_url: str) -> tuple[dict | None, str]:
    base = server_url.strip().rstrip("/")
    if not base:
        return None, "Thiếu địa chỉ Server"
    return _post_json(f"{base}/api/admin/olap/run-sample-etl", {})
