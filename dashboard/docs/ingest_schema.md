# Schema gói dữ liệu xe → dashboard (`POST /api/ingest`)

- Header bắt buộc: `X-Ingest-Token: <INGEST_TOKEN>` (trong `.env` của dashboard, và `~/.agv_ingest_token` trên xe).
- Body: **1 gói** hoặc **danh sách gói** (tối đa 500 gói một lần). Gói sai schema bị trả về trong `errors`, gói đúng vẫn được nhận.
- Thời gian: `ts` là epoch giây. Bỏ trống thì backend dùng giờ nhận.
- Mọi trường trong `data` đều **tùy chọn**: xe không có cảm biến nào thì **bỏ trường đó**, dashboard sẽ hiện "chưa đo".
- Phía xe dùng `pi/reporter.py` (`Reporter.report_status/telemetry/event/order/lift`). Reporter không chặn vòng điều khiển.

```json
{"type": "status|telemetry|event|order|lift", "ts": 1795600000.12, "robot_id": "agv01", "data": { ... }}
```

## `status`: trạng thái tức thời (2–5 Hz)
| Trường | Kiểu | Ghi chú |
|---|---|---|
| state | str | trạng thái máy trạng thái (FOLLOW_LINE, NE_THEO_QD, VAT_CAN, IDLE…) |
| mission, order_id, trip_id | str, str, int | nhiệm vụ / đơn / chuyến hiện tại |
| station, target_station | str | trạm hiện tại / trạm đích (tên trong station_map.yaml) |
| loaded, cargo_type | bool, int 1–4 | đang mang hàng, loại hàng |
| vx, vy, wz | float | m/s, m/s, rad/s |
| lateral_error_cm, line_found, line_confidence | float, bool, float | |
| last_marker | int | ID ArUco gần nhất |
| obstacle_min_m, obstacle_zone | float, str | LiDAR; zone CLEAR/SLOW/STOP |
| ultrasonic_mm | [float] | siêu âm (xe hiện không lắp → bỏ) |
| lift_state, lift_pos | str, int | |
| estop, stm32_link, stm32_mode, stm32_faults | bool, bool, str, [str] | |
| battery_v, fps_line, fps_cargo, cpu_pct, ram_pct, cpu_temp | float | |
| heading_deg, x_m, y_m, distance_m | float | odometry |
| rpm | [FL, FR, RL, RR] | vòng/phút (vẽ biểu đồ realtime) |
| run_key, version | str | phiên chạy chương trình trên xe |

## `telemetry`: lưu lịch sử (backend giới hạn `TELEMETRY_LOG_HZ`, mặc định 5 Hz)
`state, trip_id, vx, vy, wz, lateral_error_cm, rpm[4], obstacle_min_m, ultrasonic_mm[3], cpu_temp, fps_line, fps_cargo, battery_v, lift_pos, x_m, y_m`

## `event`
| Trường | Ghi chú |
|---|---|
| type | LINE_LOST, LINE_FOUND, ARUCO_DETECTED, STATION_REACHED, OBSTACLE_STOP, OBSTACLE_CLEAR, OBSTACLE_DETOUR, QR_DECODED, QR_FAILED, LIFT_DONE, LIFT_ERROR, ESTOP, STM32_LINK_LOST, CAMERA_OFFLINE, MISSION_STARTED, MISSION_COMPLETED, MISSION_FAILED, COMMAND_ACCEPTED, COMMAND_REJECTED, COMMAND_DONE, LOW_BATTERY, INFO, WARNING, ERROR |
| severity | INFO / WARNING / ERROR / CRITICAL |
| message, trip_id, order_id | |
| extra | dict tùy ý. `OBSTACLE_STOP` gửi `latency_ms` (từ lúc phát hiện tới lúc 4 bánh dừng) để tính độ trễ dừng (C3) |

## `order`
`order_id` (bắt buộc), `status` (PENDING, PICKING, DELIVERING, DONE, FAILED, CANCELLED), `qr_code`, `cargo_type` (1–4), `zone`, `trip_id`, `photo_path` (**đường dẫn** file ảnh trong `PHOTO_DIR`, không gửi ảnh), `step` (mốc ghi vào order_steps), `detail`, `note`.
Backend tự ghi `picked_ts` khi sang DELIVERING, và ghi `delivered_ts`, `duration_s` khi DONE/FAILED/CANCELLED.

## `lift`
`action` (LIFT_UP, LIFT_DOWN, LIFT_HOME, TEST_UP, TEST_DOWN), `steps`, `duration_s`, `ok`, `pos_after`, `note`, `trip_id`.

## Lệnh (xe ↔ backend)
- Xe lấy lệnh: `GET /api/commands/next` (header token) → `{"id", "command", "params", ...}` hoặc `{"command": null}`.
- Xe báo kết quả: `POST /api/commands/{id}/result` với `{"status": "ACCEPTED|REJECTED|DONE", "message": "..."}`.
- Lệnh: START `{cargo_type 1–4, no_lift, return_home, source: 'pickup'|'manual'}`, PAUSE, RESUME, STOP, GO_HOME, LIFT_UP, LIFT_DOWN, LIFT_HOME, RESET_ERROR, CARGO_LOADED (khu thủ công: người đã đặt hàng — xe ở trạng thái `CHO_HANG`).
- Lệnh xe không lấy trong `COMMAND_TTL_S` (30 s) sẽ thành EXPIRED.
