# AGV project — instructions for Claude

This repo contains the software for an AGV (line-following forklift delivery robot, đồ án tốt nghiệp):
- `firmware/` — STM32F411 (Black Pill) firmware, STM32CubeIDE + HAL, C.
- `pi/` — Raspberry Pi 4 software, Python 3 (copied to the Pi at `~/agv`).
- `dashboard/` — FastAPI internal monitoring dashboard (Module 8), deployed to the Pi at `~/agv_dashboard`.

Read these before writing code:
- `docs/AGV_HARDWARE.md` — pin map, timers, motor/encoder/IMU/stepper/battery/UART facts. **Hardware source of truth.**
- `docs/AGV_SOFTWARE_SPEC.md` — mission, architecture, state machine, database, phases.
- `docs/feature_line_memory.md` — line memory / trajectory obstacle avoidance spec.
- `dashboard/README_dashboard.md`, `dashboard/docs/ingest_schema.md` — dashboard install + data schema.
- `docs/mach1.pdf` — schematic. `docs/mach1_BOM.csv` — parts list.

Rules:
- Never guess anything marked **TBD**; ask the user.
- Do not change pin assignments — the PCB is already manufactured.
- Motors must stop on UART timeout and on any exception; test new motor code with wheels off the ground.
- Keep tunable values (PID gains, thresholds, speeds, map) in `pi/config.yaml` / a firmware config header.
- The user is Vietnamese; reply in Vietnamese (they write informal Vietnamese, e.g. "ss" = sẵn sàng = ready to run).
- **Only move the real robot after the user explicitly says so** ("ss", "sẵn sàng", "chạy đi", …). "stop" = stop immediately (`touch ~/agv/STOP` or kill the process).
- Never put secrets (Firebase key, passwords, ingest token) in code or git. Never ask for the Pi sudo password.
- Dashboard/Firebase must never block or slow the robot control loop; web commands are requests — the car decides and may reject.
- Never invent evaluation numbers; show "chưa đo" when there is no data.

---

## Môi trường làm việc

| Thứ | Giá trị |
|---|---|
| Pi | `ssh nhom6@192.168.29.51` (key, BatchMode), Debian 13, Python 3.13, code ở `~/agv`. Sudo NOPASSWD chỉ cho `/usr/sbin/poweroff`, `/usr/sbin/reboot` |
| STM32 | `/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0` (CH340). Không dùng `/dev/ttyUSB0` (có lúc là LiDAR) |
| Camera line (USB) | `/dev/v4l/by-id/usb-Rapoo_Camera_Rapoo_Camera_SN0001-video-index0` |
| Camera Module 3 (CSI, imx708, 75°) | đã gắn, chụp rõ hơn cam USB; **chưa tích hợp** vào bám line (tùy chọn) |
| LiDAR | Camsense, mù góc gắn `mount_blind_deg [115, 245]` |
| Laptop | thư mục repo `/home/bon/datn`. Python laptop bị ROS làm bẩn `PYTHONPATH` → luôn chạy venv dashboard bằng `env -u PYTHONPATH .venv/bin/...` |
| GitHub | https://github.com/Seabon258/datn-agv (public, tác giả commit "bon"). Commit cuối đã push: `e6f0999` (2026-12-01) |
| Chụp màn hình web | Firefox snap headless: `firefox -headless -no-remote -profile ~/ffshot/prof -screenshot ~/ffshot/x.png "http://127.0.0.1:8000/?shot#trang"` (thêm `?shot` để trang chờ dữ liệu) |

Kích thước xe: vùng làm việc từ tâm ngang 34 cm, dài 45 cm, LiDAR lệch trục dọc ~4 cm. Quy ước hướng **kiểu đồng hồ theo LiDAR**: 12h = tiến, 6h = lùi, 9h = trái, 3h = phải, 10h30 = chéo trái-trước.

## Đã làm được

### Bám line + né vật (pi/line_follow.py, pi/memory_nav.py)
- Bộ nhớ line phía Pi: odometry encoder + gyro (nội suy theo thời điểm ảnh), polyline 2 cm, nối qua đoạn line đứt, pure pursuit.
- Né vật theo quỹ đạo cong (chéo ~10h30) rồi **nhập lại line và chạy hết line**: `plan_detour` (giới hạn vật 35×35 cm, >700 mm coi là tường), thử nhiều độ cong, kiểm tra quét an toàn; nhập lại sớm khi camera thấy line sau vật.
- Các chế độ MEMORY / DEXEC / REJOIN / LOOK (hết line → nhìn quanh ±150°, bỏ line đã đi phía sau) / CREEP→TURN ở góc gắt; vật cản đột ngột; vật không né được → tiến chậm / dừng an toàn.
- Tăng tốc bám line (ramp tốc độ theo khoảng cách vùng SLOW). Biên an toàn giảm cho kho hẹp (corridor 20 mm, detour_margin 50).
- Dùng `time.monotonic()` (tránh lỗi TIMEOUT do NTP nhảy giờ khi Pi mới bật).
- Mô phỏng toàn bộ: `python3 pi/sim_world.py <outdir> <scenario>` — scenarios: straight_bottle, sudden, curve_bottle, corner, corner_bottle, gap, glare, trip62, corner_wall, vturn, end_wall, bend_wall. Test: `cd pi && python3 -m pytest -q tests` (106 test, 2026-12-01).
- Chạy thật: né chai và hộp to OK (trip 71), góc cua, góc sát tường, line đứt; chở 15 kg trên thân xe vẫn chạy cùng tốc độ.
- Hạn chế đã biết: vật nằm ngay góc cua gắt → xe dừng an toàn (chưa né).

### Nâng hạ (TMC2209 + vít me)
- `lift: dir_sign -1, up_s 9, speed_sps 800` (= **7200 bước**, user 2026-12-01 tối; trước 5 s → 8 s → 9 s). Nâng theo **thời gian** (không có công tắc đáy). Hạ bằng tay → `lift zero` (chỉ ghi `lift_state.json`, không chạy motor); xe từ chối chạy khi càng > 200 bước.
- `pi/lift_test.py` nhận "5s" / "-5s"; `pi/lift_endurance.py` (nâng/hạ 5 s liên tục 5 & 10 phút: 54 và 58 lần, đủ bước, không quá tải).
- Đã sửa lỗi STOP gửi liên tục trong ST_ACTION làm chết lift; mỗi lệnh lift chạy 1 job có ID chống lặp.
- **Không nâng nổi 15 kg** (để 15 kg trên thân xe thì chạy được). Bước vít me (lead) chưa chắc chắn.

### Nhiệm vụ ngã 3 / khu chữ U / khu thủ công (2026-11-30; chạy thật OK từ 2026-12-01, xem dưới)
- Sa bàn test: gốc → ID 35 (J1, ~30–50 cm trước ngã 3) → thẳng = khu chữ U PICKUP (ID 36 J2 trên nhánh cho chiều đi ra, ID 11, ID 1); trái = ZONE_A (ID 15, ID 5). Mã trạm dán GIỮA trạm, `stop_offset_mm: 550` (tâm xe qua mã ~20 cm).
- `station_map.yaml`: `before: UTURN` (PICKUP: xoay 180° lúc chưa nâng rồi nâng), `after_back_mm: 300` (ZONE_*: hạ xong lùi 30 cm, chậm, LiDAR mù phía sau).
- Khu thủ công: `--wait-cargo` / dashboard START `source: manual` → trạng thái `CHO_HANG` → lệnh `CARGO_LOADED` ("Đã đặt hàng xong") → LiDAR trống 500 mm trong 2 s → nâng → chạy.
- Sửa lỗi: hiệu lực mã rẽ/đi thẳng và dự phòng dừng trạm giờ tính TỪ CHỖ DÁN MÃ (trước tính từ chỗ xe → hết hiệu lực trước ngã 3); xóa khóa mã + chỉ dẫn cũ sau mỗi trạm; vào trạm LiDAR chỉ dừng khi < `approach_stop_mm` 150.
- Mô phỏng: `sim_world.py <dir> tjunc_pickup --cargo 1`, `tjunc_manual --wait-cargo --cargo 1 --cargo-ok-after 3`.

### Lift / firmware (2026-11-30)
- KHÔNG lắp công tắc hành trình (HD3 bỏ trống, user không định lắp). Firmware `LIFT_USE_LIMITS 0` (agv_config.h): bỏ qua PA4/PB10 (chân thả nổi bị nhiễu → lift dừng giữa chừng: chuyến 89 1591/4000, 90 870/4000), `Lift_Home` không chạy. Đã nạp DFU 23:54.
- `line_follow.py`: nâng/hạ ở trạm chỉ "xong" khi vị trí lift đi ĐỦ số bước; dừng giữa chừng → LIFT_INCOMPLETE, xe không chạy.
- Xe rộng **430 mm tính cả bánh** (khung 340). `dock_margin_mm 0`.

### Chạy thật trọn vẹn (2026-12-01, chuyến 96, 100, 108, 109, 111, 112, 115, 116 = MISSION_DONE)
- PICKUP (tâm xe trùng tâm mã, `stop_offset 350`) → quay đầu → nâng (theo `lift_log`: chuyến 96 = 5 s – 4000 bước; 100/108/109 = 8 s – 6400; 111/112/115/116 = 9 s – 7200) → J1 (xuôi/ngược theo **gyro**, `reverse_by: heading`) → ZONE_A (`stop_offset 420`, `dock_stop_mm 50`) → hạ → lùi 30 cm (+ lùi thêm tới khi đủ chỗ quay) → về HOME (ID 0) **theo bộ nhớ đường** (odometry) → quay đầu. Lệnh: `main.py "run --cargo 1 --return-home"`.
- Lỗi lift dừng giữa chừng THẬT: `stm32_link` tự gửi STOP khi vòng Pi khựng > 0.25 s (STOP firmware dừng cả lift) → nay lúc lift chạy gửi vận tốc 0; thêm khóa ghi serial.
- Vào trạm: không né, tốc độ chỉ giảm, mất line → đi thẳng giữ hướng, mất mã → dừng theo odometry; ngã rẽ bỏ qua vật chỉ camera thấy.
- Còn: giật bánh tốc độ thấp (PID firmware, kê bánh để chỉnh); đơn khu thủ công (chọn cách 1/2/3); push GitHub.
- **Sửa tối 2026-12-01** (đã vá lên Pi, bản cũ `*.bak_109/111/114`, `config.yaml.bak_hsv`):
  - Ngưỡng màu line `blue_hsv_lo [98,120,15] → [92,60,15]`: đèn trần + AWB camera làm băng keo nhạt (S 60–200) → mất line ~1 s sau khi mở cam. Sàn S 11–20.
  - Quay đầu TẠI TRẠM (`before: UTURN`, PICKUP/HOME): quay **đúng 180° theo gyro** (`station.uturn_exact*`, dừng ≥ 179.5°, 12° cuối chậm 300 xung/s). Trước dừng theo camera ở 160–165° → tấm nâng chéo dưới hàng. Chuyến 115/116: 180°. Quay đầu khác: line chạm mép ảnh → góc ảnh sai → quay theo gyro tới 175°.
  - ALIGN (cân ngang) thấy ngã rẽ / line nghiêng > 25° → thôi cân ngang (chuyến 109 bám nhầm line NGANG ngã 3, trượt ngang 90°).
  - Vật ở MÉP đường (LiDAR theo mũi xe chặn, `plan_detour` theo line không thấy) → thử lại dải rộng thêm `memory.edge_band_extra_mm` 120 → né lệch nhẹ (chuyến 114 chờ 60 s BLOCKED_TIMEOUT). Mới thử bằng mô phỏng/đơn vị, CHƯA gặp lại trên xe.
  - Mã ArUco đè lên chỗ giao ngã 3 → nhánh rời thân line → không nhận ngã 3 (chuyến 110). Giấy mã phải cách băng keo ≥ 5 cm.
- **Code Pi = laptop (2026-12-08)**: đã gộp 3 chiều `line_follow.py` (laptop M1/M3 `--method`/`--vmax` + Pi `--max-dist-m`/`--no-detour`/`--cam2`), chép lên Pi cùng `fusion/`, `line_vision.py`, `eval/replay.py`, config Pi + mục `fusion:`. Bản cũ trên Pi: `~/agv/backup_20261208_m3/`. Pi không có pytest (test chạy trên laptop: 113 pass).
- **M3 chạy thật lần đầu (chuyến 135, 2026-12-08, `--vmax 1500 --max-dist-m 1.0`) FAIL**: xuất phát lệch 42 mm, v nhỏ → k_d = wn²/v lớn → xoay 0,6 rad/s, chéo 20–40°, line ra khỏi ảnh sau 1,5 s (dấu đúng, phát lại offline xác nhận). Sửa: giới hạn góc tiếp cận `fusion.psi_ref_max_deg: 10` (`wz = -k_psi (psi - clip(psi_ref))`); mô phỏng không đổi trừ STRAFE 0,10 m/s 13 → 36 mm. Giảm wn thì tuyến cong hỏng → giữ wn 2. Báo cáo Chương 3 (luật điều khiển) cần thêm giới hạn này.
- **Camera / hiệu chuẩn mặt sàn (2026-12-08, CHƯA XONG)**: phép thử xoay ±10° tại chỗ → góc mặt sàn (`g_angle`, M3 dùng) chỉ đổi 0,2–0,3× góc thật; góc ẢNH (M2 dùng) đổi đúng 1× → M3 lắc, M2 mượt. Hiệu chuẩn lại `tools/ground_calib.py` 2 lần (60 cm, thanh 25 rồi 15 cm) MÂU THUẪN nhau 13 cm ở cùng hàng ảnh → nghi đo mốc 60 cm khác nhau hoặc CAMERA LỎNG. Đã KHÔI PHỤC `ground_calib.json` gốc 23/11 (không bias). Các bản thử: `~/agv/backup_20261208_m3/ground_calib.json.*`. Code bù `bias_*` + bỏ hàng chạm mép vẫn trong `line_vision.py` (bias mặc định 0). Cắm lộn dây bánh trước/sau đã được user sửa 08/12 (sau đó 4 bánh đi đều 300 mm). Script thử: Pi `/tmp/agvtest/{wheel_dir,move_dir,rot_test}.py`.
  - Kiểm tĩnh 08/12: thanh ngang chữ T (dài 15 cm, băng keo rộng 4,8 cm), thước 55 cm tới GIỮA băng keo → bản hiệu chuẩn lần 1 (`ground_calib.json.hieuchuan_2226`, thanh 25 cm, d0 60 cm) dự đoán 550 mm, tỉ lệ ngang 1,386 so với thật 1,415 mm/px → ĐÚNG. Bản 23/11: 429 mm, 0,975 mm/px (SAI 12 cm, −31 % ngang). Lần 2 (thanh 15 cm) hỏng: `tape_row` đòi thanh rộng ≥ 2,5× thân dọc. **Line thật rộng 46 mm** (user đo chuẩn) → `fusion.tape_width_mm: 46` (số 34 cũ đo bằng bảng sai). ĐÃ ĐỔI sang bản lần 1 trên Pi (08/12 tối) + `line_vision.py` chỉ dùng hàng ảnh trong [y_min−0,03, y_max+0,03] của ground_calib (`line.g_extrap`) → phép thử xoay: hệ số góc 1,17 (trước 0,3/0,45). **CẦN kiểm lại M2: stop_offset trạm + góc cua** (chạy 1 chuyến PICKUP).
  - **QUYẾT ĐỊNH user 08/12 ~22:50: dùng M2, bỏ M3 trên xe thật** (M3 chuyến 135, 136, 138, 141 đều lắc/mất line, kể cả sau khi sửa hiệu chuẩn). ĐÃ TRẢ Pi về `ground_calib.json` 23/11 + `line_vision.py` = git HEAD (trạng thái M2 chạy tốt). Bản sửa hôm nay cất ở `pi/tools/patches_20261208_m3/` (line_vision bias/edge/extrap + ground_calib 22:26). Báo cáo: M3 chỉ có mô phỏng + replay; nêu thật kết quả thử trên xe (lắc) trong Hạn chế.

### Thí nghiệm + báo cáo 08–09/12/2026 (số đo gốc: `docs/so_lieu_do_tay.md`)
- `line_follow.py --stop-at-station` (TN5: tới trạm đầu thì dừng, kết thúc chuyến). Script lặp HOME→PICKUP→lùi: scratchpad `tn5loop.sh` (lùi bằng `/tmp/agvtest/move_xy.py`).
- TN5/C2 PICKUP (chuyến 145, 147–150, mã cố định): dọc +40/−20/−18/−20/−30 mm (TB −9,6, SD 28,1), ngang lệch TRÁI 10–15 mm cả 5 lần → C2 đạt. Loạt 1 (142–144) bỏ: user xê dịch tờ mã. Mất dấu mã sớm (143) → thiếu ~12 cm (bảng ground_calib 23/11 đo xa bị ngắn).
- C3 (chuyến 151, 152, `--no-detour --exp TN2 --cond BOX`): 10 lần dừng hợp lệ 11–17 cm/s: lệnh dừng cùng khung, bánh đứng yên TB 377 ms (228–532), 9/10 < 500 ms, trôi TB 22 mm.
- C9: telemetry dashboard 33 chuyến: CPU max 75,5 °C, TB 65,0 → chưa đạt (cam2 YOLO ~90 % CPU).
- User quyết định: BỎ TN6 và C5 khỏi báo cáo; ô "chưa đo" thì bỏ hẳn (không ghi). ZONE_A/HOME không đo riêng: lấy PICKUP làm đại diện (cùng cơ chế dừng theo ArUco). Không lấy số trạm này điền cho trạm khác.
- Báo cáo `Kltn_agv.docx` sửa bằng track changes (tác giả "Claude"); bản trước mỗi đợt: `Kltn_agv.truoc_{m3,tn5,tn6,c3,boc5}_*.docx`. Hình mô phỏng 4.8/4.9 mới (ảnh ở `~/Pictures/agv_mophong/`).
- Video tổng hợp: `~/Videos/AGV_video_tong_hop/index.html` (132 chuyến, lọc theo ghi chú; script `mk_index.py` ở scratchpad).

### Cấu trúc pi/ (2026-12-01)
- `pi/` chỉ còn chương trình chính + module: `main.py` (chương trình tổng), `line_follow`, `stm32_link`, `lidar`, `obstacle`, `cam_obstacle`, `camlock`, `cam_preview`, `line_vision`, `markers`, `route_map`, `memory_nav`, `lift`, `db`, `reporter`, `command_client`, `video_mp4`, `sim_world` + config/station_map + `eval/`, `tests/`.
- Công cụ đo / hiệu chỉnh / thử: `pi/tools/` (chạy từ `~/agv`: `python3 tools/ground_calib.py ...`). Đã sửa đường dẫn để vẫn dùng module ở `pi/`.
- `main.py` lệnh tắt: `pickup [loai]`, `thucong [loai]` (+ `ok` khi xe chờ hàng), `tien|lui|trai|phai CM`, `xoay DO`, thêm `--no-lift` / `--khong-ve`. Vào chế độ gõ lệnh: `cd ~/agv && python3 main.py`.

### Sensor fusion + thí nghiệm (docs/feature_fusion_experiments.md, user duyệt 2026-12-01)
- P1 (đã có): `pi/eval/` recorder / replay / label_line / analyze, `pi/experiments.yaml` (TN1–TN6). Không có siêu âm → TN2 so LiDAR / camera / LiDAR+camera. M3 chỉ thay bám line trong FOLLOW (trạm, ngã rẽ, né giữ nguyên). Trang "Thí nghiệm" dashboard làm sau P4.
- **P2 xong 2026-12-01**: `pi/fusion/camera_confidence.py` (c = 0.35 bands + 0.25 align + 0.2 pixels + 0.2 image, EMA 0.3; băng keo đo 34 mm), mục `fusion:` trong config.yaml, `tests/test_fusion_confidence.py` (12 test ảnh tổng hợp). Replay: `python3 -m eval.replay videos/raw/trip_0108_raw.avi --pipe confidence`. Pi: 3.2 ms/khung khi dùng lại mask detector.
- **P3 xong 2026-12-01** (chỉ laptop): `fusion/line_kf.py` EKF `[d, psi, kappa]` (kappa học từ chuỗi psi; Q_kappa theo quãng đường; R = R0/c² — số mũ 2 chọn theo mô phỏng, kiểm lại trên xe; gating chi² 9.21), `adaptive_controller.py` (k_d = wn²/v, k_psi = 2ζwn; v = v_max·g(c)·h(σ_d)·a(psi); trọng tài an toàn LiDAR STOP/SLOW + dữ liệu cũ luôn thắng), `reacquisition.py` (TRACKING/DEGRADED, tái bắt 5 điểm trong cổng, khung trống trung lập, reinit 45 khung), `methods.py` (M1 / M2a xấp xỉ / M3 cùng giao diện), `sim_fusion.py` (mô phỏng vòng kín 9 điều kiện: `python3 -m fusion.sim_fusion --config config.yaml`). Tham số ở `config.yaml` mục `fusion:`. `tests/test_fusion.py` 26 test; tổng 100 test pass.
- **P4 đang làm (chỉ laptop)**: `fusion/onboard.py` (đổi SI ↔ xung/s: 1 xung = 0.0635 mm, lxly 274 mm; vận tốc từ pose odometry), `line_follow.py --method M1|M3 --vmax`: M3 thay bám line trong FOLLOW, mất line → Kalman + **bộ nhớ đường làm phép đo c_mem 0.3** → hết bộ nhớ đi dự đoán ≤ 30 cm → LOST dừng chờ 5 s → phục hồi M2; M1 mất line = dừng. Replay `--pipe kalman`. `docs/experiment_protocol.md` (TN3/TN4). 106 test pass. sim_world: gap/corner/tjunc/straight_bottle M3 OK; glare M3 trước khi thêm bộ nhớ đường FAIL, chưa chạy lại (máy laptop kill exit 137 khi chạy song song — chạy từng cái một).

### Khác
- Đọc ArUco OK. Video thử nghiệm tự chuyển MP4 (`pi/video_mp4.py`). DB cũ `pi/db.py` + web Flask cũ `pi/web.py` (cổng 8080) + `pi/dashboard.html` có thêm telemetry, lift_log, thống kê.

### Dashboard Module 8 (`dashboard/`, trên Pi `~/agv_dashboard`, chưa có trên GitHub)
- FastAPI + Uvicorn, SQLite WAL (thread ghi theo lô), WebSocket `/ws/live`, đăng nhập argon2 + cookie (admin/operator), Chart.js 4.4.7 offline, JS thuần.
- **Trang "Sơ đồ kho" (`#/map`, 2026-12-02, đã lên Pi)**: sửa `station_map.yaml` từ web (trạm, ngã rẽ trái/thẳng/phải theo khu, mã rẽ) + in mã ArUco (SVG đúng mm, bảng DICT_4X4_50 nhúng trong `frontend/src/utils/aruco.ts`, đã kiểm OpenCV đọc 50/50). Backend `app/warehouse_map.py`: kiểm tra bằng chính `route_map.py` của xe, chỉ admin lưu, từ chối khi xe đang chạy chuyến, sao lưu `station_map.yaml.bak_web_*`. Lưu từ web làm mất comment `#` trong yaml.
- `pi/reporter.py` (2026-12-02, đã lên Pi): telemetry kèm `cpu_temp` (trước đó cột cpu_temp trống).
- **Camera 2 (Pi Camera Module 3, nhìn phía trước) – 2026-12-03, đã lên Pi, CHƯA test trên xe**: `pi/cam2_person.py` (systemd user `agv-cam2`, nice 10, KHÔNG mở UART): YOLOv8n ONNX imgsz 320 qua OpenCV DNN (`~/agv/models/yolov8n_320.onnx`, ~159 ms/khung, 5 khung/s) nhận người; đọc QR thùng hàng `AGV-CARGO:<loại>` (`tools/make_cargo_qr.py`, ảnh in `markers_in/qr_cargo/`, log `qr_log.csv`); quay video chuyến `videos/cam2/trip_NNNN_cam2.avi`; camera PHỤ bám line (cần `cam2_ground.json` từ `tools/cam2_calib.py` – mã ArUco trên sàn, đo x tới/y TRÁI từ tâm xe) → `cam2_line.json`. Bật khi có người xem dashboard / `cam2.need` / đang có chuyến. Config mục `cam2:`. Dashboard `/api/cam2.jpg`, `/api/cam2`, ô Camera 2 trên Tổng quan, nút "QR: loại N" ở trang Nhiệm vụ.
- `line_follow.py` TRÊN PI có thêm (2026-12-03, bản cũ `.bak_dist/.bak_nodetour/.bak_cam2`): `--max-dist-m` (thí nghiệm), `--no-detour` (TN2), `--cam2` (dùng line camera 2 CHỈ khi camera chính mất line trong FOLLOW, không ở trạm, không vừa thấy góc cua; giới hạn `cam2.follow_speed`; mặc định TẮT). Bản vá lưu ở `pi/tools/patches_pi_20261203/` — laptop `line_follow.py` CHƯA có.
- Phần cứng xác nhận 04/12: động cơ **JGB37-520B (ASLONG) 12 V 1:90** (không tải 110 rpm/0,12 A; định mức 10 kg·cm, 85 rpm, 1 A; kẹt 15 kg·cm, 2,3 A — datasheet PDF ở gốc repo); ắc quy **PINACO PA12-7.2** 12 V 7,2 Ah AGM 2,1 kg (nạp chu kỳ 14,4–15 V, < 1,5 A); xe ≈ 4 kg KỂ CẢ ắc quy (người dùng xác nhận 04/12). Báo cáo đang làm trên `BaoCao_KLTN_AGV_v2.docx` (track changes) + `out/`.
- Công cụ mới trên Pi: `tools/pid_step_bin.py` (TN1 PID, bánh kê), `tools/wheel_endurance.py` (chạy bánh liên tục). Số đo tay: `docs/so_lieu_do_tay.md`.
- **Hiện tại (2026-12-01): giao diện trắng 3 trang** Tổng quan (ô "Vì sao xe dừng", banner chờ hàng, Hôm nay, camera xem trước + ArUco) / Nhiệm vụ / Lịch sử. Bản cũ 8 trang: Tổng quan (xanh/vàng/đỏ/xám "MẤT KẾT NỐI" khi >2 s không có dữ liệu), Sa bàn (`layout.yaml`), Realtime (6 biểu đồ 60 s), Đơn hàng (timeline), Sự kiện, Điều khiển (xác nhận trước khi gửi), Đánh giá C1–C10 (`targets.yaml`, mục tiêu đang để trống) + xuất CSV/PNG vào `report_assets/`, Cài đặt.
- Firebase sync (`app/firebase_sync.py`) có queue giới hạn + retry, **đang BẬT trên Pi** (key ở `~/agv_dashboard/secrets/`, không vào git).
- Xe: `pi/reporter.py` (gửi 5 Hz, thread riêng, timeout 0.2 s, backend tắt vẫn không chặn), `line_follow.py` đã gắn gửi trạng thái/telemetry/sự kiện/đơn/lift + PAUSE/RESUME từ web; `pi/command_client.py` nhận lệnh và tự từ chối khi không an toàn (đã thử LIFT_HOME/PAUSE/START-QR bị từ chối đúng, ~0.2–0.3 s).
- `pi/config.yaml` có mục `dashboard:` (enabled, url 127.0.0.1:8000, token_file `~/.agv_ingest_token`).
- Giả lập: `dashboard/tools/simulate_agv.py --auto`; chạy dev: `sh dashboard/scripts/run_dev.sh`. Test: `cd dashboard && env -u PYTHONPATH .venv/bin/python -m pytest -q tests` (10 test pass).
- Cài: `sh scripts/setup.sh` → `.venv/bin/python scripts/create_admin.py admin`; tự chạy không sudo: `deploy/user/*.service` → `systemctl --user enable --now agv-dashboard agv-commands agv-campreview` (campreview = xem camera lúc xe rảnh, cài 2026-12-01).

## Chuẩn bị làm (theo thứ tự)
1. ~~Triển khai dashboard lên Pi~~ **ĐÃ XONG 2026-11-28**: `~/agv_dashboard`, systemd user `agv-dashboard` (cổng 8000, CPU ~2.5 %) + `agv-commands`, giao diện React (`dashboard/frontend`, build trên laptop bằng Node ở `~/.local/node`, chép `dist/`). Còn: user tự tạo tài khoản admin; thử lệnh thật trên xe khi user cho phép.
2. Kiểm tra 2 lỗi còn mở từ mô phỏng: **RPM bánh ra toàn 0** trong telemetry (kiểm tra `link.telem['speed']` / thứ tự M1..M4 / `enc_cpr`); **độ trễ dừng vật cản** sau khi sửa (trước ra −24 ms) — chạy lại `sim_world.py ... straight_bottle` với backend local để xác nhận.
3. ~~Firebase~~ **ĐÃ XONG 2026-12-01**: project `agv-85d56`, RTDB asia-southeast1, key trên Pi `~/agv_dashboard/secrets/firebase-key.json` (chmod 600), sync bật. Key gốc ở laptop `~/Downloads/` — KHÔNG đưa vào git.
4. User điền mục tiêu C1–C10 trong `dashboard/targets.yaml`.
5. ~~Push GitHub~~ **ĐÃ PUSH 2026-12-01** `e6f0999` (dashboard + pi + fusion). `preview.webp` ở gốc repo chưa đưa lên (không rõ nguồn).
6. Sau này: công tắc hành trình đáy + homing lift (rồi mới bật LIFT_HOME); kiểm tra lead vít me / tải nâng; giới hạn kích thước vật né tối đa; tính năng về HOME; tùy chọn dùng cam CSI v3 cho bám line / đọc QR; mạch đo pin user đã sửa nhưng CHƯA hiệu chuẩn lại (`BATT_DIV_NUM 427` hiệu chuẩn trên mạch lỗi, có thể đọc thấp ~25 %); Wi-Fi power_save đã tắt.

## Viết báo cáo đồ án
- Viết tiếng Việt có dấu, văn phong học thuật. Mẫu trình bày / số chương / định dạng của trường: **TBD — hỏi user** (chưa có file mẫu trong repo).
- Nguồn sự thật cho báo cáo (KHÔNG lấy số từ trí nhớ / CLAUDE.md nếu có log):
  - Chuyến chạy thật: Pi `~/agv/agv.db` (bảng `trips`, `events`, `lift_log`, `telemetry`); lấy về laptop: `bash pi/tools/lay_database.sh` → `~/Downloads/agv_db/<ngày>/` (+ CSV).
  - Video chuyến: Pi `~/agv/videos/mp4/trip_NNNN.mp4` (có vẽ nhận diện), `videos/raw/` (ảnh gốc); ảnh bộ nhớ đường `logs/mem_NNNN.png`, `logs/pose_NNNN.csv`.
  - Thí nghiệm TN1–TN6: `~/agv/runs/` + `python3 -m eval.analyze TNx --out report_assets/expN` (bảng TB/SD/KTC 95 %, PNG). Quy trình đo: `docs/experiment_protocol.md`.
  - Mô phỏng (ghi rõ "mô phỏng", không trộn với số đo thật): `python3 -m fusion.sim_fusion --config config.yaml`, `sim_world.py`.
  - Phần cứng: `docs/AGV_HARDWARE.md`, `docs/mach1.pdf`, `docs/mach1_BOM.csv`; kiến trúc phần mềm: `docs/AGV_SOFTWARE_SPEC.md`; thuật toán: docstring đầu `pi/fusion/*.py`, `docs/feature_line_memory.md`; tổng hợp đã làm: `docs/HE_THONG_DA_LAM_DUOC.md`.
- Chưa đo thì ghi "chưa đo"; mọi bảng ghi số lần lặp + điều kiện; phân biệt rõ chạy thật / mô phỏng / replay offline.
- Hạn chế phải nêu thật: không nâng nổi 15 kg; không công tắc hành trình (nâng theo thời gian); 1 robot (không thử 2 xe giao lộ); không có siêu âm; M2a chỉ là xấp xỉ M2; pin chưa hiệu chuẩn sau khi sửa mạch.

