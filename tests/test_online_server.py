"""
Unit tests cho Server RoomManager, SQLite Auth/Games DB và Pure P2P aiortc DataChannel.
"""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

from server import db
from server.room_manager import RoomManager


class TestRoomManager(unittest.TestCase):
    def test_create_and_join_room(self) -> None:
        mgr = RoomManager()
        room = mgr.create_room("sid1", "Alice")
        self.assertEqual(len(room.code), 6)
        self.assertFalse(room.is_full)

        joined, err = mgr.join_room(room.code, "sid2", "Bob")
        self.assertEqual(err, "")
        self.assertIsNotNone(joined)
        self.assertTrue(joined.is_full)  # type: ignore[union-attr]
        self.assertEqual(joined.players[0].color, "white")  # type: ignore[union-attr]
        self.assertEqual(joined.players[1].color, "black")  # type: ignore[union-attr]

        extra, err2 = mgr.join_room(room.code, "sid3", "Eve")
        self.assertIsNone(extra)
        self.assertIn("đủ 2 người", err2)

    def test_quick_match(self) -> None:
        mgr = RoomManager()
        r1 = mgr.quick_match("sid1", "Alice")
        self.assertIsNone(r1)
        self.assertEqual(len(mgr.waiting_queue), 1)

        r2 = mgr.quick_match("sid2", "Bob")
        self.assertIsNotNone(r2)
        self.assertTrue(r2.is_full)  # type: ignore[union-attr]
        self.assertEqual(len(mgr.waiting_queue), 0)

    def test_leave_notifies_opponent(self) -> None:
        mgr = RoomManager()
        room = mgr.create_room("sid1", "Alice")
        mgr.join_room(room.code, "sid2", "Bob")

        code, opp_sid = mgr.leave("sid1")
        self.assertEqual(code, room.code)
        self.assertEqual(opp_sid, "sid2")
        self.assertNotIn(room.code, mgr.rooms)


class TestServerAuthAndHistory(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self._tmp.name) / "test.db"
        db.init_db()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_register_login_and_save_game(self) -> None:
        u1, err1 = db.register_user("alice", "pass123")
        self.assertEqual(err1, "")
        self.assertEqual(u1["elo"], 1200)  # type: ignore[index]

        u2, err2 = db.register_user("bob", "pass456")
        self.assertEqual(err2, "")
        self.assertIsNotNone(u2)

        auth_u, auth_err = db.authenticate_user("alice", "pass123")
        self.assertEqual(auth_err, "")
        self.assertEqual(auth_u["username"], "alice")  # type: ignore[index]

        db.save_game("alice", "bob", "white", "Checkmate", "online", "1. e4 e5")
        alice_after = db.get_user("alice")
        bob_after = db.get_user("bob")
        self.assertGreater(alice_after["elo"], 1200)  # type: ignore[index]
        self.assertLess(bob_after["elo"], 1200)  # type: ignore[index]
        self.assertEqual(len(db.get_user_games("alice")), 1)


class TestPureP2PLoopback(unittest.TestCase):
    def test_aiortc_datachannel_move_exchange(self) -> None:
        async def run_loopback() -> list[str]:
            cfg = RTCConfiguration(iceServers=[])
            pc1 = RTCPeerConnection(configuration=cfg)
            pc2 = RTCPeerConnection(configuration=cfg)
            received: list[str] = []
            done = asyncio.Event()

            @pc2.on("datachannel")
            def on_dc(channel) -> None:
                @channel.on("message")
                def on_msg(msg: str) -> None:
                    received.append(msg)
                    if len(received) >= 3:
                        done.set()

            dc1 = pc1.createDataChannel("chess-moves")

            @dc1.on("open")
            def on_open() -> None:
                dc1.send(json.dumps({"type": "move", "uci": "e2e4", "seq": 1, "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"}))
                dc1.send(json.dumps({"type": "chat", "sender": "Alice", "text": "hello p2p"}))
                dc1.send(json.dumps({"type": "sync_state", "moves": ["e2e4"], "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", "seq": 1}))

            offer = await pc1.createOffer()
            await pc1.setLocalDescription(offer)
            for _ in range(100):
                if pc1.iceGatheringState == "complete":
                    break
                await asyncio.sleep(0.02)

            await pc2.setRemoteDescription(
                RTCSessionDescription(sdp=pc1.localDescription.sdp, type=pc1.localDescription.type)
            )
            answer = await pc2.createAnswer()
            await pc2.setLocalDescription(answer)
            for _ in range(100):
                if pc2.iceGatheringState == "complete":
                    break
                await asyncio.sleep(0.02)

            await pc1.setRemoteDescription(
                RTCSessionDescription(sdp=pc2.localDescription.sdp, type=pc2.localDescription.type)
            )

            await asyncio.wait_for(done.wait(), timeout=5.0)
            await pc1.close()
            await pc2.close()
            return received

        msgs = asyncio.run(run_loopback())
        self.assertEqual(len(msgs), 3)
        parsed = [json.loads(m) for m in msgs]
        self.assertEqual(parsed[0]["uci"], "e2e4")
        self.assertEqual(parsed[0]["seq"], 1)
        self.assertEqual(parsed[1]["type"], "chat")
        self.assertEqual(parsed[2]["type"], "sync_state")


if __name__ == "__main__":
    unittest.main()
