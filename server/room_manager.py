"""
RoomManager: Quản lý phòng đấu (Room Code 6 ký tự) và hàng đợi ghép trận nhanh.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import random
import string


def _gen_code(existing: set[str], length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(random.choices(alphabet, k=length))
        if code not in existing:
            return code


@dataclass
class PlayerInfo:
    sid: str
    name: str
    color: str  # "white" | "black"


@dataclass
class Room:
    code: str
    players: list[PlayerInfo] = field(default_factory=list)

    @property
    def is_full(self) -> bool:
        return len(self.players) >= 2

    def get_opponent(self, sid: str) -> PlayerInfo | None:
        for p in self.players:
            if p.sid != sid:
                return p
        return None


class RoomManager:
    """Quản lý phòng theo mã, hàng đợi ghép trận và ánh xạ sid -> room_code."""

    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}
        self.sid_to_room: dict[str, str] = {}
        self.waiting_queue: list[tuple[str, str]] = []  # [(sid, player_name), ...]

    def create_room(self, sid: str, player_name: str) -> Room:
        self.leave(sid)
        code = _gen_code(set(self.rooms))
        room = Room(
            code=code,
            players=[PlayerInfo(sid=sid, name=player_name, color="white")],
        )
        self.rooms[code] = room
        self.sid_to_room[sid] = code
        return room

    def join_room(self, code: str, sid: str, player_name: str) -> tuple[Room | None, str]:
        code = code.strip().upper()
        room = self.rooms.get(code)
        if room is None:
            return None, f"Không tìm thấy phòng '{code}'."
        if room.is_full:
            return None, f"Phòng '{code}' đã đủ 2 người."
        if any(p.sid == sid for p in room.players):
            return room, ""

        self.leave(sid)
        room.players.append(PlayerInfo(sid=sid, name=player_name, color="black"))
        self.sid_to_room[sid] = code
        return room, ""

    def quick_match(self, sid: str, player_name: str) -> Room | None:
        """
        Ghép trận nhanh:
        - Nếu đang có người chờ hợp lệ trong hàng đợi -> tạo phòng đủ 2 người và trả về Room.
        - Nếu chưa có -> đưa vào hàng đợi và trả về None.
        """
        self.leave(sid)
        while self.waiting_queue:
            other_sid, other_name = self.waiting_queue.pop(0)
            if other_sid == sid:
                continue
            code = _gen_code(set(self.rooms))
            room = Room(
                code=code,
                players=[
                    PlayerInfo(sid=other_sid, name=other_name, color="white"),
                    PlayerInfo(sid=sid, name=player_name, color="black"),
                ],
            )
            self.rooms[code] = room
            self.sid_to_room[other_sid] = code
            self.sid_to_room[sid] = code
            return room

        self.waiting_queue.append((sid, player_name))
        return None

    def leave(self, sid: str) -> tuple[str | None, str | None]:
        """
        Xóa sid khỏi hàng đợi hoặc phòng hiện tại.
        Trả về (room_code, opponent_sid) nếu đối thủ cần được thông báo.
        """
        self.waiting_queue = [(s, n) for s, n in self.waiting_queue if s != sid]
        code = self.sid_to_room.pop(sid, None)
        if code is None:
            return None, None

        room = self.rooms.get(code)
        if room is None:
            return None, None

        opp = room.get_opponent(sid)
        opp_sid = opp.sid if opp else None
        room.players = [p for p in room.players if p.sid != sid]

        if not room.players:
            self.rooms.pop(code, None)
        elif opp_sid:
            # Phòng đóng khi 1 bên rời trận
            self.sid_to_room.pop(opp_sid, None)
            self.rooms.pop(code, None)

        return code, opp_sid
