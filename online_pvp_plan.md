# Kế Hoạch Nâng Cấp: Chế Độ Đánh Trực Tuyến (Online PvP)

## 1. Mục Tiêu & Kiến Trúc Tổng Thể
Bổ sung chế độ thứ 4: **🌐 Đánh trực tuyến (Online PvP)** cho phép 2 máy chơi cờ với nhau theo thời gian thực thông qua:
1. **Central Signaling & Relay Server (`server/`):** Python **FastAPI + Socket.io** chạy headless trong Terminal.
2. **Desktop Network Client (`src/network/`):** Chạy trên `QThread` riêng với `asyncio` để không làm đơ giao diện PySide6.
3. **Cơ chế truyền nước đi kép (Hybrid P2P + Fallback):**
   - **Ưu tiên P2P (`aiortc` WebRTC DataChannel):** Kết nối trực tiếp máy-đối-máy qua Google STUN (`stun:stun.l.google.com:19302`) cho độ trễ thấp.
   - **Tự động Fallback (Socket.io Relay):** Nếu mạng bị chặn NAT/Firewall hoặc chưa cài `aiortc`, server tự động chuyển tiếp nước đi qua Socket.io để đảm bảo luôn chơi được.

```mermaid
flowchart LR
    C1["Client A (PySide6)\nsrc/network/worker.py"]
    C2["Client B (PySide6)\nsrc/network/worker.py"]
    S["Central Server (Headless)\nserver/main.py (FastAPI + Socket.io)"]
    STUN["Google STUN\nstun.l.google.com:19302"]

    C1 <-- "1. Tạo phòng / Tìm trận\n& Signaling (Offer/Answer/ICE)" --> S
    C2 <-- "1. Vào phòng / Tìm trận\n& Signaling (Offer/Answer/ICE)" --> S
    C1 -. "2. P2P DataChannel (Ưu tiên)" .-> C2
    C1 -. "STUN" .- STUN
    C2 -. "STUN" .- STUN
```

---

## 2. Cấu Trúc Thư Mục Sẽ Thêm & Cập Nhật

```
chess-play/
├── server/                        # [MỚI] Central Signaling & Matchmaking Server
│   ├── __init__.py
│   ├── main.py                    # FastAPI + Socket.io ASGI app, REST healthcheck
│   └── room_manager.py            # Quản lý phòng (Room Code 6 ký tự) & Hàng đợi ghép trận
├── src/
│   ├── network/                   # [MỚI] Tầng mạng của Desktop Client
│   │   ├── __init__.py
│   │   └── worker.py              # NetworkWorker (QThread + asyncio): Socket.io + WebRTC P2P
│   ├── core/
│   │   ├── constants.py           # [CẬP NHẬT] Thêm GameMode.ONLINE
│   │   └── game_state.py          # [CẬP NHẬT] Thêm room_code, online_color, opponent_name, is_my_turn()
│   └── ui/
│       ├── board_widget.py        # [CẬP NHẬT] Hỗ trợ khóa tương tác theo phe (allowed_color)
│       ├── game_menu.py           # [CẬP NHẬT] Thêm lựa chọn 🌐 Đánh trực tuyến (Server URL, Tạo/Vào phòng, Tìm nhanh)
│       ├── info_panel.py          # [CẬP NHẬT] Hiện mã phòng, tên đối thủ, trạng thái kết nối (P2P/Relay)
│       └── main_window.py         # [CẬP NHẬT] Kết nối NetworkWorker <-> BoardWidget <-> InfoPanel
├── tests/
│   └── test_online_server.py      # [MỚI] Unit test logic tạo phòng, vào phòng, ghép trận
└── requirements.txt               # [CẬP NHẬT] Thêm fastapi, uvicorn, python-socketio, aiohttp, aiortc
```

---

## 3. Chi Tiết Giao Thức & Sự Kiện

### 3.1. Sự kiện Socket.io (Client $\leftrightarrow$ Server)
| Sự kiện | Chiều | Dữ liệu | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| `create_room` | Client $\rightarrow$ Server | `{"player_name": str}` | Tạo phòng mới, nhận mã phòng 6 ký tự |
| `join_room` | Client $\rightarrow$ Server | `{"room_code": str, "player_name": str}` | Tham gia phòng theo mã |
| `quick_match` | Client $\rightarrow$ Server | `{"player_name": str}` | Vào hàng đợi ghép trận ngẫu nhiên |
| `room_created` | Server $\rightarrow$ Client | `{"room_code": str}` | Trả về mã phòng để gửi cho đối thủ |
| `match_found` | Server $\rightarrow$ 2 Clients | `{"room_code": str, "color": "white"\|"black", "opponent": str, "is_initiator": bool}` | Đủ 2 người, bắt đầu ván đấu |
| `webrtc_signal` | Client $\leftrightarrow$ Server | `{"room_code": str, "type": "offer"\|"answer"\|"ice", "payload": dict}` | Trao đổi SDP/ICE thiết lập P2P |
| `game_move` | Client $\leftrightarrow$ Server | `{"room_code": str, "uci": str}` | Gửi nước đi (fallback nếu chưa có P2P DataChannel) |
| `game_resign` | Client $\leftrightarrow$ Server | `{"room_code": str}` | Báo đầu hàng |
| `opponent_left` | Server $\rightarrow$ Client | `{"reason": str}` | Đối thủ ngắt kết nối |

### 3.2. Gói tin qua WebRTC DataChannel (P2P trực tiếp)
```json
{"type": "move", "uci": "e2e4"}
{"type": "resign"}
```

---

## 4. Lộ Trình Triển Khai

1. **Bước 1:** Cập nhật `requirements.txt` & xây dựng `server/room_manager.py` + `server/main.py`.
2. **Bước 2:** Xây dựng `src/network/worker.py` (Socket.io client + WebRTC `aiortc` P2P với fallback tự động).
3. **Bước 3:** Cập nhật `constants.py`, `game_state.py`, `board_widget.py`, `game_menu.py`, `info_panel.py`, `main_window.py`.
4. **Bước 4:** Viết `tests/test_online_server.py` kiểm tra luồng tạo phòng, ghép trận, truyền nước đi và chạy thử 2 cửa sổ app.
