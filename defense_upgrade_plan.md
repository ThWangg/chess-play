# Kế Hoạch Nâng Cấp Đồ Án Trước Khi Bảo Vệ (ĐACS 4)

Dựa trên đối chiếu giữa **mã nguồn hiện tại** và **đề cương gốc (`plan.md`)**, phần Game đa nền tảng (Windows PySide6 + Android Kotlin + Pure WebRTC P2P + Auth/Elo) đã đạt ~95%. Để đủ điều kiện **bảo vệ điểm tối đa** và không bị sự cố mạng khi demo trước hội đồng, cần bổ sung **4 hạng mục** theo thứ tự ưu tiên sau:

---

## Ưu Tiên 1 (Bắt Buộc Khi Demo): Dự Phòng Mạng P2P Tại Phòng Bảo Vệ
**Vấn đề:** Wi-Fi trường học / 4G CGNAT thường chặn UDP khiến Pure WebRTC P2P (chỉ có STUN) báo lỗi `FAILED before first connect`.

- **Giải pháp:**
  1. **Thêm TURN Server miễn phí (Metered / OpenRelay)** vào `STUN_SERVERS` ở `src/network/worker.py` và `STUN_URLS` ở `PureP2PManager.kt`.
  2. **Thêm Auto-Fallback qua Socket.io Relay:** Nếu WebRTC ICE `failed` sau 5 giây, tự động chuyển sang gửi nước đi qua Socket.io (`game_move`) trên Server để **không bao giờ bị chết demo** trước mặt giảng viên.

---

## Ưu Tiên 2 (Điểm Nhấn Đồ Án): Phân Hệ AI Anti-Cheat (`ai_anti_cheat/`)
**Vấn đề:** Đề cương yêu cầu có mô hình Machine Learning phát hiện gian lận sau trận đấu, hiện thư mục `ai_anti_cheat/` chưa có.

- **Cấu trúc cần tạo:**
  - `ai_anti_cheat/feature_extractor.py`: Trích xuất 4 nhóm đặc trưng bằng Stockfish (depth 12–14):
    1. Engine Agreement Rate (Top-1, Top-2, Top-3)
    2. Centipawn Loss (ACPL & CPL Variance)
    3. Move Time Variance (độ lệch chuẩn thời gian đi quân)
    4. Blunder Rate in Tactical Crisis
  - `ai_anti_cheat/train_model.py`: Huấn luyện XGBoost / Random Forest (ưu tiên **Precision** để tránh kết tội nhầm, kèm F1, ROC-AUC, PR-AUC).
  - `ai_anti_cheat/scanner.py`: Background worker chấm điểm sau mỗi trận & cập nhật `is_cheat_flagged`.

---

## Ưu Tiên 3: Data Warehouse & ETL Pipeline (`dwh_etl/`)
- `dwh_etl/schema.sql`: Star Schema PostgreSQL (`fact_games`, `fact_moves` Partitioned, `dim_players`, `dim_openings`, `dim_time`).
- `dwh_etl/etl_lichess.py`: Streaming PGN parser (`python-chess.pgn`) + multiprocessing + bulk insert (50.000 ván Lichess).
- `dwh_etl/olap_queries.py`: Các truy vấn phân tích khai cuộc, phân bố Elo, tỷ lệ gian lận.

---

## Ưu Tiên 4: Tab Quản Trị Viên (`Admin View`) & Lưu Trữ Offline
1. **Admin View tích hợp ngay trên Windows App (`src/ui/admin_view.py`):**
   - Hiển thị cho tài khoản Admin (`role == "admin"`).
   - Xem tổng quan user/trận đấu, danh sách **ván đấu bị gắn cờ gian lận (`is_cheat_flagged = 1`)** kèm ACPL/Engine Match, và thống kê OLAP.
2. **Lưu lịch sử Offline:** Lưu ván đấu PvE vào SQLite local (`local_history.db`) để xem lại khi không có mạng.
