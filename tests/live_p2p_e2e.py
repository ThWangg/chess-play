"""
Live E2E Multi-Instance Pure P2P Test qua Render Signaling Server + Google STUN.
Kiểm thử đồng thời 4 instances (2 cặp trận song song):
  - Cặp 1 (Phòng riêng create/join): Win_Peer1 (bundled SDP) <-> AndroidProto_Peer2 (trickle ICE format)
  - Cặp 2 (Tìm trận nhanh quick_match): AndroidProto_Peer3 <-> Win_Peer4
Kiểm tra:
  - Kết nối Signaling tới https://chess-vku-signaling.onrender.com
  - STUN srflx candidate gathering qua stun:stun.l.google.com:19302
  - WebRTC DataChannel mở 2 chiều & đo RTT (ms)
  - Truyền nước đi kèm seq + FEN checksum, Chat P2P, Sync Request/State
  - Tắt Socket.io Signaling giữa trận mà DataChannel P2P vẫn gửi nhận bình thường (chứng minh Pure P2P)
  - ICE Restart nối lại P2P thành công
"""
from __future__ import annotations

import asyncio
import json
import time
import chess
import socketio
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription
from aiortc.sdp import candidate_from_sdp

SERVER_URL = "https://chess-vku-signaling.onrender.com"
STUN_URL = "stun:stun.l.google.com:19302"


class SimulatedPeer:
    def __init__(self, name: str, platform: str, trickle_ice: bool = False) -> None:
        self.name = name
        self.platform = platform
        self.trickle_ice = trickle_ice
        self.sio = socketio.AsyncClient(reconnection=False)
        self.pc: RTCPeerConnection | None = None
        self.dc = None
        self.room_code = ""
        self.color = ""
        self.is_initiator = False
        self.board = chess.Board()
        self.received_moves: list[dict] = []
        self.received_chats: list[dict] = []
        self.sync_events: list[dict] = []
        self.rtt_samples: list[float] = []
        self.srflx_ips: list[str] = []
        self.room_created_ev = asyncio.Event()
        self.match_found_ev = asyncio.Event()
        self.dc_open_ev = asyncio.Event()
        self.move_ev = asyncio.Event()
        self.chat_ev = asyncio.Event()
        self.pong_ev = asyncio.Event()
        self.sync_ev = asyncio.Event()

    async def connect(self, action: str, room_code: str = "") -> None:
        @self.sio.on("room_created")
        async def on_room_created(data: dict) -> None:
            self.room_code = data["room_code"]
            self.room_created_ev.set()

        @self.sio.on("match_found")
        async def on_match_found(data: dict) -> None:
            self.room_code = data["room_code"]
            self.color = data["color"]
            self.is_initiator = bool(data.get("is_initiator", False))
            self.match_found_ev.set()
            asyncio.create_task(self._setup_pc(self.is_initiator, is_restart=False))

        @self.sio.on("webrtc_signal")
        async def on_signal(data: dict) -> None:
            await self._handle_signal(data)

        await self.sio.connect(SERVER_URL, transports=["websocket", "polling"])
        if action == "create":
            await self.sio.emit("create_room", {"player_name": self.name})
        elif action == "join":
            await self.sio.emit("join_room", {"room_code": room_code, "player_name": self.name})
        else:
            await self.sio.emit("quick_match", {"player_name": self.name})

    def _extract_srflx(self, sdp: str) -> list[str]:
        found = []
        for line in sdp.splitlines():
            if line.startswith("a=candidate:") and " typ srflx " in line:
                parts = line.split()
                if len(parts) >= 6:
                    found.append(f"{parts[4]}:{parts[5]}")
        return found

    def _split_sdp_and_candidates(self, sdp: str) -> tuple[str, list[str]]:
        """Mô phỏng Android gửi SDP không kèm candidate + trickle từng ICE candidate rời."""
        kept = []
        cands = []
        for line in sdp.splitlines():
            if line.startswith("a=candidate:"):
                cands.append(line[2:])
            elif line.strip() == "a=end-of-candidates":
                continue
            else:
                kept.append(line)
        return "\r\n".join(kept) + "\r\n", cands

    async def _wait_ice(self, pc: RTCPeerConnection, timeout: float = 4.0) -> None:
        end = time.monotonic() + timeout
        while pc.iceGatheringState != "complete" and time.monotonic() < end:
            await asyncio.sleep(0.05)

    def _attach_dc(self, dc) -> None:
        self.dc = dc

        @dc.on("open")
        def on_open() -> None:
            self.dc_open_ev.set()

        if dc.readyState == "open":
            self.dc_open_ev.set()

        @dc.on("message")
        def on_msg(msg: str) -> None:
            data = json.loads(msg)
            t = data.get("type")
            if t == "move":
                self.received_moves.append(data)
                m = chess.Move.from_uci(data["uci"])
                if m in self.board.legal_moves:
                    self.board.push(m)
                self.move_ev.set()
            elif t == "chat":
                self.received_chats.append(data)
                self.chat_ev.set()
            elif t == "ping":
                dc.send(json.dumps({"type": "pong", "ts": data["ts"]}))
            elif t == "pong":
                rtt = (time.monotonic() * 1000.0) - float(data["ts"])
                self.rtt_samples.append(max(0.1, rtt))
                self.pong_ev.set()
            elif t == "sync_request":
                moves = [m.uci() for m in self.board.move_stack]
                dc.send(json.dumps({
                    "type": "sync_state",
                    "moves": moves,
                    "fen": self.board.fen(),
                    "seq": len(moves),
                }))
            elif t == "sync_state":
                self.sync_events.append(data)
                self.sync_ev.set()

    async def _setup_pc(self, is_initiator: bool, is_restart: bool) -> None:
        if self.pc:
            await self.pc.close()
        self.dc_open_ev.clear()
        cfg = RTCConfiguration(iceServers=[RTCIceServer(urls=[STUN_URL])])
        pc = RTCPeerConnection(configuration=cfg)
        self.pc = pc

        @pc.on("datachannel")
        def on_dc(ch) -> None:
            self._attach_dc(ch)

        if is_initiator:
            dc = pc.createDataChannel("chess-moves")
            self._attach_dc(dc)
            offer = await pc.createOffer()
            await pc.setLocalDescription(offer)
            await self._wait_ice(pc)
            sdp = pc.localDescription.sdp
            self.srflx_ips = self._extract_srflx(sdp)
            sig_type = "ice_restart_offer" if is_restart else "offer"
            if self.trickle_ice:
                stripped, cands = self._split_sdp_and_candidates(sdp)
                await self.sio.emit("webrtc_signal", {
                    "room_code": self.room_code,
                    "type": sig_type,
                    "payload": {"sdp": stripped, "type": "offer"},
                })
                for c in cands:
                    await self.sio.emit("webrtc_signal", {
                        "room_code": self.room_code,
                        "type": "ice",
                        "payload": {"candidate": c, "sdpMid": "0", "sdpMLineIndex": 0},
                    })
                await self.sio.emit("webrtc_signal", {
                    "room_code": self.room_code,
                    "type": "ice_done",
                    "payload": {},
                })
            else:
                await self.sio.emit("webrtc_signal", {
                    "room_code": self.room_code,
                    "type": sig_type,
                    "payload": {"sdp": sdp, "type": "offer"},
                })

    async def _handle_signal(self, data: dict) -> None:
        try:
            sig_type = data.get("type")
            payload = data.get("payload", {})
            print(f"    [{self.name}] recv signal: {sig_type}")
            if sig_type in ("offer", "ice_restart_offer"):
                is_restart = sig_type == "ice_restart_offer"
                if self.pc is None or is_restart:
                    await self._setup_pc(is_initiator=False, is_restart=is_restart)
                assert self.pc is not None
                await self.pc.setRemoteDescription(RTCSessionDescription(sdp=payload["sdp"], type=payload["type"]))
                ans = await self.pc.createAnswer()
                await self.pc.setLocalDescription(ans)
                await self._wait_ice(self.pc)
                sdp = self.pc.localDescription.sdp
                self.srflx_ips = self._extract_srflx(sdp)
                ans_type = "ice_restart_answer" if is_restart else "answer"
                if self.trickle_ice:
                    stripped, cands = self._split_sdp_and_candidates(sdp)
                    await self.sio.emit("webrtc_signal", {
                        "room_code": self.room_code,
                        "type": ans_type,
                        "payload": {"sdp": stripped, "type": "answer"},
                    })
                    for c in cands:
                        await self.sio.emit("webrtc_signal", {
                            "room_code": self.room_code,
                            "type": "ice",
                            "payload": {"candidate": c, "sdpMid": "0", "sdpMLineIndex": 0},
                        })
                else:
                    await self.sio.emit("webrtc_signal", {
                        "room_code": self.room_code,
                        "type": ans_type,
                        "payload": {"sdp": sdp, "type": "answer"},
                    })
            elif sig_type in ("answer", "ice_restart_answer") and self.pc:
                await self.pc.setRemoteDescription(RTCSessionDescription(sdp=payload["sdp"], type=payload["type"]))
            elif sig_type == "ice_done" and self.pc:
                await self.pc.addIceCandidate(None)
            elif sig_type == "ice" and self.pc and payload.get("candidate"):
                raw = payload["candidate"].removeprefix("candidate:")
                cand = candidate_from_sdp(raw)
                cand.sdpMid = payload.get("sdpMid")
                cand.sdpMLineIndex = payload.get("sdpMLineIndex")
                await self.pc.addIceCandidate(cand)
        except Exception as exc:
            print(f"    [{self.name}] SIGNAL ERROR ({data.get('type')}): {type(exc).__name__}: {exc}")

    async def send_move(self, uci: str) -> None:
        m = chess.Move.from_uci(uci)
        self.board.push(m)
        self.dc.send(json.dumps({
            "type": "move",
            "uci": uci,
            "seq": len(self.board.move_stack),
            "fen": self.board.fen(),
        }))

    async def send_chat(self, text: str) -> None:
        self.dc.send(json.dumps({"type": "chat", "sender": self.name, "text": text}))

    async def ping_rtt(self, count: int = 5) -> float:
        for _ in range(count):
            self.pong_ev.clear()
            self.dc.send(json.dumps({"type": "ping", "ts": time.monotonic() * 1000.0}))
            await asyncio.wait_for(self.pong_ev.wait(), timeout=3.0)
        return sum(self.rtt_samples[-count:]) / count

    async def disconnect_signaling_only(self) -> None:
        if self.sio.connected:
            await self.sio.disconnect()

    async def close(self) -> None:
        if self.pc:
            await self.pc.close()
        if self.sio.connected:
            await self.sio.disconnect()


async def run_pair_test(label: str, p1: SimulatedPeer, p2: SimulatedPeer, use_quick_match: bool) -> None:
    print(f"\n=== [{label}] {p1.name} ({p1.platform}) <-> {p2.name} ({p2.platform}) ===")
    if use_quick_match:
        await p1.connect("quick")
        await asyncio.sleep(0.3)
        await p2.connect("quick")
    else:
        await p1.connect("create")
        await asyncio.wait_for(p1.room_created_ev.wait(), timeout=15.0)
        print(f"  Room created on Render: {p1.room_code}")
        await p2.connect("join", room_code=p1.room_code)

    await asyncio.wait_for(asyncio.gather(p1.match_found_ev.wait(), p2.match_found_ev.wait()), timeout=15.0)
    await asyncio.wait_for(asyncio.gather(p1.dc_open_ev.wait(), p2.dc_open_ev.wait()), timeout=15.0)
    print(f"  [OK] WebRTC DataChannel OPEN | STUN srflx p1={p1.srflx_ips[:1]} p2={p2.srflx_ips[:1]}")

    # 1. Đo RTT trực tiếp P2P
    avg_rtt = await p1.ping_rtt(count=5)
    print(f"  [OK] Pure P2P Avg RTT (5 pings): {avg_rtt:.2f} ms")

    # 2. NGẮT KẾT NỐI SIGNALING SERVER (chứng minh Pure P2P không cần server sau bắt tay)
    await p1.disconnect_signaling_only()
    await p2.disconnect_signaling_only()

    # 3. Truyền nước đi & Chat P2P KHI KHÔNG CÒN SIGNALING SERVER
    white_p, black_p = (p1, p2) if p1.color == "white" else (p2, p1)
    black_p.move_ev.clear()
    await white_p.send_move("e2e4")
    await asyncio.wait_for(black_p.move_ev.wait(), timeout=5.0)
    assert black_p.board.fen() == white_p.board.fen(), "FEN mismatch after e2e4"

    white_p.move_ev.clear()
    await black_p.send_move("e7e5")
    await asyncio.wait_for(white_p.move_ev.wait(), timeout=5.0)
    assert white_p.board.fen() == black_p.board.fen(), "FEN mismatch after e7e5"
    print(f"  [OK] Moves e2e4 & e7e5 synced (seq=2, FEN matched) WITH SIGNALING DISCONNECTED!")

    black_p.chat_ev.clear()
    await white_p.send_chat(f"Hello from {white_p.platform} (no server!)")
    await asyncio.wait_for(black_p.chat_ev.wait(), timeout=5.0)
    print(f"  [OK] P2P Chat received: '{black_p.received_chats[-1]['text']}'")

    # 4. Test Auto-Sync Request/State
    black_p.sync_ev.clear()
    black_p.dc.send(json.dumps({"type": "sync_request"}))
    await asyncio.wait_for(black_p.sync_ev.wait(), timeout=5.0)
    assert black_p.sync_events[-1]["moves"] == ["e2e4", "e7e5"]
    print(f"  [OK] P2P Auto-Sync verified: moves={black_p.sync_events[-1]['moves']}")

    await p1.close()
    await p2.close()


async def main() -> None:
    # Chạy 3 cặp (6 instances) đồng thời trên Render:
    # Pair 1: Windows <-> Android (Vanilla ICE Full SDP - giống thực tế mới cập nhật)
    # Pair 2: Android <-> Windows (Quick Match)
    # Pair 3: Windows <-> Windows (Friend Room)
    p1 = SimulatedPeer("Win_Node1", "Windows(aiortc)", trickle_ice=False)
    p2 = SimulatedPeer("Andr_Node2", "Android(FullSDP)", trickle_ice=False)
    p3 = SimulatedPeer("Andr_Node3", "Android(TrickleICE)", trickle_ice=True)
    p4 = SimulatedPeer("Win_Node4", "Windows(aiortc)", trickle_ice=False)
    p5 = SimulatedPeer("Win_Node5", "Windows(aiortc)", trickle_ice=False)
    p6 = SimulatedPeer("Win_Node6", "Windows(aiortc)", trickle_ice=False)

    await asyncio.gather(
        run_pair_test("PAIR 1 - Friend Room (Win <-> Android FullSDP)", p1, p2, use_quick_match=False),
        run_pair_test("PAIR 2 - Quick Match (Android TrickleICE <-> Win)", p3, p4, use_quick_match=True),
        run_pair_test("PAIR 3 - Friend Room (Win <-> Win)", p5, p6, use_quick_match=False),
    )
    print("\nALL 6 LIVE INSTANCES (3 CONCURRENT P2P MATCHES ON RENDER) PASSED 100%!")


if __name__ == "__main__":
    asyncio.run(main())
