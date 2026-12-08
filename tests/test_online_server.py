"""
Unit tests cho Server RoomManager (tạo phòng, vào phòng, ghép trận nhanh, rời phòng).
"""
import unittest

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

        # Phòng đủ 2 người không thể vào thêm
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


if __name__ == "__main__":
    unittest.main()
