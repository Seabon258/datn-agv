# Dashboard giám sát nội bộ AGV (Module 8)

FastAPI + SQLite (WAL) + WebSocket + Chart.js (offline) + Firebase Realtime Database (tùy chọn).
**Xe không phụ thuộc dashboard**: backend tắt, mất mạng hay Firebase lỗi thì xe vẫn chạy và vẫn an toàn.

```text
line_follow.py / command_client.py (trên Pi) ──Reporter (thread riêng, timeout 0.2 s)──► POST /api/ingest
                         ▲                                                              │
                         └──── GET /api/commands/next ◄── hàng lệnh ◄── POST /api/commands (web, cần đăng nhập)
Backend FastAPI :8000 ── SQLite (nguồn chính) ── WebSocket /ws/live ── Firebase sync (queue + retry, tắt được)
```

## 1. Cài đặt
```bash
cd ~/agv_dashboard            # trên Pi (trên laptop: thư mục dashboard/)
sh scripts/setup.sh           # tạo .venv, cài thư viện, tạo .env (token/secret ngẫu nhiên) và ~/.agv_ingest_token
.venv/bin/python scripts/create_admin.py admin            # tài khoản đầu tiên (role admin)
.venv/bin/python scripts/create_admin.py vanhanh --role operator
```
Chart.js 4.4.7 đã có sẵn trong `app/static/vendor/`, nên dashboard chạy được khi **không có Internet**.

## 2. Chạy
| Cách | Lệnh |
|---|---|
| Thử bằng **giả lập** (không cần xe) | `sh scripts/run_dev.sh`, rồi mở http://127.0.0.1:8000 |
| Backend thật | `.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| Tự chạy khi Pi bật (**không cần sudo**) | `mkdir -p ~/.config/systemd/user && cp deploy/user/*.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now agv-dashboard agv-commands` |
| Tự chạy, bản hệ thống (cần sudo) | `sudo cp deploy/agv-*.service /etc/systemd/system/ && sudo systemctl enable --now agv-dashboard agv-commands` |

- Truy cập từ laptop hoặc điện thoại cùng mạng: `http://<ip-pi>:8000` (Pi hiện là `http://192.168.29.51:8000`). Tài liệu API (Swagger): `/docs`.
- Phía xe: `pi/config.yaml`, mục `dashboard:` (`enabled: true`, `url`, `token_file`). `line_follow.py` tự gửi dữ liệu, `command_client.py` nhận lệnh.
- Dịch vụ user chỉ tự chạy khi user `nhom6` đã đăng nhập (Pi tự đăng nhập desktop là đủ). Muốn chạy cả khi chưa đăng nhập thì cần `sudo loginctl enable-linger nhom6`.

## 3. Các trang
**Tổng quan** (màu: xanh = bình thường, vàng = cảnh báo, đỏ = lỗi/E-STOP, xám = **MẤT KẾT NỐI** khi không có dữ liệu mới quá 2 s) · **Sa bàn** (sơ đồ SVG theo `layout.yaml`) · **Realtime** (60 s: lệch line, vận tốc, rpm 4 bánh, vật cản, nhiệt CPU, FPS) · **Đơn hàng** (lọc, timeline, ảnh thùng) · **Sự kiện** (lọc mức độ, thông báo bật lên) · **Điều khiển** (cần đăng nhập, có hộp xác nhận) · **Đánh giá** (nhập sai số dừng, bảng C1–C10, xuất CSV/PNG vào `report_assets/`) · **Cài đặt** (Firebase, hệ thống, mật khẩu, tài khoản).

> Nút DỪNG trên web **không thay thế** E-STOP phần cứng. Lệnh từ web chỉ là yêu cầu: xe tự kiểm tra an toàn và có thể từ chối.

## 4. Firebase Realtime Database (cam kết C6)
1. Vào https://console.firebase.google.com, tạo project (ví dụ `agv-datn`).
2. **Build → Realtime Database → Create database**, chọn vùng *asia-southeast1*, chế độ **locked mode**.
3. Tab **Rules**: dán nội dung `firebase/database.rules.json`, bấm **Publish**.
4. **Project settings → Service accounts → Generate new private key**. Lưu file thành `secrets/firebase-key.json` (thư mục này đã nằm trong `.gitignore`, **không đưa lên git**), rồi `chmod 600`.
5. Sửa `.env`: `FIREBASE_ENABLED=true`, `FIREBASE_DB_URL=https://<project>-default-rtdb.asia-southeast1.firebasedatabase.app`.
6. Khởi động lại backend. Trang **Cài đặt** sẽ hiện trạng thái đồng bộ (đã gửi / lỗi / hàng đợi).

Dữ liệu đẩy lên: `/agv/<robot>/status` (1 Hz), `/agv/<robot>/health` (0,2 Hz), `/orders/<id>`, `/events/<yyyymmdd>/` (chỉ WARNING trở lên và sự kiện nhiệm vụ). Telemetry dày **không** đẩy lên, để tiết kiệm quota. Lệnh từ xa ghi vào `/commands/<robot>/`: backend đọc rồi đưa vào hàng lệnh nội bộ, xe vẫn tự kiểm tra an toàn.

## 5. Kiểm thử
```bash
.venv/bin/python -m pytest -q tests           # ingest đúng/sai, lọc thời gian, quyền lệnh, WebSocket, metrics, Firebase lỗi
python3 pi/reporter.py http://127.0.0.1:8999 x # backend tắt: Reporter không chặn, không crash
```

## 6. Số liệu đánh giá (C10)
Tính từ dữ liệu thật, **không bịa số**: chưa có dữ liệu thì hiện "chưa đo". Mục tiêu từng tiêu chí điền trong `targets.yaml`. Độ trễ dừng khi gặp vật được xe tự đo (từ lúc phát hiện tới lúc encoder 4 bánh về 0). Sai số dừng nhập tay ở trang Đánh giá.

## 7. Giới hạn hiện tại (xe thật)
Xe chưa có camera đọc QR, cảm biến siêu âm, YOLO: các trường này hiện "chưa đo"/"không lắp". Lệnh START "tự đọc QR" bị xe từ chối. LIFT_HOME bị từ chối cho tới khi lắp công tắc đáy. Mạch đo điện áp pin đang lỗi nên pin hiện "chưa đo".
