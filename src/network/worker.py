"""
NetworkWorker: QThread chạy asyncio event loop cho kết nối Online PvP.
- Kết nối tới Signaling Server (FastAPI + Socket.io).
- Tự động thiết lập kênh P2P WebRTC DataChannel (nếu có aiortc) qua Google STUN.
- Tự động fallback sang Socket.io Relay nếu P2P chưa sẵn sàng hoặc bị chặn NAT.
"""
from __future__ import annotations

import asyncio
import json

import socketio
from PySide6.QtCore import QThread, Signal

try:
    from aiortc import (
        RTCConfiguration,
        RTCIceCandidate,
        RTCIceServer,
        RTCPeerConnection,
        RTCSessionDescription,
    )
    _HAS_WEBRTC = True
except ImportError:
    _HAS_WEBRTC = False

STUN_SERVER = "stun:stun.l.google.com:19302"


class NetworkWorker(QThread):
    connected         = Signal()
    room_created      = Signal(str)           # room_code
    queue_waiting     = Signal(str)           # message
    match_found       = Signal(str, str, str) # room_code, color, opponent_name
    opponent_move     = Signal(str)           # uci
    opponent_resigned = Signal()
    opponent_left     = Signal(str)           # reason
    transport_changed = Signal(str)           # "WebRTC P2P" | "Socket.io Relay"
    error_occurred    = Signal(str)           # message

    def __init__(
        self,
        server_url:  str,
        action:      str,          # "create" | "join" | "quick"
        player_name: str,
        room_code:   str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._server_url  = server_url.strip().rstrip("/")
        self._action      = action
        self._player_name = player_name.strip() or "Player"
        self._room_code   = room_code.strip().upper()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._sio: socketio.AsyncClient | None = None
        self._pc = None
        self._dc = None
        self._p2p_ready = False

    # ── Public thread-safe API (gọi từ MainWindow) ────────────────────────────
    def send_move(self, uci: str) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._async_send_move(uci), self._loop)

    def send_resign(self) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._async_send_resign(), self._loop)

    def stop(self) -> None:
        if self._loop and self._loop.is_running() and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)

    # ── Thread Entry ──────────────────────────────────────────────────────────
    def run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._main())
        except Exception as exc:
            self.error_occurred.emit(f"Lỗi mạng: {exc}")
        finally:
            self._loop.close()
            self._loop = None

    async def _main(self) -> None:
        self._stop_event = asyncio.Event()
        sio = socketio.AsyncClient(reconnection=False)
        self._sio = sio

        @sio.event
        async def connect() -> None:
            self.connected.emit()
            if self._action == "create":
                await sio.emit("create_room", {"player_name": self._player_name})
            elif self._action == "join":
                await sio.emit(
                    "join_room",
                    {"room_code": self._room_code, "player_name": self._player_name},
                )
            else:
                await sio.emit("quick_match", {"player_name": self._player_name})

        @sio.event
        async def disconnect() -> None:
            if not self._stop_event.is_set():
                self.opponent_left.emit("Mất kết nối tới máy chủ.")

        @sio.on("room_created")
        async def on_room_created(data: dict) -> None:
            self._room_code = data.get("room_code", "")
            self.room_created.emit(self._room_code)

        @sio.on("queue_waiting")
        async def on_queue_waiting(data: dict) -> None:
            self.queue_waiting.emit(data.get("message", "Đang tìm đối thủ..."))

        @sio.on("room_error")
        async def on_room_error(data: dict) -> None:
            self.error_occurred.emit(data.get("message", "Không thể vào phòng."))
            self._stop_event.set()

        @sio.on("match_found")
        async def on_match_found(data: dict) -> None:
            self._room_code = data["room_code"]
            color = data["color"]
            opponent = data.get("opponent", "Đối thủ")
            is_initiator = bool(data.get("is_initiator", False))
            self.transport_changed.emit("Socket.io Relay")
            self.match_found.emit(self._room_code, color, opponent)
            if _HAS_WEBRTC:
                asyncio.create_task(self._setup_webrtc(is_initiator))

        @sio.on("webrtc_signal")
        async def on_webrtc_signal(data: dict) -> None:
            if _HAS_WEBRTC:
                await self._handle_webrtc_signal(data)

        @sio.on("game_move")
        async def on_game_move(data: dict) -> None:
            uci = data.get("uci")
            if uci:
                self.opponent_move.emit(uci)

        @sio.on("game_resign")
        async def on_game_resign(_data: dict) -> None:
            self.opponent_resigned.emit()

        @sio.on("opponent_left")
        async def on_opponent_left(data: dict) -> None:
            self.opponent_left.emit(data.get("reason", "Đối thủ đã thoát."))

        try:
            await sio.connect(self._server_url, transports=["websocket", "polling"])
        except Exception as exc:
            self.error_occurred.emit(
                f"Không thể kết nối tới Server ({self._server_url}):\n{exc}"
            )
            return

        await self._stop_event.wait()

        if self._pc:
            await self._pc.close()
            self._pc = None
        if sio.connected:
            await sio.disconnect()

    # ── Gửi nước đi / Đầu hàng ────────────────────────────────────────────────
    async def _async_send_move(self, uci: str) -> None:
        if self._p2p_ready and self._dc and self._dc.readyState == "open":
            self._dc.send(json.dumps({"type": "move", "uci": uci}))
        elif self._sio and self._sio.connected:
            await self._sio.emit(
                "game_move",
                {"room_code": self._room_code, "uci": uci},
            )

    async def _async_send_resign(self) -> None:
        if self._p2p_ready and self._dc and self._dc.readyState == "open":
            self._dc.send(json.dumps({"type": "resign"}))
        elif self._sio and self._sio.connected:
            await self._sio.emit("game_resign", {"room_code": self._room_code})

    # ── WebRTC P2P (tùy chọn, tự nâng cấp khi có aiortc) ──────────────────────
    def _attach_datachannel(self, dc) -> None:
        self._dc = dc

        @dc.on("open")
        def on_open() -> None:
            self._p2p_ready = True
            self.transport_changed.emit("WebRTC P2P (<50ms)")

        @dc.on("close")
        def on_close() -> None:
            self._p2p_ready = False
            self.transport_changed.emit("Socket.io Relay")

        @dc.on("message")
        def on_message(msg: str) -> None:
            try:
                payload = json.loads(msg)
                if payload.get("type") == "move" and payload.get("uci"):
                    self.opponent_move.emit(payload["uci"])
                elif payload.get("type") == "resign":
                    self.opponent_resigned.emit()
            except Exception:
                pass

    async def _setup_webrtc(self, is_initiator: bool) -> None:
        try:
            config = RTCConfiguration(iceServers=[RTCIceServer(urls=[STUN_SERVER])])
            pc = RTCPeerConnection(configuration=config)
            self._pc = pc

            @pc.on("datachannel")
            def on_datachannel(channel) -> None:
                self._attach_datachannel(channel)

            @pc.on("icecandidate")
            async def on_ice(candidate: RTCIceCandidate | None) -> None:
                if candidate and self._sio and self._sio.connected:
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": "ice",
                            "payload": {
                                "candidate": candidate.candidate,
                                "sdpMid": candidate.sdpMid,
                                "sdpMLineIndex": candidate.sdpMLineIndex,
                            },
                        },
                    )

            if is_initiator:
                dc = pc.createDataChannel("chess-moves")
                self._attach_datachannel(dc)
                offer = await pc.createOffer()
                await pc.setLocalDescription(offer)
                if self._sio and self._sio.connected:
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": "offer",
                            "payload": {"sdp": offer.sdp, "type": offer.type},
                        },
                    )
        except Exception:
            # Fallback êm sang Socket.io Relay
            self._p2p_ready = False

    async def _handle_webrtc_signal(self, data: dict) -> None:
        try:
            sig_type = data.get("type")
            payload = data.get("payload", {})
            if sig_type == "offer":
                if self._pc is None:
                    await self._setup_webrtc(is_initiator=False)
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
                answer = await self._pc.createAnswer()
                await self._pc.setLocalDescription(answer)
                if self._sio and self._sio.connected:
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": "answer",
                            "payload": {"sdp": answer.sdp, "type": answer.type},
                        },
                    )
            elif sig_type == "answer" and self._pc:
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
            elif sig_type == "ice" and self._pc and payload.get("candidate"):
                await self._pc.addIceCandidate(
                    RTCIceCandidate(
                        candidate=payload["candidate"],
                        sdpMid=payload.get("sdpMid"),
                        sdpMLineIndex=payload.get("sdpMLineIndex"),
                    )
                )
        except Exception:
            self._p2p_ready = False
