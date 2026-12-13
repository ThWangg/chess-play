# PLAN: KẾT NỐI ONLINE LAPTOP (PYTHON) <-> ĐIỆN THOẠI (ANDROID)

## 1. HIỆN TRẠNG & MỤC TIÊU
- **Đã có:** `server/main.py` (FastAPI + Socket.io Signaling + Matchmaking) và `src/network/worker.py` (Windows Python client dùng `python-socketio` + `aiortc`).
- **Cần làm:** Xây dựng `client_android/` (Android Studio, Kotlin, Jetpack Compose) nói chung giao thức với `server/main.py` để Laptop (Python) và Điện thoại (Android) ghép trận và đánh cờ trực tiếp.

---

## 2. GIAO THỨC BẮT BUỘC PHẢI KHỚP VỚI `server/main.py`

### A. Socket.io Events (Client -> Server)
| Event | Payload JSON | Ý nghĩa |
|---|---|---|
| `create_room` | `{"player_name": "..."}` | Tạo phòng mới |
| `join_room` | `{"room_code": "ABC123", "player_name": "..."}` | Vào phòng theo mã |
| `quick_match` | `{"player_name": "..."}` | Tìm trận ngẫu nhiên |
| `webrtc_signal` | `{"room_code": "...", ...}` | Trao đổi SDP Offer/Answer & ICE Candidate |

### B. Socket.io Events (Server -> Client)
- `room_created`: `{"room_code": "..."}`
- `queue_waiting`: `{"message": "..."}`
- `room_error`: `{"message": "..."}`
- `match_found`: `{"room_code": "...", "color": "white"|"black", "opponent": "...", "is_initiator": true|false}`
- `webrtc_signal`, `opponent_left`

### C. WebRTC DataChannel (100% Pure P2P trực tiếp — KHÔNG qua Server)
- STUN: `stun:stun.l.google.com:19302`
- Payload qua DataChannel (JSON string):
  - Nước đi: `{"type": "move", "uci": "e2e4"}`
  - Đầu hàng: `{"type": "resign"}`
- **Nguyên tắc P2P thuần:** Server chỉ làm Signaling ban đầu; 100% nước đi và đầu hàng đi trực tiếp máy-tới-máy qua DataChannel (không có relay qua Socket.io).

---

## 3. LỘ TRÌNH TRIỂN KHAI `client_android/` (4 BƯỚC)

### Bước 1: Khởi tạo Project & Dependencies (Android Studio)
- Tạo project Kotlin + Jetpack Compose trong `client_android/`.
- Thêm thư viện vào `app/build.gradle.kts`:
  - `io.socket:socket.io-client:2.1.0` (kết nối `server/main.py`)
  - `io.getstream:stream-webrtc-android:1.2.2` (hoặc `org.webrtc:google-webrtc` cho P2P)
  - `com.github.bhlangonijr:chesslib:1.3.3` (hoặc engine luật FIDE Kotlin)
- Cấp quyền `INTERNET`, `ACCESS_NETWORK_STATE` trong `AndroidManifest.xml` và bật `android:usesCleartextTraffic="true"` (để kết nối `http://<IP_LAN>:8000`).

### Bước 2: Màn hình Menu Online & Bàn cờ Compose
- **OnlineMenuScreen:** Nhập `Server URL` (mặc định `http://192.168.1.x:8000`), `Tên người chơi`, nút **Tạo phòng**, **Vào phòng (Room Code)**, **Tìm trận nhanh**.
- **BoardScreen (Jetpack Compose):**
  - Vẽ bàn cờ 8x8, hiển thị quân cờ (SVG/VectorDrawable).
  - Chạm hoặc kéo-thả để đi quân; chỉ cho phép đi khi tới lượt của `myColor`.
  - Popup chọn quân phong cấp (Q, R, B, N), nút Đầu hàng.

### Bước 3: Network Manager (`Socket.io` + `WebRTC` + Fallback)
- Viết `ChessNetworkManager.kt` (dùng Kotlin Coroutines / StateFlow):
  1. Kết nối `IO.socket(serverUrl)` -> emit `create_room` / `join_room` / `quick_match`.
  2. Nhận `match_found`:
     - Nếu `is_initiator == true`: tạo `PeerConnection`, mở `DataChannel("chess")`, tạo `Offer` gửi qua `webrtc_signal`.
     - Nếu `is_initiator == false`: nhận `Offer`, tạo `Answer` gửi qua `webrtc_signal`, lắng nghe `onDataChannel`.
  3. Hàm `sendMove(uci)`: gửi 100% qua `DataChannel` (nếu chưa `OPEN` thì báo lỗi kết nối P2P).

### Bước 4: Chạy thử & Kiểm thử chéo (Laptop <-> Điện thoại)
1. **Trên Laptop:**
   - Mở port `8000` trên Windows Firewall.
   - Chạy server: `py -3 -m uvicorn server.main:app --host 0.0.0.0 --port 8000`
   - Xem IP LAN của Laptop (`ipconfig`, ví dụ `192.168.1.10`).
   - Chạy app Python: `py -3 main.py`, vào Chơi Online với URL `http://127.0.0.1:8000`.
2. **Trên Điện thoại Android (cùng Wi-Fi với Laptop):**
   - Cài app từ Android Studio.
   - Nhập Server URL: `http://192.168.1.10:8000`.
   - Một bên bấm **Tạo phòng** (hoặc **Tìm trận**), bên kia **Nhập mã phòng** (hoặc **Tìm trận**) -> Đánh trực tiếp.
3. **Nếu khác mạng (4G vs Wi-Fi):**
   - Dùng `ngrok http 8000` (hoặc Cloudflare Tunnel) trên Laptop để lấy URL `https://...`, nhập URL đó vào cả Laptop và Điện thoại.
