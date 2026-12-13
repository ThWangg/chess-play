# PLAN: TINH GỌN 3 CHẾ ĐỘ CHƠI & ẨN SERVER URL (CHUẨN CHESS.COM)

## 1. MỤC TIÊU
- Xóa bỏ hoàn toàn chế độ **Thế cờ tàn (Endgame)**.
- Chuẩn hóa hệ thống về đúng **3 chế độ chơi** rõ ràng (cả **Windows** và **Android**):
  1. **Người vs Người (Tìm trận tự động / Rank Online P2P)**
  2. **Người vs Máy (PvE)**
  3. **Tự tạo bàn đấu (Phòng riêng bạn bè - P2P)**
- **Ẩn hoàn toàn Link Server** khỏi giao diện người dùng (trải nghiệm mở app lên là đăng nhập/chơi ngay như Chess.com).

---

## 2. CHI TIẾT THAY ĐỔI TỪNG PHẦN

### A. Xóa chế độ Thế cờ tàn (Endgame)
- **Windows (`src/` & `tests/`):**
  - Xóa `src/core/puzzles.py` và `tests/test_puzzles.py`.
  - Xóa `EndgameLevel` và `GameMode.ENDGAME` khỏi `src/core/constants.py` và `src/core/game_state.py`.
  - Xóa nút `Gợi ý`, `Bài tiếp` và các hàm `_load_current_puzzle`, `_handle_endgame_move`, `_play_endgame_defender`, `_on_endgame_hint`, `_next_endgame_puzzle` trong `src/ui/info_panel.py`, `src/ui/main_window.py`, `src/ui/board_widget.py` (`show_hint`).
- **Android (`client_android/`):**
  - Xóa `EndgamePuzzles.kt`.
  - Xóa `GameMode.ENDGAME`, `EndgameLevel`, nút `Gợi ý` / `Bài tiếp` trong `Constants.kt`, `ChessViewModel.kt`, `ChessScreen.kt`, `GameMenuDialog.kt`.

### B. Chuẩn hóa đúng 3 chế độ chơi
1. **Người vs Người (Tìm trận / Đánh Rank Online Pure P2P):**
   - Người chơi chọn chế độ **Người vs Người** -> chọn Thời gian (`10 phút`, `5 phút`, `3 phút`, `Không giới hạn`) -> bấm **Bắt đầu**.
   - Tự động gọi `quick_match` trên Signaling Server (dùng tên tài khoản đang đăng nhập, hoặc `Player` nếu là Khách) -> tự ghép cặp với người đang tìm trận khác và mở kênh WebRTC P2P (không cần nhập mã phòng).
2. **Người vs Máy (PvE):**
   - Cho phép chọn **Cấp độ AI** (5 mức: Mới bắt đầu, Dễ, Trung bình, Khó, Chuyên gia), **Cầm quân** (Trắng / Đen), **Thời gian** -> vào đánh ngay với AI local.
3. **Tự tạo bàn đấu (Chơi với bạn bè - Pure P2P):**
   - Cho phép chọn:
     - **Tạo phòng mới:** Sinh mã phòng 6 ký tự (có nút copy mã) để gửi cho bạn bè.
     - **Vào phòng bằng mã:** Nhập mã 6 ký tự của bạn bè để vào bàn.
   - Khi đủ 2 người -> tự mở kênh WebRTC DataChannel Pure P2P để đánh.

### C. Ẩn hoàn toàn Link Server (Giống Chess.com)
- **Cách hoạt động:**
  - Server URL được cấu hình ngầm trong code (`DEFAULT_SERVER_URL = "https://remarry-errand-verbose.ngrok-free.dev"` ở `src/core/constants.py` và `ServerConfig.DEFAULT_URL` ở `Constants.kt`).
  - Xóa toàn bộ ô input **`Địa chỉ Server (Signaling)`** khỏi:
    - `GameMenuDialog` (Windows & Android)
    - `AuthDialog` (Windows & Android)
  - Ẩn/bỏ tab `Kết nối 2 IP` khỏi thanh điều hướng chính để giao diện chỉ còn: **`Chơi cờ`**, **`Chọn chế độ`**, **`Hồ sơ & Lịch sử`**, **`Tài khoản`**.
- **Lưu ý để link ẩn không bao giờ chết:**
  - Dùng static domain của ngrok (`ngrok http 8000 --domain=remarry-errand-verbose.ngrok-free.dev`) khi chạy trên máy cá nhân, hoặc sau này deploy `server/` lên 1 VPS / Render / Railway rồi thay đúng 1 dòng `DEFAULT_SERVER_URL`.

---

## 3. KIỂM THỬ SAU KHI SỬA
- Chạy `py -3 -m pytest -q` (đảm bảo tất cả unit test RoomManager, Auth/Elo SQLite, Pure P2P `aiortc` loopback pass).
- Mở 2–3 client Windows (`py -3 main.py`) kiểm tra:
  - Không còn chỗ nào hiện link server hay Thế cờ tàn.
  - Chế độ **Người vs Người** bấm vào là tự tìm trận ghép đôi ngay.
  - Chế độ **Người vs Máy** chọn độ khó + màu quân bình thường.
  - Chế độ **Tự tạo bàn đấu** tạo/nhập mã phòng vào đánh P2P.
