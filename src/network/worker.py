from __future__ import annotations

import asyncio
from datetime import datetime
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

STUN_SERVERS = ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]
TURN_SERVERS = [
    ("turn:openrelay.metered.ca:80", "openrelayproject", "openrelayproject"),
    ("turn:openrelay.metered.ca:443", "openrelayproject", "openrelayproject"),
    ("turn:openrelay.metered.ca:443?transport=tcp", "openrelayproject", "openrelayproject"),
]


class NetworkWorker(QThread):
    connected           = Signal()
    room_created        = Signal(str)
    queue_waiting       = Signal(str)
    match_found         = Signal(str, str, str)
    p2p_ready           = Signal()
    opponent_move       = Signal(str, int, str)
    chat_received       = Signal(str, str)
    sync_requested      = Signal()
    sync_state_received = Signal(list, str, int)
    opponent_resigned   = Signal()
    draw_offered        = Signal()
    draw_declined       = Signal()
    draw_accepted       = Signal()
    rematch_offered     = Signal()
    rematch_accepted    = Signal()
    reconnecting        = Signal(str)
    opponent_left       = Signal(str)
    transport_changed   = Signal(str)
    error_occurred      = Signal(str)
    log_event           = Signal(str)

    def __init__(
        self,
        server_url:  str,
        action:      str,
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
        self._relay_fallback = False
        self._has_connected_once = False
        self._is_initiator = False
        self._had_match = False
        self._restarting = False
        self._restart_attempts = 0
        self._pending_ice: list[dict] = []

    def _log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.log_event.emit(f"[{ts}] {msg}")

    def _summarize_sdp_cands(self, sdp: str) -> list[str]:
        out = []
        for line in sdp.splitlines():
            if line.startswith("a=candidate:"):
                parts = line.split()
                if len(parts) >= 8:
                    out.append(f"{parts[7]} {parts[4]}:{parts[5]} ({parts[2]})")
        return out

    def send_move(self, uci: str, seq: int = 0, fen: str = "") -> None:
        self._send_dc_json({"type": "move", "uci": uci, "seq": seq, "fen": fen})

    def send_chat(self, text: str) -> None:
        clean = text.strip()
        if clean:
            self._send_dc_json({"type": "chat", "sender": self._player_name, "text": clean})

    def send_sync_request(self) -> None:
        self._send_dc_json({"type": "sync_request"})

    def send_sync_state(self, moves_uci: list[str], fen: str, seq: int) -> None:
        self._send_dc_json({"type": "sync_state", "moves": moves_uci, "fen": fen, "seq": seq})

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

    def trigger_ice_restart(self) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._perform_ice_restart(), self._loop)

    def _send_dc_json(self, payload: dict) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._async_send_dc(payload), self._loop)

    def stop(self) -> None:
        if self._loop and self._loop.is_running() and self._stop_event:
            self._loop.call_soon_threadsafe(self._notify_leave_and_stop)

    def _notify_leave_and_stop(self) -> None:
        if self._p2p_ready and self._dc and self._dc.readyState == "open":
            try:
                self._dc.send(json.dumps({"type": "leave"}))
            except Exception:
                pass
        if self._stop_event:
            self._stop_event.set()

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
        sio = socketio.AsyncClient(reconnection=True, reconnection_attempts=5, reconnection_delay=1)
        self._sio = sio

        @sio.event
        async def connect() -> None:
            self._log(f"[SIG] Connected to {self._server_url}")
            self.connected.emit()
            if self._had_match and self._room_code:
                self._log(f"[SIG] Emit rejoin_room ({self._room_code})")
                await sio.emit("rejoin_room", {"room_code": self._room_code})
                return
            if self._action == "create":
                self._log(f"[SIG] Emit create_room (player={self._player_name})")
                await sio.emit("create_room", {"player_name": self._player_name})
            elif self._action == "join":
                self._log(f"[SIG] Emit join_room (code={self._room_code}, player={self._player_name})")
                await sio.emit(
                    "join_room",
                    {"room_code": self._room_code, "player_name": self._player_name},
                )
            else:
                self._log(f"[SIG] Emit quick_match (player={self._player_name})")
                await sio.emit("quick_match", {"player_name": self._player_name})

        @sio.event
        async def disconnect() -> None:
            self._log("[SIG] Disconnected from Signaling Server")
            if not self._stop_event.is_set() and not self._p2p_ready and not self._had_match:
                self.opponent_left.emit("Mất kết nối tới Signaling Server.")

        @sio.on("room_created")
        async def on_room_created(data: dict) -> None:
            self._room_code = data.get("room_code", "")
            self._log(f"[SIG] room_created: {self._room_code}")
            self.room_created.emit(self._room_code)

        @sio.on("queue_waiting")
        async def on_queue_waiting(data: dict) -> None:
            self._log("[SIG] queue_waiting")
            self.queue_waiting.emit(data.get("message", "Đang tìm đối thủ..."))

        @sio.on("room_error")
        async def on_room_error(data: dict) -> None:
            msg = data.get("message", "Không thể vào phòng.")
            self._log(f"[SIG] room_error: {msg}")
            self.error_occurred.emit(msg)
            self._stop_event.set()

        @sio.on("match_found")
        async def on_match_found(data: dict) -> None:
            self._room_code = data["room_code"]
            color = data["color"]
            opponent = data.get("opponent", "Đối thủ")
            self._is_initiator = bool(data.get("is_initiator", False))
            self._had_match = True
            self._has_connected_once = False
            self._restart_attempts = 0
            self._log(
                f"[SIG] match_found: room={self._room_code}, color={color}, opp={opponent}, initiator={self._is_initiator}"
            )
            self.transport_changed.emit("Đang thiết lập kênh WebRTC P2P...")
            self.match_found.emit(self._room_code, color, opponent)
            asyncio.create_task(self._setup_webrtc(self._is_initiator, is_restart=False))
            asyncio.create_task(self._handshake_watchdog())

        @sio.on("webrtc_signal")
        async def on_webrtc_signal(data: dict) -> None:
            await self._handle_webrtc_signal(data)

        @sio.on("p2p_relay")
        async def on_p2p_relay(data: dict) -> None:
            payload = (data or {}).get("payload")
            if isinstance(payload, dict):
                if not self._p2p_ready and not self._relay_fallback:
                    self._activate_relay_fallback("Nhận gói tin qua Socket.io Relay")
                self._dispatch_dc_payload(payload)

        @sio.on("opponent_left")
        async def on_opponent_left(data: dict) -> None:
            reason = data.get("reason", "Đối thủ đã thoát khỏi phòng.")
            self._log(f"[SIG] opponent_left: {reason}")
            self.opponent_left.emit(reason)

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

    def _activate_relay_fallback(self, reason: str) -> None:
        if self._relay_fallback or self._p2p_ready:
            return
        self._relay_fallback = True
        self._restarting = False
        self._log(f"[NET] Relay Fallback activated: {reason}")
        self.transport_changed.emit("Socket.io Relay (NAT Fallback)")
        self.p2p_ready.emit()

    async def _handshake_watchdog(self) -> None:
        await asyncio.sleep(10.0)
        if not self._stop_event.is_set() and self._had_match and not self._p2p_ready and not self._relay_fallback:
            self._activate_relay_fallback("WebRTC timeout 10s (CGNAT/Firewall)")

    async def _async_send_dc(self, payload: dict) -> None:
        if self._p2p_ready and self._dc and self._dc.readyState == "open":
            self._dc.send(json.dumps(payload))
        elif self._relay_fallback and self._sio and self._sio.connected and self._room_code:
            await self._sio.emit(
                "p2p_relay",
                {"room_code": self._room_code, "payload": payload},
            )
        else:
            self.error_occurred.emit("Kênh P2P WebRTC chưa sẵn sàng hoặc đang nối lại (ICE Restart).")

    async def _ping_loop(self) -> None:
        while not self._stop_event.is_set():
            await asyncio.sleep(3.0)
            if self._p2p_ready and self._dc and self._dc.readyState == "open":
                try:
                    ts = int(time.monotonic() * 1000)
                    self._dc.send(json.dumps({"type": "ping", "ts": ts}))
                except Exception:
                    pass

    def _attach_datachannel(self, dc, is_restart: bool = False) -> None:
        self._dc = dc

        @dc.on("open")
        def on_open() -> None:
            if self._p2p_ready:
                return
            self._p2p_ready = True
            self._has_connected_once = True
            self._restarting = False
            self._restart_attempts = 0
            self._log(f"[DC] DataChannel '{dc.label}' OPEN (P2P ready)")
            self.transport_changed.emit("WebRTC P2P Direct")
            self.p2p_ready.emit()
            if is_restart:
                try:
                    dc.send(json.dumps({"type": "sync_request"}))
                    self._log("[DC] Sent sync_request after ICE Restart")
                except Exception:
                    pass

        if dc.readyState == "open":
            on_open()

        @dc.on("close")
        def on_close() -> None:
            was_ready = self._p2p_ready
            self._p2p_ready = False
            self._log("[DC] DataChannel CLOSED")
            if not self._stop_event.is_set() and not self._restarting:
                self.transport_changed.emit("Kênh P2P đã đóng")
                if was_ready:
                    self.opponent_left.emit("Đối thủ đã thoát khỏi phòng.")

        @dc.on("message")
        def on_message(msg: str) -> None:
            try:
                if isinstance(msg, bytes):
                    msg = msg.decode("utf-8")
                payload = json.loads(msg)
                self._dispatch_dc_payload(payload)
            except Exception:
                pass

    def _dispatch_dc_payload(self, payload: dict) -> None:
        try:
            mtype = payload.get("type")
            if mtype == "move" and payload.get("uci"):
                self.opponent_move.emit(
                    payload["uci"],
                    int(payload.get("seq", 0)),
                    str(payload.get("fen", "")),
                )
            elif mtype == "chat" and payload.get("text"):
                self.chat_received.emit(
                    str(payload.get("sender", "Đối thủ")),
                    str(payload["text"]),
                )
            elif mtype == "sync_request":
                self.sync_requested.emit()
            elif mtype == "sync_state":
                self.sync_state_received.emit(
                    list(payload.get("moves", [])),
                    str(payload.get("fen", "")),
                    int(payload.get("seq", 0)),
                )
            elif mtype == "resign":
                self.opponent_resigned.emit()
            elif mtype == "leave":
                self._p2p_ready = False
                self._log("[DC] Recv leave from opponent")
                self.opponent_left.emit("Đối thủ đã thoát khỏi phòng.")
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

    async def _schedule_ice_restart(self, pc: RTCPeerConnection) -> None:
        await asyncio.sleep(1.5)
        if self._stop_event.is_set() or self._pc is not pc:
            return
        if pc.iceConnectionState in ("connected", "completed"):
            return
        await self._perform_ice_restart()

    async def _perform_ice_restart(self) -> None:
        if self._restarting or self._stop_event.is_set() or not self._had_match:
            return
        if self._restart_attempts >= 3:
            self._activate_relay_fallback("ICE Restart thất bại sau 3 lần")
            return

        self._restarting = True
        self._p2p_ready = False
        self._restart_attempts += 1
        msg = f"Mạng gián đoạn - Đang ICE Restart lần {self._restart_attempts}/3..."
        self.reconnecting.emit(msg)
        self.transport_changed.emit(msg)

        if self._sio and not self._sio.connected:
            try:
                await self._sio.connect(
                    self._server_url,
                    headers={"ngrok-skip-browser-warning": "true"},
                    transports=["websocket", "polling"],
                )
            except Exception:
                pass
        if self._sio and self._sio.connected and self._room_code:
            await self._sio.emit("rejoin_room", {"room_code": self._room_code})
            await asyncio.sleep(0.2)

        if self._is_initiator:
            await self._setup_webrtc(is_initiator=True, is_restart=True)
        else:
            if self._sio and self._sio.connected and self._room_code:
                await self._sio.emit(
                    "webrtc_signal",
                    {"room_code": self._room_code, "type": "ice_restart_request", "payload": {}},
                )

    async def _setup_webrtc(self, is_initiator: bool, is_restart: bool = False) -> None:
        try:
            if self._pc is not None:
                try:
                    await self._pc.close()
                except Exception:
                    pass
                self._pc = None
            self._pending_ice.clear()

            ice_servers = [RTCIceServer(urls=STUN_SERVERS)]
            for url, user, cred in TURN_SERVERS:
                ice_servers.append(RTCIceServer(urls=[url], username=user, credential=cred))
            config = RTCConfiguration(iceServers=ice_servers)
            pc = RTCPeerConnection(configuration=config)
            self._pc = pc

            @pc.on("datachannel")
            def on_datachannel(channel) -> None:
                self._log(f"[RTC] on_datachannel received: label={channel.label}, state={channel.readyState}")
                self._attach_datachannel(channel, is_restart=is_restart)

            @pc.on("connectionstatechange")
            async def on_conn_state() -> None:
                self._log(f"[RTC] connectionState -> {pc.connectionState}")

            @pc.on("icegatheringstatechange")
            async def on_gather_state() -> None:
                self._log(f"[RTC] iceGatheringState -> {pc.iceGatheringState}")

            @pc.on("iceconnectionstatechange")
            async def on_ice_state() -> None:
                self._log(f"[RTC] iceConnectionState -> {pc.iceConnectionState}")
                if self._stop_event.is_set() or self._pc is not pc:
                    return
                if pc.iceConnectionState == "failed":
                    if self._has_connected_once:
                        asyncio.create_task(self._schedule_ice_restart(pc))
                    else:
                        self._log("[RTC] FAILED before first connect -> switching to Socket.io Relay")
                        self._activate_relay_fallback("Symmetric NAT / Firewall chặn UDP")
                elif pc.iceConnectionState == "disconnected" and self._has_connected_once:
                    asyncio.create_task(self._schedule_ice_restart(pc))

            if is_initiator:
                self._log(f"[RTC] Creating Offer (is_restart={is_restart}) with STUN={STUN_SERVERS}")
                dc = pc.createDataChannel("chess-moves")
                self._attach_datachannel(dc, is_restart=is_restart)
                offer = await pc.createOffer()
                await pc.setLocalDescription(offer)
                await self._wait_ice_complete(pc)
                local = pc.localDescription
                if self._sio and self._sio.connected and local:
                    cands = self._summarize_sdp_cands(local.sdp)
                    self._log(f"[RTC] Local Offer candidates ({len(cands)}): {cands}")
                    sig_type = "ice_restart_offer" if is_restart else "offer"
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": sig_type,
                            "payload": {"sdp": local.sdp, "type": local.type},
                        },
                    )
                    self._log(f"[SIG] Sent {sig_type}")
        except Exception as exc:
            self._restarting = False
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
        self._log(f"[ICE] addIceCandidate: {cand.type} {cand.ip}:{cand.port} ({cand.protocol})")
        await self._pc.addIceCandidate(cand)

    async def _handle_webrtc_signal(self, data: dict) -> None:
        try:
            sig_type = data.get("type")
            payload = data.get("payload", {})
            self._log(f"[SIG] Recv webrtc_signal: {sig_type}")
            if sig_type == "ice_restart_request":
                if self._is_initiator:
                    self._restarting = False
                    await self._perform_ice_restart()
                return

            if sig_type in ("offer", "ice_restart_offer"):
                is_restart = sig_type == "ice_restart_offer"
                if self._pc is None or is_restart:
                    await self._setup_webrtc(is_initiator=False, is_restart=is_restart)
                assert self._pc is not None
                rem_cands = self._summarize_sdp_cands(payload.get("sdp", ""))
                self._log(f"[RTC] Remote Offer SDP candidates ({len(rem_cands)}): {rem_cands}")
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
                await self._flush_pending_ice()
                answer = await self._pc.createAnswer()
                await self._pc.setLocalDescription(answer)
                await self._wait_ice_complete(self._pc)
                local = self._pc.localDescription
                if self._sio and self._sio.connected and local:
                    loc_cands = self._summarize_sdp_cands(local.sdp)
                    self._log(f"[RTC] Local Answer candidates ({len(loc_cands)}): {loc_cands}")
                    ans_type = "ice_restart_answer" if is_restart else "answer"
                    await self._sio.emit(
                        "webrtc_signal",
                        {
                            "room_code": self._room_code,
                            "type": ans_type,
                            "payload": {"sdp": local.sdp, "type": local.type},
                        },
                    )
                    self._log(f"[SIG] Sent {ans_type}")
            elif sig_type in ("answer", "ice_restart_answer") and self._pc:
                rem_cands = self._summarize_sdp_cands(payload.get("sdp", ""))
                self._log(f"[RTC] Remote Answer SDP candidates ({len(rem_cands)}): {rem_cands}")
                await self._pc.setRemoteDescription(
                    RTCSessionDescription(sdp=payload["sdp"], type=payload["type"])
                )
                await self._flush_pending_ice()
            elif sig_type == "ice_done" and self._pc:
                self._log("[ICE] Recv ice_done -> addIceCandidate(None)")
                await self._pc.addIceCandidate(None)
            elif sig_type == "ice":
                if self._pc and self._pc.remoteDescription:
                    await self._apply_ice_payload(payload)
                else:
                    self._pending_ice.append(payload)
                    self._log(f"[ICE] Queued early remote ICE (pending={len(self._pending_ice)})")
        except Exception as exc:
            self._restarting = False
            self._log(f"[ERR] _handle_webrtc_signal ({data.get('type')}): {type(exc).__name__}: {exc}")
            self.error_occurred.emit(f"Lỗi trao đổi tín hiệu WebRTC: {exc}")
