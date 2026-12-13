"""
NetworkWorker: QThread chạy asyncio event loop cho kết nối Online Pure P2P.
- Kết nối tới Signaling Server (FastAPI + Socket.io) CHỈ để ghép trận & trao đổi SDP/ICE.
- 100% nước đi, đầu hàng, cầu hòa, tái đấu và ping/pong đi trực tiếp qua WebRTC DataChannel.
- Hỗ trợ: Windows <-> Windows, Windows <-> Android, Android <-> Android.
"""
from __future__ import annotations

import asyncio
import json
import time

import socketio
from PySide6.QtCore import QThread, Signal

try:
    from aiortc import (
        RTCConfiguration,
        RTCIceServer,
        RTCPeerConnection,
        RTCSessionDescription,
    )
    from aiortc.sdp import candidate_from_sdp
    _HAS_WEBRTC = True
except ImportError:
    _HAS_WEBRTC = False

STUN_SERVER = "stun:stun.l.google.com:19302"


class NetworkWorker(QThread):
    connected         = Signal()
    room_created      = Signal(str)           # room_code
    queue_waiting     = Signal(str)           # message
    match_found       = Signal(str, str, str) # room_code, color, opponent_name
    p2p_ready         = Signal()              # DataChannel opened
    opponent_move     = Signal(str)           # uci
    opponent_resigned = Signal()
    draw_offered      = Signal()
    draw_declined     = Signal()
    draw_accepted     = Signal()
    rematch_offered   = Signal()
    rematch_accepted  = Signal()
    opponent_left     = Signal(str)           # reason
    transport_changed = Signal(str)           # "Đang thiết lập WebRTC P2P..." | "WebRTC P2P (RTT: X ms)"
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
        self._pc: RTCPeerConnection | None = None
        self._dc = None
        self._p2p_ready = False
        self._pending_ice: list[dict] = []

    # ── Public thread-safe API ────────────────────────────────────────────────
    def send_move(self, uci: str) -> None:
        self._send_dc_json({"type": "move", "uci": uci})

    def send_resign(self) -> None:
        self._send_dc_json({"type": "resign"})

    def send_draw_offer(self) -> None:
        self._send_dc_json({"type": "draw_offer"})

    def send_draw_response(self, accept: bool) -> None:
        self._send_dc_json({"type": "draw_accept" if accept else "draw_decline"})

    def send_rematch_offer(self) -> None:
        self._send_dc_json({"type": "rematch_offer"})

    def send_rematch_accept(self) -> None:
        self._send_dc_json({"type": "rematch_accept"})

    def _send_dc_json(self, payload: dict) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._async_send_dc(payload), self._loop)

    def stop(self) -> None:
        if self._loop and self._loop.is_running() and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)

    # ── Thread Entry ──────────────────────────────────────────────────────────
    def run(self) -> None:
        if not _HAS_WEBRTC:
            self.error_occurred.emit("Thiếu thư viện aiortc để chạy P2P thuần. Hãy chạy: pip install aiortc")
            return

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
            if not self._stop_event.is_set() and not self._p2p_ready:
                self.opponent_left.emit("Mất kết nối tới Signaling Server.")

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
            self.transport_changed.emit("Đang thiết lập kênh WebRTC P2P...")
            self.match_found.emit(self._room_code, color, opponent)
            asyncio.create_task(self._setup_webrtc(is_initiator))

        @sio.on("webrtc_signal")
        async def on_webrtc_signal(data: dict) -> None:
            await self._handle_webrtc_signal(data)

        @sio.on("opponent_left")
        async def on_opponent_left(data: dict) -> None:
            self.opponent_left.emit(data.get("reason", "Đối thủ đã thoát."))

        try:
            await sio.connect(
                self._server_url,
                headers={"ngrok-skip-browser-warning": "true"},
                transports=["websocket", "polling"],
            )
        except Exception as exc:
            self.error_occurred.emit(
                f"Không thể kết nối tới Signaling Server ({self._server_url}):\n{exc}"
            )
            return

        ping_task = asyncio.create_task(self._ping_loop())
        await self._stop_event.wait()
        ping_task.cancel()

        if self._pc:
            await self._pc.close()
            self._pc = None
        if sio.connected:
            await sio.disconnect()

    async def _async_send_dc(self, payload: dict) -> None:
        if self._p2p_ready and self._dc and self._dc.readyState == "open":
            self._dc.send(json.dumps(payload))
        else:
            self.error_occurred.emit("Kênh P2P WebRTC chưa sẵn sàng hoặc bị chặn NAT.")

    async def _ping_loop(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(3.0)
            if self._p2p_ready and self._dc and self._dc.readyState == "open":
                try:
                    ts = int(time.monotonic() * 1000)
                    self._dc.send(json.dumps({"type": "ping", "ts": ts}))
                except Exception:
                    pass

    def _attach_datachannel(self, dc) -> None:
        self._dc = dc

        @dc.on("open")
        def on_open() -> None:
            self._p2p_ready = True
            self.transport_changed.emit("WebRTC P2P Direct")
            self.p2p_ready.emit()

        @dc.on("close")
        def on_close() -> None:
            self._p2p_ready = False
            self.transport_changed.emit("Kênh P2P đã đóng")

        @dc.on("message")
        def on_message(msg: str) -> None:
            try:
                if isinstance(msg, bytes):
                    msg = msg.decode("utf-8")
                payload = json.loads(msg)
                mtype = payload.get("type")
                if mtype == "move" and payload.get("uci"):
                    self.opponent_move.emit(payload["uci"])
                elif mtype == "resign":
                    self.opponent_resigned.emit()
                elif mtype == "draw_offer":
                    self.draw_offered.emit()
                elif mtype == "draw_accept":
                    self.draw_accepted.emit()
                elif mtype == "draw_decline":
                    self.draw_declined.emit()
                elif mtype == "rematch_offer":
                    self.rematch_offered.emit()
                elif mtype == "rematch_accept":
                    self.rematch_accepted.emit()
                elif mtype == "ping":
                    if self._dc and self._dc.readyState == "open":
                        self._dc.send(json.dumps({"type": "pong", "ts": payload.get("ts", 0)}))
                elif mtype == "pong":
                    sent_ts = int(payload.get("ts", 0))
                    if sent_ts > 0:
                        rtt = max(1, int(time.monotonic() * 1000) - sent_ts)
                        self.transport_changed.emit(f"WebRTC P2P Direct (RTT: {rtt} ms)")
            except Exception:
                pass

    async def _wait_ice_complete(self, pc: RTCPeerConnection, timeout: float = 2.5) -> None:
        deadline = time.monotonic() + timeout
        while pc.iceGatheringState != "complete" and time.monotonic() < deadline:
            await asyncio.sleep(0.05)

    async def _setup_webrtc(self, is_initiator: bool) -> None:
        try:
            config = RTCConfiguration(iceServers=[RTCIceServer(urls=[STUN_SERVER])])
            pc = RTCPeerConnection(configuration=config)
            self._pc = pc

            @pc.on("datachannel")
            def on_datachannel(channel) -> None:
                self._attach_datachannel(channel)

            @pc.on("iceconnectionstatechange")
            async def on_ice_state() -> None:
                if pc.iceConnectionState == "failed":
                    self.error_occurred.emit(
                        "Kết nối P2P thất bại (do NAT đối xứng / Firewall chặn UDP)."
                    )

            if is_initiator:
                dc = pc.createDataChannel("chess-moves")
                self._attach_datachannel(dc)
                offer = await pc.createOffer()
                await pc.setLocalDescription(offer)
                await self._wait_ice_complete(pc)
                local = pc.localDescription
                if self._sio and self._sio.connected and local:
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": "offer",
                            "payload": {"sdp": local.sdp, "type": local.type},
                        },
                    )
        except Exception as exc:
            self.error_occurred.emit(f"Lỗi khởi tạo WebRTC P2P: {exc}")

    async def _flush_pending_ice(self) -> None:
        if not self._pc or not self._pc.remoteDescription:
            return
        while self._pending_ice:
            payload = self._pending_ice.pop(0)
            await self._apply_ice_payload(payload)

    async def _apply_ice_payload(self, payload: dict) -> None:
        if not self._pc:
            return
        raw = (payload.get("candidate") or "").strip()
        if not raw:
            return
        if raw.startswith("candidate:"):
            raw = raw[len("candidate:"):]
        cand = candidate_from_sdp(raw)
        cand.sdpMid = payload.get("sdpMid")
        cand.sdpMLineIndex = payload.get("sdpMLineIndex")
        await self._pc.addIceCandidate(cand)

    async def _handle_webrtc_signal(self, data: dict) -> None:
        try:
            sig_type = data.get("type")
            payload = data.get("payload", {})
            if sig_type == "offer":
                if self._pc is None:
                    await self._setup_webrtc(is_initiator=False)
                assert self._pc is not None
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
                await self._flush_pending_ice()
                answer = await self._pc.createAnswer()
                await self._pc.setLocalDescription(answer)
                await self._wait_ice_complete(self._pc)
                local = self._pc.localDescription
                if self._sio and self._sio.connected and local:
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": "answer",
                            "payload": {"sdp": local.sdp, "type": local.type},
                        },
                    )
            elif sig_type == "answer" and self._pc:
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
                await self._flush_pending_ice()
            elif sig_type == "ice":
                if self._pc and self._pc.remoteDescription:
                    await self._apply_ice_payload(payload)
                else:
                    self._pending_ice.append(payload)
        except Exception as exc:
            self.error_occurred.emit(f"Lỗi trao đổi tín hiệu WebRTC: {exc}")
