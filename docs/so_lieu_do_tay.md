# Số liệu đo tay (chạy thật)

Ghi ngay sau mỗi lần đo. Nguồn cho báo cáo Chương 4. Không ghi số không đo.

## Encoder – chạy thẳng theo encoder + giữ hướng gyro (`main.py "tien N"`, 600 xung/s, không bám line)

| Ngày | Lệnh | Encoder báo | Thước đo | Lệch ngang cuối so với line | Ghi chú |
|---|---|---|---|---|---|
| 03/12/2026 | 50 cm | 49,7 cm | chưa đo | chưa đo | |
| 03/12/2026 | 100 cm | 99,8 cm | 100 cm | chưa đo | sai số encoder 0,2 % |

## Bám line – đo tâm xe so với tâm line (thước) và so với camera (`lateral_error_cm`)

| Ngày | Chuyến | Phương pháp | Quãng đi | Thước: tâm xe so với line | Camera ước lượng | Ghi chú |
|---|---|---|---|---|---|---|
| 03/12/2026 | 117 | M2, `--max-dist-m 1.0` | 0,924 m (DB, D 80 mm) ≈ 0,94 m (D 81,7) | lệch trái 1,0 cm (xe đứng yên ở cuối) | lệch trái ≈ 1,2 cm (khung cuối 1,08–1,22) | đoạn thẳng; dừng do vật chắn ngang 64 cm phía trước, TIMEOUT 40 s; n = 1 |
| 03/12/2026 | 118 | M2, `--max-dist-m 1.0` | 1,001 m (encoder, D 81,7) | lệch phải 2 cm | lệch phải ≈ 11,5 cm (mẫu cuối 0,04 s trước khi dừng; gần như không đổi trong 1,5 s dù lệnh trượt trái ~6 cm/s) | đi qua góc cua TRÁI (xoay 95°, 5,3 s), dừng GIỮA lúc căn ngang → KHÔNG tính C1; quan sát: camera đo lệch sai ~9 cm ngay sau góc cua |
| 03/12/2026 | 119 | M2, `--max-dist-m 1.0` | 1,000 m (encoder) | lệch 0,2 cm (chiều chưa ghi) | lệch phải ≈ 2,1 cm (mẫu cuối, đang giảm dần −13,8 → −2,1 khi căn ngang) | lại qua góc cua TRÁI (xoay 102°, 5,7 s) ~0,4–0,6 m sau xuất phát; 1 lần dừng chờ vật ở 11 giờ 143 mm; dừng giữa lúc căn ngang → KHÔNG tính C1 |
| 03/12/2026 | 120 | M2, `--max-dist-m 1.0` | 1,004 m (encoder) | lệch TRÁI 2 cm | lệch phải ≈ 1,2 cm (mẫu cuối; đổi nhanh −7,0 → −1,2 trong ~0,2 s, xe đang tiến ~10 cm/s và quay phải) | qua góc cua TRÁI (xoay 106°, 5,7 s), đã căn ngang xong và FOLLOW_LINE lại trước khi dừng; ngược chiều có thể do xe cắt qua line sau mẫu cuối (chưa chứng minh) |

Tóm tắt 03/12: tại điểm dừng, tâm xe lệch line ≤ 2 cm cả 4 lần (117–120) theo thước. Mới đo TẠI ĐIỂM DỪNG, chưa đo dọc đường đi (cần bút lông / nhãn tay).

## Vật cản – TN2 (C3), log `~/agv/runs/20261203_*_TN2_BOX_M2`

Ghi chú cơ chế: vật NẰM TRÊN ĐƯỜNG và cách mũi ≤ 70 cm → xe dừng để xét né (detour_trigger); 30 cm (`stop_mm`) là lớp an toàn cuối. `--no-detour` (thêm 03/12 trên Pi) = chỉ dừng chờ.

| Ngày | Chuyến | Cách thử | Kết quả | Ghi chú |
|---|---|---|---|---|
| 03/12/2026 | 121, 122 | thùng để sẵn trước xe | không hợp lệ: thùng đã trong vùng dừng / vùng 70 cm từ đầu (LiDAR 22 cm, 50 cm), xe không chạy | không tính |
| 03/12/2026 | 123 | `--no-detour`, thùng đặt ĐỘT NGỘT khi xe đang chạy | vào vùng STOP lúc LiDAR 286 mm; lệnh vx=0 cùng khung (≈0 ms); bánh đứng yên (encoder) sau ≈ 267 ms; trôi thêm ≈ 8 mm; LiDAR lúc dừng 266–282 mm; tốc độ trước đó ≈ 674 xung/s ≈ 4,4 cm/s | chưa tính thời gian quét LiDAR; thước mũi→thùng: chưa đo; n = 1 |
| 03/12/2026 | 124 | cho né, thùng ở 272 mm | KHÔNG né: "vật gần góc rẽ gắt (đổi hướng 82° trong 250 mm)" → dừng chờ, TIMEOUT 45 s | đúng thiết kế, bằng chứng chạy thật cho hạn chế "vật ở góc cua gắt → dừng an toàn" |
| 03/12/2026 | 125 | cho né, thùng trên đoạn thẳng | xe đi 0,294 m, dừng ở LiDAR 292 mm; KHÔNG né: "hai bên không đủ chỗ (cần lệch ≤ 700 mm, cả vùng thân xe quét phải trống)" → dừng chờ, TIMEOUT 45 s | phòng trọ hẹp; né cần dải trống ~60–70 cm cạnh line dài ~1,5 m; né thành công thật đã có ở chuyến 71 |
| 03/12/2026 | 126 | `--no-detour`, thùng đặt đột ngột | xe đang ~21,5 cm/s (≈3300 xung/s); CAMERA báo STOP trước (t=18,364 s), LiDAR báo sau ~60 ms; lệnh dừng cùng khung; bánh đứng yên sau ≈ 695 ms; trôi ≈ 69 mm; LiDAR lúc dừng 336–343 mm | dừng dài hơn do firmware giới hạn gia tốc 2500 xung/s²; n hợp lệ = 2 (123, 126) |
| 03/12/2026 | 127 | `--no-detour`, thùng đặt đột ngột, sát | camera bị thùng che → mất line → NHIN_QUANH (xoay tìm line, wz −1500) trong khi vx = 0; khoảng cách "phía trước" giảm 271 → 133 mm do xe XOAY (hành lang đổi hướng), không tiến | KHÔNG tính độ trễ. Đã kiểm tra: lớp kiểm tra xoay (bán kính quét ≈ 342 mm từ tâm) cho phép xoay vì thùng ≥ ~453 mm từ tâm → an toàn, không phải lỗi |
| 03/12/2026 | 128 | — | NO_LINE_AT_START (xe không đặt trên line) | không tính |
| 03/12/2026 | (không lưu chuyến) | — | "Không mở được camera": camera USB rút ra/nhận lại lúc 00:53 (dmesg), có thể chạm dây | không tính |
| 03/12/2026 | 129 | — | vật/thước dây sẵn trước mũi 11 cm (ảnh camera), xe không chạy | không tính |
| 03/12/2026 | 130 (lần 1) | `--no-detour`, thùng đặt đột ngột | v ≈ 24,8 cm/s; CAMERA phát hiện trước; bánh đứng yên sau ≈ 692 ms; trôi ≈ 73 mm | người dùng quay video |
| 03/12/2026 | 130 (lần 2) | như trên | v ≈ 20,2 cm/s; LiDAR phát hiện; bánh đứng yên sau ≈ 520 ms; trôi ≈ 41 mm; LiDAR lúc dừng 48 mm (đặt rất sát) | thước mũi→thùng: chưa đo |

Tóm tắt TN2 (03/12, 4 lần dừng hợp lệ: 123, 126, 130×2): lệnh dừng cùng khung phát hiện; bánh đứng yên sau 520–695 ms, trôi 41–73 mm ở 20–25 cm/s; 267 ms, 8 mm ở 4,4 cm/s. Thời gian chủ yếu do giới hạn gia tốc firmware 2500 xung/s². Chưa tính thời gian quét LiDAR.

## Nâng hạ – hành trình / bước vít me

| Ngày | Lệnh | Thước (sàn → mặt tấm nâng) | Hành trình | Suy ra | Ghi chú |
|---|---|---|---|---|---|
| 03/12/2026 | `lift zero` (hạ tay về đáy) → `lift up` 7200 bước (9 s, 800 bước/s) | 28 → 32 (người dùng đọc; hiểu là cm, CHƯA xác nhận đơn vị) | ≈ 40 mm | 7200 bước = 4,5 vòng (1600 vi bước/vòng) → ≈ 8,9 mm/vòng → vít T8 bước 8 mm (200 bước/mm), KHÔNG phải 2 mm (config steps_per_mm 800 sai) | n = 1; nên đo thêm bằng thước kẹp; config chưa sửa (up_s dùng thời gian nên xe không đổi hành vi) |

## TN1 – Đáp ứng PID bánh (bánh kê, KHÔNG tải), `tools/pid_step_bin.py`, Pi `~/agv/runs/pid_step_20261203_010528/`

1000 / 2500 / 4000 xung/s × 3 lần, giữ 2,5 s, telemetry 50 Hz. TB 3 lần:

| Mức | Bánh | t90 (s) | Vọt lố (%) | Sai số xác lập (%) | Rung SD |
|---|---|---|---|---|---|
| 1000 | trái M2,M4 | 0,38 | ~21 | +1,7 | ~9 |
| 1000 | phải M1,M3 | 0,17 | ~172 | +0,2 | ~72 |
| 2500 | trái | 0,93 | ~9 | +2,0 | ~23 |
| 2500 | phải | 0,41 | ~44 | −0,1 | ~165 |
| 4000 | trái | 1,43 | ~5 | +3,1 | ~41 |
| 4000 | phải | 1,10 | ~13 | +11,9 | ~48 |

Nguyên nhân (đọc firmware): bánh phải MOTOR_SIGN −1 → chiều "lùi" driver → cộng MOTOR_REV_OFFSET 1800 (36 %, chỉnh trên sàn có tải; không tải ~25 %) → dư bù khi không tải. t90 gồm dốc đặt 2500 xung/s². Chưa sửa firmware (03/12).

## Chạy bánh liên tục (bánh kê, KHÔNG tải), `tools/wheel_endurance.py`, Pi `~/agv/runs/wheel_endurance_20261203_010752/`

| Ngày | Đặt | Thời gian | Tốc độ TB M1..M4 (min–max) | Nhiệt DRV8871 | Ghi chú |
|---|---|---|---|---|---|
| 03/12/2026 | 4000 xung/s | 118 s (dừng sớm theo yêu cầu, file STOP) | 4001 / 3999 / 4000 / 4000 (3986–4084) | "ấm nhẹ, sờ thoải mái" (cảm nhận tay, không có số °C) | không ngắt quá nhiệt; pin STM32 báo 1,13 V → mạch đo pin ĐỌC SAI (bánh vẫn chạy 12 V) |

Ghi chú: ổn định thì bánh phải đúng 4000 → sai số +12 % ở TN1 là do bánh phải còn dao động trong 0,8 s cuối của 2,5 s.

## Sai số dừng trạm (C2)

| Ngày | Trạm | Kết quả | Ghi chú |
|---|---|---|---|
| trước 03/12 | PICKUP | tâm xe cách tâm mã ID 1: 2 cm | số lần đo, dọc/ngang: chưa rõ |
| 03/12 (người dùng xem lại video cũ) | các trạm | ƯỚC LƯỢNG lệch 3–5 cm | KHÔNG đo thước; sát giới hạn C2 < 5 cm; người dùng chọn bỏ qua TN5 đo thước (03/12). Báo cáo phải ghi "ước lượng từ video" |
| 30/11 | ZONE_A | 4 lần: 1 hàng vào kệ, 3 hàng rơi ngoài kệ | trước khi tăng stop_offset 350 → 420 mm; sau khi tăng: người dùng nói hàng vào kệ ổn (chưa đếm) |

### TN5 đo thước (08/12/2026): HOME → PICKUP, `run --cargo 1 --no-lift --stop-at-station`, M2, không tải

| Lần | Chuyến | Lệch dọc (mm, + = tâm xe QUA tâm mã, − = chưa tới) | Lệch ngang (mm) | Ghi chú |
|---|---|---|---|---|
| 1 | 142 | −40 | chưa đo | log: thấy ID 1 rồi chạy thêm 344 mm (đặt 350) |
| 2 | 143 | −120 | chưa đo | camera MẤT DẤU mã ID 1 ở hàng ảnh 0,54 → vào trạm theo odometry ("còn 319 mm"), chạy thêm 312 mm |
| 3 | 144 | −100 | chưa đo | thấy mã tới cuối, chạy thêm 347 mm (giống lần 1 nhưng lệch khác 6 cm) |

Ghi chú: lần 1–3 ở trên KHÔNG dùng được — người dùng di chuyển tờ mã ID 1 qua lại giữa các lần để thử nhận diện.

### TN5 đo thước, loạt 2 (08/12/2026, mã ID 1 cố định): HOME → PICKUP dừng 5 s → lùi về (script `tn5loop.sh`)

| Lần | Chuyến | Lệch dọc (mm, + = tâm xe QUA tâm mã) | Lệch ngang | Log |
|---|---|---|---|---|
| 1 | 145 | +40 | chưa đo | thấy mã tới cuối, chạy thêm 340 mm |
| 2 | 147 | −20 | chưa đo | thấy mã tới cuối, chạy thêm 341 mm (chuyến 146 trước đó KHÔNG tính: LiDAR thấy người/đồ trên line phía trước lúc xuất phát, chờ 60 s rồi hủy) |
| 3 | 148 | −18 | chưa đo | chạy thêm 340 mm |
| 4 | 149 | −20 | chưa đo | chạy thêm 342 mm |
| 5 | 150 | −30 | chưa đo | chạy thêm 340 mm (sau đó Wi-Fi chập, script ngưng trước khi lùi) |

Tổng hợp loạt 2 (n = 5): TB −9,6 mm; SD 28,1 mm; |lệch| TB 25,6 mm; max |lệch| 40 mm; KTC 95 % (t₄ = 2,776) −9,6 ± 34,9 mm; 5/5 lần < 50 mm (C2). Cả 5 lần camera thấy mã tới cuối; trường hợp mất dấu mã (chuyến 143, loạt 1) lệch −120 mm nhưng loạt 1 không tin cậy vì mã bị xê dịch.

Lệch ngang loạt 2 (người dùng đo sau, 08/12): cả 5 lần (145, 147–150) tâm xe lệch TRÁI 10–15 mm so với tâm line (không ghi riêng từng lần).

C1 (08/12): lệch ngang 10–15 mm ở PICKUP được dùng làm số đo TN3 tại điểm dừng (người dùng xác nhận đo chung).

### C3 – vật đột ngột, loạt 08/12/2026 (chuyến 151, `--no-detour --exp TN2 --cond BOX`, run `runs/20261208_235807_TN2_BOX_M2`)
Người dùng ném/đặt thùng trước mũi xe nhiều lần trên đường HOME → PICKUP. Tính từ frames.csv: lần vào vùng STOP đầu tiên → lệnh vx = 0 → bánh đứng yên (enc_mean không đổi 3 khung).

| Lần | t (s) | Tốc độ trước (cm/s) | Thấy trước | Lệnh dừng | Bánh đứng yên | Trôi (mm) |
|---|---|---|---|---|---|---|
| 1 | 5,13 | 14,8 | LiDAR (227 mm) | 0 ms | 425 ms | 29 |
| 2 | 16,12 | 13,1 | LiDAR (263 mm) | 0 ms | 378 ms | 27 |
| 3 | 24,25 | 14,9 | camera (150 mm) | 0 ms | 330 ms | 16 |
| 4 | 31,40 | 12,2 | camera (167 mm) | 0 ms | 277 ms | 12 |
| 5 | 57,58 | 13,0 | LiDAR (279 mm) | 0 ms | 332 ms | 11 |
| 6 | 111,56 | 11,7 | camera (167 mm) | 0 ms | 356 ms | 22 |

Không tính 3 lần xe đang gần đứng yên (≤ 9 cm/s: t 50,68 / 68,13 / 81,14). 6/6 bánh đứng yên < 500 ms ở 12–15 cm/s (khung hình ~30 Hz → sai số thời gian ±33 ms).

Lượt 2 (chuyến 152, run `runs/20261209_000240_TN2_BOX_M2`, cùng cách thử; thùng ném rất sát mũi xe 7–16 cm):

| Lần | t (s) | Tốc độ trước (cm/s) | Thấy trước | Lệnh dừng | Bánh đứng yên | Trôi (mm) |
|---|---|---|---|---|---|---|
| 7 | 3,71 | 13,4 | camera (95 mm) | 0 ms | 457 ms | 28 |
| 8 | 17,17 | 14,6 | LiDAR (68 mm) | 0 ms | 455 ms | 30 |
| 9 | 22,63 | 16,9 | LiDAR (85 mm) | 0 ms | 532 ms | 42 |
| 10 | 29,24 | 11,2 | camera (162 mm) | 0 ms | 228 ms | 7 |

Không tính t 12,14 (9,5 cm/s < 10 cm/s). Kết thúc BLOCKED_TIMEOUT (thùng để lại trên line).

Tổng hợp C3 08–09/12 (n = 10, tốc độ 11–17 cm/s): thời gian phản ứng (phát hiện → lệnh dừng) = 0 ms, cùng khung hình (chu kỳ ~33 ms; chưa tính thời gian quét LiDAR); bánh đứng yên TB 377 ms, SD 92 ms, 228–532 ms, 9/10 < 500 ms; trôi TB 22 mm, lớn nhất 42 mm.

## Lệch bên khi bám line M2 – đo bằng thước (user báo 09/12/2026)
- User đo bằng thước "vài chục lần" khi xe chạy thật: lệch tâm xe so với giữa line luôn khoảng **1–2 cm**.
- KHÔNG có bảng số từng lần (không ghi lại) → chỉ dùng như quan sát tay, không tính TB/SD/KTC.
- So sánh: xe rộng 340 mm (430 mm cả bánh), lối đi rộng hơn nhiều → user đánh giá không đáng kể.
