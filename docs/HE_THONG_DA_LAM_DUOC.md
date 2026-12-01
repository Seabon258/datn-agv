# AGV xe nâng bám line — Những gì hệ thống đã làm được

> Cập nhật: 27/11/2026 · Hạn nộp bản mô tả: 01/12/2026 · Hạn đồ án: 20/12/2026
> Mọi con số trong tài liệu lấy từ log / lần thử thật hoặc mô phỏng (ghi rõ nguồn). Mục nào chưa đo ghi **"chưa đo"**.

Mỗi chức năng được đánh dấu theo mức độ kiểm chứng:

| Ký hiệu | Ý nghĩa |
|---|---|
| ✅ | Đã chạy trên xe thật |
| 🧪 | Đã có code + kiểm tra bằng mô phỏng / unit test, **chưa xác nhận đầy đủ trên xe thật** |
| ⏳ | Đang làm / kế hoạch |

---

## 1. Tổng quan

Xe tự hành (AGV) 4 bánh mecanum chở và nâng hàng trong kho: **bám line** trên sàn bằng camera, **phát hiện và né vật cản** bằng LiDAR + camera, **dừng tại trạm** theo mã ArUco, **nâng / hạ hàng** bằng vít me, ghi toàn bộ chuyến chạy vào cơ sở dữ liệu và hiển thị trên web.

Kiến trúc 2 tầng:

```
 Raspberry Pi 4 (Python)                                    STM32F411 Black Pill (C, HAL)
 ┌──────────────────────────────────────┐   UART 460800    ┌────────────────────────────────┐
 │ main.py  (Main Controller, trạng thái)│   khung nhị phân │ PID tốc độ 4 bánh 100 Hz       │
 │ line_follow.py (bám line, né vật,     │◄──── CRC16 ────► │ giữ hướng bằng gyro            │
 │   trạm, nâng/hạ tại trạm)             │  lệnh 20 Hz      │ phát xung stepper nâng hạ      │
 │ line_vision / memory_nav / obstacle / │  telemetry 50 Hz │ đọc encoder, MPU6050, pin      │
 │ cam_obstacle / markers / route_map    │                  │ tự dừng khi mất UART 300 ms     │
 │ lift.py, db.py, reporter.py           │                  │ watchdog IWDG 500 ms            │
 └──────────────────────────────────────┘                   └────────────────────────────────┘
   Camera USB (line)   LiDAR Camsense (vật cản)              4 × DC JGB37 + DRV8871, TMC2209 + vít me
```

Pi **không điều khiển GPIO/PWM động cơ trực tiếp**: mọi lệnh đi qua một cổng UART duy nhất, STM32 lo phần thời gian thực.

---

## 2. Phần cứng

| Khối | Linh kiện |
|---|---|
| Vi điều khiển | STM32F411 (Black Pill), PCB tự thiết kế (`docs/mach1.pdf`) |
| Máy tính nhúng | Raspberry Pi 4, Debian 13, Python 3.13 |
| Truyền động | 4 động cơ DC JGB37 có encoder Hall (≈3960 xung/vòng bánh), 4 driver DRV8871, bánh mecanum Ø80 mm |
| Nâng hạ | Động cơ bước + driver TMC2209 (1/8 vi bước, 1600 bước/vòng), vít me |
| Cảm biến | Camera USB (bám line, 320×240 @ 30 fps cấu hình), LiDAR Camsense 360°, IMU MPU6050 (±2 g, ±500 °/s) |
| Camera phụ | Raspberry Pi Camera Module 3 (imx708) — **đã nhận trên Pi, chưa tích hợp** |
| Nguồn | Ắc quy 12 V |
| Kích thước | Vùng làm việc 34 cm ngang × 45 cm dài |

---

## 3. Chức năng đã làm được

### 3.1 Firmware STM32 ✅
- PID tốc độ từng bánh 100 Hz (feed-forward + bù ma sát tĩnh + giới hạn gia tốc 2500 xung/s²).
- Lệnh chuyển động cả thân xe mecanum (vx, vy, wz) — STM32 tự chia 4 bánh; **giữ hướng bằng gyro** khi đi thẳng.
- Phát xung stepper nâng hạ theo số bước, có ID lệnh chống lặp.
- Telemetry 50 Hz: encoder, tốc độ bánh, IMU thô, góc hướng, vị trí lift, cờ trạng thái.
- Giao thức nhị phân có CRC16 (`docs/UART_PROTOCOL.md`).
- **An toàn:** không nhận lệnh hợp lệ trong 300 ms → dừng động cơ; watchdog độc lập 500 ms.

### 3.2 Bám line bằng camera ✅
- Nhận diện line đen / xanh bằng OpenCV (HSV / Otsu, không cần huấn luyện mô hình).
- **Hiệu chuẩn mặt sàn** (`ground_calib.json`): đổi pixel → mm thật (sai số ~2 mm) để có độ lệch / góc thật, không méo phối cảnh.
- Điều khiển PD + **điều tốc thích nghi**: đoạn thẳng chạy nhanh (tối đa 4000 xung/s ≈ 25 cm/s), lệch/cong thì chậm dần, hãm mượt theo quãng còn lại khi tới góc / cuối line.
- **Góc cua 90°**: phát hiện ngã rẽ (chữ L/T, thanh ngang), chạy thêm tới tâm góc theo encoder, xoay tại chỗ, rồi **căn ngang** (mecanum trượt về tâm line).
- **Line đứt / bị che**: bám theo đường đã nhớ rồi bắt lại line.
- Hết line: nhìn quanh ±150° tìm line, bỏ đoạn line đã đi phía sau.
- Tự ghi video mỗi chuyến (có vẽ line, trạng thái) và chuyển sang MP4.

Ghi nhận lần chạy 27/11/2026 (chuyến 77, sau khi đổi kết cấu nâng): camera 19–21 fps khi chạy kèm LiDAR + ghi video; rẽ trái xoay 74° trong 3,0 s; căn ngang xong còn lệch 14 mm.

### 3.3 Bộ nhớ đường đi (odometry + IMU) ✅
- Odometry từ encoder 4 bánh + góc gyro, nội suy đúng thời điểm chụp ảnh.
- Lưu đường line đã thấy dưới dạng polyline 2 cm; hiệu chỉnh trôi khi lại thấy line; nối qua đoạn line đứt.
- Bám đường đã nhớ bằng **pure pursuit** khi tạm mất line.
- Ghi `logs/pose_N.csv`, `logs/mem_N.png` (hình quỹ đạo + bộ nhớ) cho báo cáo.
- Lưu / nạp lại tuyến (Teach & Repeat) `--route <tên>`. 🧪

### 3.4 Phát hiện và né vật cản ✅
- LiDAR 360°, đã đo góc lắp / vị trí, loại phần thân xe bằng mặt nạ; vùng **SLOW** 80 cm (giảm tốc dần theo khoảng cách) và **STOP** 30 cm tính từ mũi xe; vật phải thấy 2 vòng quét liên tiếp mới dừng.
- Camera phát hiện vật cản bổ sung (vật đen / thấp mà LiDAR khó thấy); cảnh báo nặng hơn thắng.
- **Né theo quỹ đạo cong** (chéo hướng ~10h30) rồi **nhập lại line và chạy tiếp hết line**: thử nhiều độ cong, kiểm tra quét an toàn, nhập lại sớm khi camera thấy line sau vật. Vật > 70 cm bề ngang coi là tường → không né.
- Vật xuất hiện đột ngột sát xe → dừng / trượt ngang rồi né. Vật không né được → tiến chậm tới vùng dừng và **dừng chờ**.
- Đã chạy thật: né chai và hộp to (chuyến 71), góc cua sát tường, line đứt. Lần 27/11: vật sát góc cua gắt → xe dừng an toàn cách vật 276 mm.

### 3.5 Nhiệm vụ vận chuyển theo trạm 🧪
- Bản đồ trạm `station_map.yaml`: HOME, PICKUP (nâng hàng), ZONE_A–D (hạ hàng, ứng với loại hàng 1–4), mã báo trước trạm, mã tốc độ, mã rẽ / ngã rẽ, luật khu vực (cấm né, dừng chờ…). Tự kiểm tra lỗi bản đồ trước khi chạy.
- Lập lộ trình theo loại hàng: `run --cargo 2 --return-home` → PICKUP → ZONE_B → HOME.
- Đọc ArUco (DICT_4X4_50) xác nhận 3 khung liên tiếp ✅; dừng tại trạm, **khóa bánh trong lúc nâng/hạ**, khi chở hàng tự giảm tốc (×0,6) và không né vật.

### 3.6 Nâng / hạ hàng ✅
- Nâng theo thời gian / số bước: mặc định 5 s × 800 bước/s = 4000 bước; giới hạn hiện tại 8000 bước.
- Thử bền: nâng/hạ 5 s liên tục 5 và 10 phút (54 và 58 lần), 27/11 thêm 22 chu kỳ trong 247 s — mọi lần đủ bước, không quá tải.
- 27/11 với **cơ cấu nâng mới**: nâng/hạ 5 s và 10 s (8000 bước) qua `main.py` — đủ bước, về đúng đáy.
- Chở 15 kg trên thân xe vẫn chạy cùng tốc độ ✅; **chưa nâng nổi 15 kg** bằng cơ cấu cũ (cơ cấu mới: chưa đo tải).

### 3.7 Chương trình chính `main.py` (Main Controller) ✅
Một file duy nhất để vận hành xe:

```
python3 main.py                                   # chế độ tương tác (help, run, lift, stop, reset, status)
python3 main.py run                               # bám line tới hết line
python3 main.py run ZONE_C --return-home          # nhiệm vụ theo trạm
python3 main.py "lift up; run ZONE_C; lift down"  # chuỗi lệnh, lỗi ở bước nào dừng ở bước đó
```

- Máy trạng thái: **IDLE → FOLLOW_LINE → LIFTING / LOWERING → IDLE**, mọi trạng thái → **STOP** (chốt, phải `reset`).
- Chống xung đột tài nguyên: chỉ 1 kết nối UART STM32 (khóa file `.stm32.lock` — chương trình thứ hai bị từ chối), camera / LiDAR chỉ mở trong chuyến.
- Nâng hạ an toàn: chỉ khi 4 bánh đứng yên; không vượt độ cao tối đa, không hạ dưới đáy; độ cao càng lưu `lift_state.json`.

### 3.8 An toàn ✅
| Tình huống | Phản ứng |
|---|---|
| Lệnh `stop`, file `~/agv/STOP`, Ctrl+C, SIGTERM, nút dừng trên web | Dừng bánh + stepper, chốt trạng thái STOP |
| Mất telemetry STM32 > 0,5 s | STOP |
| Pi treo / chương trình chết | STM32 tự dừng sau 300 ms không có lệnh |
| STM32 treo | Watchdog reset 500 ms |
| LiDAR mất dữ liệu > 0,5 s | Coi như có vật cản → dừng |
| Lỗi phần mềm bất kỳ | Dừng xe, ghi sự kiện, chương trình vẫn sống |
| Đang nâng / hạ | Khóa chuyển động bánh |

### 3.9 Dữ liệu và giám sát
- SQLite: chuyến chạy, sự kiện, telemetry ~2 lần/s, nhật ký nâng hạ, pin, thống kê. ✅
- Web cũ (Flask, cổng 8080, có trên Pi): trạng thái, ảnh camera, lịch sử chuyến, video, lift. ✅
- **Dashboard Module 8** (FastAPI + WebSocket, 8 trang: tổng quan, sa bàn, realtime 6 biểu đồ, đơn hàng, sự kiện, điều khiển có xác nhận, đánh giá C1–C10, cài đặt; đăng nhập phân quyền admin/operator). 🧪 Đã chạy trên laptop với dữ liệu giả lập; **chưa cài lên Pi**. Lệnh từ web là *yêu cầu* — xe tự từ chối khi không an toàn (đã thử: từ chối đúng trong ~0,2–0,3 s).
- Đồng bộ Firebase: có code, **đang tắt** (chưa có khóa).

### 3.10 Mô phỏng và kiểm thử 🧪
- `sim_world.py`: chạy **nguyên** chương trình bám line với camera / LiDAR / STM32 giả — 12 kịch bản (vật trên đoạn thẳng, vật đột ngột, vật trước đoạn cong, góc cua, line đứt, lóa, góc sát tường…).
- Unit test: **30 test** phần mềm xe (bộ nhớ đường, Main Controller, nâng hạ) + **10 test** dashboard — đều đạt.

---

## 4. Số liệu đã đo (chỉ số liệu thật)

| Đại lượng | Giá trị | Nguồn |
|---|---|---|
| Tốc độ bám line tối đa (cấu hình) | 4000 xung/s ≈ 25 cm/s | `config.yaml` |
| FPS camera khi chạy đầy đủ | 19–21 fps | chuyến 77 (27/11) |
| Sai số hiệu chuẩn mặt sàn | ~2 mm | `ground_calib` |
| Lệch còn lại sau căn ngang ở góc | 14 mm | chuyến 77 |
| Khoảng dừng trước vật (ngưỡng 300 mm) | 276 mm | chuyến 77 |
| Thời gian từ chối lệnh web không an toàn | ~0,2–0,3 s | thử dashboard |
| Nâng hạ liên tục | 54 / 58 / 22 chu kỳ, đủ bước | `lift_endurance.py` |
| Nhiễu IMU khi đứng yên | gia tốc ~3–4 mg, gyro ~0,05 °/s (độ lệch chuẩn) | `imu_lift.py` (27/11) |
| Tải chở trên thân | 15 kg, tốc độ không đổi | thử thật |
| Sai số bám line (C1), sai số dừng trạm (C2), độ trễ dừng vật cản (C3), CPU, pin… | **chưa đo** | — |

---

## 5. Hạn chế hiện tại

- Vật nằm ngay góc cua gắt → xe **dừng an toàn**, chưa né.
- Nâng theo thời gian, **chưa có công tắc hành trình / homing**; bước vít me chưa chốt → chưa quy đổi chính xác ra mm; chưa nâng được 15 kg (cơ cấu cũ).
- Mạch đo pin đang lỗi → điện áp pin hiển thị "chưa đo".
- Đọc QR trên kiện hàng chưa tích hợp (dùng loại hàng nhập tay / từ web).
- Camera Module 3 chưa dùng cho bám line.
- LiDAR đôi khi không có dữ liệu ở lần mở đầu (tự mở lại cổng được).
- Cần kiểm tra lại vùng mù LiDAR sau khi đổi kết cấu nâng (27/11 thấy vật ở hướng 12h30 cách ~28–55 cm).

---

## 6. Kế hoạch tới 20/12/2026 ⏳

Theo `docs/feature_fusion_experiments.md`:
1. **Sensor fusion thích nghi**: độ tin cậy camera `c`, bộ lọc Kalman ước lượng độ lệch / góc so với line (dự đoán bằng odometry + IMU, cập nhật bằng camera với nhiễu đo tỉ lệ nghịch `c`, cổng Mahalanobis), điều tốc theo `c` và độ bất định, tái bắt line có kiểm chứng; lớp an toàn luôn thắng.
2. So sánh 3 phương pháp: M1 PID thô · M2 luật hiện tại · M3 fusion.
3. Hạ tầng thí nghiệm: ghi log, chạy lại offline, gán nhãn ground truth, phân tích (bảng + biểu đồ).
4. Thí nghiệm TN1–TN6 (nhận diện line, vật cản, so sánh phương pháp, suy giảm cảm biến, vận hành kho, chạy liên tục 1 giờ).
5. Cài dashboard lên Pi; công tắc hành trình + homing lift.
