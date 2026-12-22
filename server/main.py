"""
Central Signaling & Matchmaking Server (Headless FastAPI + Socket.io).
Chạy: uvicorn server.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel
import socketio

from ai_anti_cheat.scanner import scan_game_for_cheats
from dwh_etl.etl_lichess import SAMPLE_LICHESS_PGN, run_etl_from_pgn_text
from dwh_etl.olap_queries import get_elo_bracket_summary, get_opening_stats
from server import db
from server.room_manager import Room, RoomManager

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
fastapi_app = FastAPI(title="Chess Signaling Hub - VKU DACS4")
manager = RoomManager()


class AuthRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""


class ProfileUpdateRequest(BaseModel):
    display_name: str
    bio: str = ""
    avatar_b64: str | None = None


class GameRecordRequest(BaseModel):
    white_player: str
    black_player: str
    winner: str       # "white" | "black" | "draw"
    termination: str  # "Checkmate" | "Resign" | "Timeout" | "Draw"
    mode: str = "online"
    pgn: str = ""


@fastapi_app.post("/api/register")
async def api_register(req: AuthRequest) -> dict:
    user, err = db.register_user(req.username, req.password, req.display_name)
    if err or user is None:
        raise HTTPException(status_code=400, detail=err)
    return {"user": user}


@fastapi_app.post("/api/login")
async def api_login(req: AuthRequest) -> dict:
    user, err = db.authenticate_user(req.username, req.password)
    if err or user is None:
        raise HTTPException(status_code=401, detail=err)
    return {"user": user}


@fastapi_app.get("/api/profile/{username}")
async def api_profile(username: str) -> dict:
    user = db.get_user(username)
    if user is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    games = db.get_user_games(username)
    return {"user": user, "games": games}


@fastapi_app.post("/api/profile/{username}")
async def api_update_profile(username: str, req: ProfileUpdateRequest) -> dict:
    user, err = db.update_user_profile(
        username=username,
        display_name=req.display_name,
        bio=req.bio,
        avatar_b64=req.avatar_b64,
    )
    if err or user is None:
        raise HTTPException(status_code=400, detail=err)
    return {"user": user}


class BanRequest(BaseModel):
    username: str
    banned: bool = True


def _run_anti_cheat_background(game_id: int, pgn: str, winner: str) -> None:
    try:
        res = scan_game_for_cheats(pgn_text=pgn, winner=winner)
        db.update_game_cheat_scan(
            game_id=game_id,
            is_flagged=res["is_cheat_flagged"],
            cheat_probability=res["cheat_probability"],
            acpl=res["acpl"],
            engine_match_rate=res["top1_match_rate"],
        )
    except Exception:
        pass


@fastapi_app.post("/api/games")
async def api_save_game(req: GameRecordRequest, background_tasks: BackgroundTasks) -> dict:
    saved = db.save_game(
        white_player=req.white_player,
        black_player=req.black_player,
        winner=req.winner,
        termination=req.termination,
        mode=req.mode,
        pgn=req.pgn,
    )
    if req.pgn.strip() and req.winner in ("white", "black"):
        background_tasks.add_task(
            _run_anti_cheat_background, saved["id"], req.pgn, req.winner
        )
    return saved


@fastapi_app.get("/api/games/{username}")
async def api_user_games(username: str) -> dict:
    return {"games": db.get_user_games(username)}


@fastapi_app.get("/api/players")
async def api_list_players(
    page: int = 1,
    page_size: int = 50,
    search: str = "",
    sort: str = "elo",
) -> dict:
    return db.get_players_paginated(page=page, page_size=page_size, search=search, sort_by=sort)


@fastapi_app.get("/api/admin/overview")
async def api_admin_overview() -> dict:
    stats = db.get_admin_overview()
    stats["active_rooms"] = len(manager.rooms)
    stats["waiting_players"] = len(manager.waiting_queue)
    return stats


@fastapi_app.get("/api/admin/stats")
async def api_admin_stats() -> dict:
    data = db.get_general_stats()
    data["overview"]["active_rooms"] = len(manager.rooms)
    data["overview"]["waiting_players"] = len(manager.waiting_queue)
    return data


@fastapi_app.get("/api/admin/dashboard")
async def api_admin_dashboard(
    page: int = 1,
    page_size: int = 50,
    filter_mode: str = "all",
    search: str = "",
    sort: str = "newest",
) -> dict:
    """API gộp 1 request duy nhất đọc từ bảng tổng hợp DWH + phân trang ván đấu."""
    stats = db.get_general_stats()
    stats["overview"]["active_rooms"] = len(manager.rooms)
    stats["overview"]["waiting_players"] = len(manager.waiting_queue)
    games_page = db.get_flagged_games_paginated(
        page=page,
        page_size=page_size,
        filter_mode=filter_mode,
        search=search,
        sort_by=sort,
    )
    return {
        "overview": stats["overview"],
        "stats": stats,
        "games_page": games_page,
    }


@fastapi_app.get("/api/admin/flagged-games")
async def api_admin_flagged_games(
    page: int = 1,
    page_size: int = 50,
    limit: int | None = None,
    filter_mode: str = "all",
    search: str = "",
    sort: str = "newest",
) -> dict:
    eff_size = limit if limit is not None else page_size
    return db.get_flagged_games_paginated(
        page=page,
        page_size=eff_size,
        filter_mode=filter_mode,
        search=search,
        sort_by=sort,
    )


@fastapi_app.get("/api/admin/game/{game_id}")
async def api_admin_game_detail(game_id: int) -> dict:
    game = db.get_game_by_id(game_id)
    if game is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ván đấu.")
    return {"game": game}


@fastapi_app.post("/api/admin/ban")
async def api_admin_ban(req: BanRequest) -> dict:
    ok = db.set_user_banned(req.username, req.banned)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản hoặc không thể khóa quản trị viên.")
    return {"username": req.username, "banned": req.banned}


@fastapi_app.post("/api/admin/scan-game/{game_id}")
async def api_admin_scan_game(game_id: int) -> dict:
    game = db.get_game_by_id(game_id)
    if game is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ván đấu.")

    # Nếu ván đã có hồ sơ bằng chứng chi tiết xác thực, trả về kết quả đối chiếu đầy đủ
    existing_ev = game.get("evidence") or {}
    if existing_ev.get("reasons"):
        return {
            "game_id": game_id,
            "is_cheat_flagged": bool(game["is_cheat_flagged"]),
            "cheat_probability": float(game["cheat_probability"]),
            "acpl": float(game["acpl"]),
            "top1_match_rate": float(game["engine_match_rate"]),
            "evidence": existing_ev,
        }

    res = scan_game_for_cheats(pgn_text=game["pgn"], winner=game["winner"])
    feats = res.get("features") or {}
    reasons = []
    if res["is_cheat_flagged"]:
        reasons.append(f"Độ khớp nước đi tối ưu đạt {res['top1_match_rate']*100:.1f}%")
        reasons.append(f"Sai số trung bình rất thấp ở mức {res['acpl']:.1f}")
    else:
        reasons.append("Chỉ số nước đi và sai số nằm trong ngưỡng người chơi thông thường")

    evidence = {
        "suspect_player": game["white_player"] if game["winner"] == "white" else game["black_player"],
        "top1_match_rate": res["top1_match_rate"],
        "top2_match_rate": feats.get("top2_match_rate", res["top1_match_rate"]),
        "top3_match_rate": feats.get("top3_match_rate", res["top1_match_rate"]),
        "acpl": res["acpl"],
        "cpl_std": feats.get("cpl_std", 0.0),
        "move_time_std": feats.get("move_time_std", 0.0),
        "robotic_time_ratio": feats.get("robotic_time_ratio", 0.0),
        "crisis_blunder_rate": feats.get("crisis_blunder_rate", 0.0),
        "suspicious_moves": [],
        "reasons": reasons,
    }
    db.update_game_cheat_scan(
        game_id=game_id,
        is_flagged=res["is_cheat_flagged"],
        cheat_probability=res["cheat_probability"],
        acpl=res["acpl"],
        engine_match_rate=res["top1_match_rate"],
        cheat_evidence=evidence,
    )
    return {"game_id": game_id, **res, "evidence": evidence}


@fastapi_app.get("/api/admin/olap/openings")
async def api_admin_olap_openings(limit: int = 15) -> dict:
    return {
        "openings": get_opening_stats(limit=limit),
        "elo_brackets": get_elo_bracket_summary(),
    }


@fastapi_app.post("/api/admin/olap/run-sample-etl")
async def api_admin_run_sample_etl() -> dict:
    loaded = run_etl_from_pgn_text(SAMPLE_LICHESS_PGN, use_multiprocessing=False)
    return {"loaded": loaded, "openings": get_opening_stats(limit=15)}


@fastapi_app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "active_rooms": len(manager.rooms),
        "waiting_players": len(manager.waiting_queue),
    }


async def _notify_match_found(room: Room) -> None:
    if len(room.players) < 2:
        return
    p1, p2 = room.players[0], room.players[1]
    await sio.enter_room(p1.sid, room.code)
    await sio.enter_room(p2.sid, room.code)

    await sio.emit(
        "match_found",
        {
            "room_code": room.code,
            "color": p1.color,
            "opponent": p2.name,
            "is_initiator": True,
        },
        to=p1.sid,
    )
    await sio.emit(
        "match_found",
        {
            "room_code": room.code,
            "color": p2.color,
            "opponent": p1.name,
            "is_initiator": False,
        },
        to=p2.sid,
    )


@sio.event
async def connect(sid: str, environ: dict) -> None:
    pass


@sio.event
async def disconnect(sid: str) -> None:
    code, opp_sid = manager.leave(sid)
    if opp_sid:
        await sio.emit(
            "opponent_left",
            {"room_code": code, "reason": "Đối thủ đã ngắt kết nối."},
            to=opp_sid,
        )


@sio.event
async def create_room(sid: str, data: dict) -> None:
    name = (data or {}).get("player_name", "Player 1")
    room = manager.create_room(sid, name)
    await sio.enter_room(sid, room.code)
    await sio.emit("room_created", {"room_code": room.code}, to=sid)


@sio.event
async def join_room(sid: str, data: dict) -> None:
    code = (data or {}).get("room_code", "")
    name = (data or {}).get("player_name", "Player 2")
    room, err = manager.join_room(code, sid, name)
    if err or room is None:
        await sio.emit("room_error", {"message": err or "Không thể vào phòng."}, to=sid)
        return
    await _notify_match_found(room)


@sio.event
async def quick_match(sid: str, data: dict) -> None:
    name = (data or {}).get("player_name", "Player")
    room = manager.quick_match(sid, name)
    if room is None:
        await sio.emit("queue_waiting", {"message": "Đang tìm đối thủ..."}, to=sid)
    else:
        await _notify_match_found(room)


@sio.event
async def webrtc_signal(sid: str, data: dict) -> None:
    code = (data or {}).get("room_code")
    if not code:
        return
    await sio.emit("webrtc_signal", data, room=code, skip_sid=sid)


@sio.event
async def p2p_relay(sid: str, data: dict) -> None:
    """Fallback relay qua Socket.io khi WebRTC P2P bị chặn bởi Symmetric NAT / Firewall."""
    code = (data or {}).get("room_code")
    if not code:
        return
    await sio.emit("p2p_relay", data, room=code, skip_sid=sid)


@sio.event
async def rejoin_room(sid: str, data: dict) -> None:
    """Cho phép peer nối lại phòng Signaling khi thực hiện ICE Restart sau rớt mạng ngắn."""
    code = ((data or {}).get("room_code") or "").strip().upper()
    if not code:
        return
    await sio.enter_room(sid, code)
    await sio.emit("rejoin_ok", {"room_code": code}, to=sid)


app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)
