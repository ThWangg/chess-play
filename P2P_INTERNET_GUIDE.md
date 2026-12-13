# HƯỚNG DẪN CHẠY ONLINE PURE P2P GIỮA 2 IP KHÁC NHAU (QUA INTERNET)

Hỗ trợ đầy đủ 3 kịch bản:
- Windows <-> Windows
- Windows <-> Android
- Android <-> Android

---

## 1. NGUYÊN LÝ KẾT NỐI GIỮA 2 IP KHÁC NHAU

- **Signaling Server (`server/main.py`)**: Chỉ dùng để tạo phòng, ghép trận và trao đổi gói SDP Offer / Answer + ICE Candidate ban đầu. Không relay nước đi.
- **Google STUN (`stun:stun.l.google.com:19302`)**: Giúp 2 thiết bị ở 2 mạng khác nhau tự phát hiện IP public + port UDP của nhau.
- **WebRTC DataChannel (`chess-moves`)**: Truyền 100% nước đi, cầu hòa, đầu hàng, tái đấu và ping/pong trực tiếp máy-tới-máy.

---

## 2. CÁCH THIẾT LẬP ĐỂ 2 IP KHÁC NHAU KẾT NỐI ĐƯỢC

### Bước 1: Chạy Signaling Server trên 1 máy (hoặc VPS)
```powershell
cd G:\hoc_tap\python\dacs_4
py -3 -m uvicorn server.main:app --host 0.0.0.0 --port 8000
```

### Bước 2: Public cổng `8000` ra Internet (chọn 1 trong 3 cách)

#### Cách A: Cloudflare Tunnel (Khuyên dùng - miễn phí, không giới hạn thời gian)
1. Cài `cloudflared` (trên Windows: `winget install Cloudflare.cloudflared`).
2. Mở terminal thứ 2 chạy:
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
3. Copy đường link HTTPS được in ra (dạng `https://xxxx-xxxx.trycloudflare.com`).

#### Cách B: ngrok
1. Chạy:
   ```powershell
   ngrok http 8000
   ```
2. Copy đường link `https://xxxx.ngrok-free.app`.

#### Cách C: Port Forwarding trên Router / Deploy lên VPS
- Nếu deploy `server/` lên VPS (Ubuntu/Docker) có IP public `A.B.C.D`, mở TCP port `8000` (hoặc dùng Nginx SSL), URL sẽ là `http://A.B.C.D:8000`.

### Bước 3: Chạy trên 2 thiết bị ở 2 mạng khác nhau
- **Trên Windows (`py -3 main.py`):**
  1. Bấm **Đăng nhập / Đăng ký** (nếu muốn lưu Elo & Lịch sử lên Server) và nhập URL `https://...` ở trên.
  2. Bấm **Ván mới** -> chọn **Đánh trực tuyến (P2P)** -> dán URL `https://...` vào ô **Địa chỉ Server**.
  3. Chọn **Tạo phòng mới** (lấy mã 6 ký tự) hoặc **Tìm trận nhanh**.
- **Trên Android (App cài từ `client_android/`):**
  1. Mở **Ván mới** -> chọn **Trực tuyến (P2P)** -> dán cùng URL `https://...` vào ô **Địa chỉ Server**.
  2. Chọn **Vào phòng theo mã** (nhập mã 6 ký tự từ máy kia) hoặc **Tìm trận nhanh**.

### Bước 4: Xác nhận kết nối Pure P2P thành công
- Trạng thái trên cả 2 app chuyển sang **`WebRTC P2P Direct (RTT: XX ms)`**.
- Lúc này 2 thiết bị đang gửi nước đi trực tiếp giữa 2 IP Public với nhau (có thể bấm `Ctrl+C` tắt `uvicorn` để kiểm chứng 2 bên vẫn đánh tiếp bình thường).

---

## 3. LƯU Ý KHI BỊ CHẶN NAT ĐỐI XỨNG (SYMMETRIC NAT)
- Một số mạng **4G/5G di động** hoặc **Wi-Fi công ty/trường học** dùng Symmetric NAT hoặc chặn UDP ra ngoài.
- Khi đó, STUN không thể mở trực tiếp UDP giữa 2 máy -> app sẽ báo: `Kết nối P2P thất bại (do NAT đối xứng / Firewall chặn UDP)`.
- **Cách xử lý nhanh khi test 2 IP khác nhau:**
  1. Test giữa **2 mạng Wi-Fi gia đình khác nhau** (Full-cone / Restricted NAT) — hoạt động trực tiếp 100% qua Google STUN.
  2. Hoặc tắt Windows Firewall chặn Python/UDP inbound trên máy Windows nếu đang dùng mạng trường/cơ quan.
