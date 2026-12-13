"""
Central Signaling & Matchmaking Server (Headless FastAPI + Socket.io).
Chạy: uvicorn server.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import socketio

from server import db
from server.room_manager import Room, RoomManager

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
fastapi_app = FastAPI(title="Chess Signaling Hub - VKU DACS4")
manager = RoomManager()


class AuthRequest(BaseModel):
    username: str
    password: str


class GameRecordRequest(BaseModel):
    white_player: str
    black_player: str
    winner: str       # "white" | "black" | "draw"
    termination: str  # "Checkmate" | "Resign" | "Timeout" | "Draw"
    mode: str = "online"
    pgn: str = ""


@fastapi_app.post("/api/register")
async def api_register(req: AuthRequest) -> dict:
    user, err = db.register_user(req.username, req.password)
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


@fastapi_app.post("/api/games")
async def api_save_game(req: GameRecordRequest) -> dict:
    return db.save_game(
        white_player=req.white_player,
        black_player=req.black_player,
        winner=req.winner,
        termination=req.termination,
        mode=req.mode,
        pgn=req.pgn,
    )


@fastapi_app.get("/api/games/{username}")
async def api_user_games(username: str) -> dict:
    return {"games": db.get_user_games(username)}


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
async def rejoin_room(sid: str, data: dict) -> None:
    """Cho phép peer nối lại phòng Signaling khi thực hiện ICE Restart sau rớt mạng ngắn."""
    code = ((data or {}).get("room_code") or "").strip().upper()
    if not code:
        return
    await sio.enter_room(sid, code)
    await sio.emit("rejoin_ok", {"room_code": code}, to=sid)


app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)
