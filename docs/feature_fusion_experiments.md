# PROMPT — SENSOR FUSION THÍCH NGHI (CAMERA + ODOMETRY + LIDAR) VÀ BỘ THÍ NGHIỆM ĐÁNH GIÁ

> Cách dùng: lưu vào repo với tên `docs/feature_fusion_experiments.md`, rồi nói với Claude Code:
> "Đọc docs/feature_fusion_experiments.md, THESIS_SCOPE.md và code hiện có. Trình bày thiết kế + kế hoạch cho tôi duyệt, sau đó làm theo pha và điều chỉnh test hiện có cho khớp."

---

## 1. Bối cảnh và mục tiêu

Giảng viên hướng dẫn đề nghị bổ sung **đóng góp thuật toán**: kết hợp cảm biến (sensor fusion) **thích nghi theo độ tin cậy** để robot hoạt động ổn định khi môi trường thay đổi:
- Ánh sáng tốt, camera tin cậy ⇒ tăng trọng số điều khiển từ camera.
- Ánh sáng yếu, line bị che ⇒ giảm trọng số camera, duy trì chuyển động bằng hình học (đường đã nhớ) và odometry/IMU.
- LiDAR (và siêu âm) phát hiện vật cản ⇒ **ưu tiên an toàn**: giảm tốc hoặc dừng.
- Line xuất hiện lại ⇒ **tái bắt line** có kiểm chứng.

Kèm theo là **6 thí nghiệm** có số liệu định lượng để đưa vào báo cáo. Hạn đồ án **20/12/2026**. Hiện trạng (đã có): bám line HSV + PID, máy trạng thái (RECOVERING / FOLLOW_MEMORY / REACQUIRE), LiDAR STOP/SLOW có ưu tiên, odometry từ STM32, MPU6050, ArUco, dashboard + log.

## 2. Thuật toán cần xây (thư viện thuần Python `pi/fusion/`, test được không cần xe)

### 2.1 Độ tin cậy camera `c ∈ [0,1]` mỗi frame (`camera_confidence.py`)
Kết hợp có trọng số (tham số hóa, ghi rõ công thức trong code + báo cáo):
- `c_bands`: tỉ lệ dải ROI tìm thấy line.
- `c_align`: độ thẳng hàng của tâm các dải (phần dư khi fit đường thẳng/cong bậc 2).
- `c_pixels`: tỉ lệ pixel line so với giá trị kỳ vọng (từ hiệu chuẩn), phạt khi quá ít (che khuất) hoặc quá nhiều (nhiễu màu).
- `c_image`: chất lượng ảnh: độ sáng trung bình, độ tương phản, tỉ lệ pixel cháy sáng (lóa) và quá tối.
`c = clip(Σ w_i·c_i)`. Có thêm bản **làm mượt theo thời gian** (EMA). Xuất cả từng thành phần để phân tích.

### 2.2 Bộ lọc Kalman ước lượng vị trí tương đối với line (`line_kf.py`)
- Trạng thái `x = [d, ψ]`: độ lệch ngang so với line (m), góc lệch hướng so với line (rad).
- **Dự đoán** từ odometry/IMU (vx, vy, wz, dt): `d' = d + (vy·cosψ + vx·sinψ)·dt`, `ψ' = ψ + (wz − κ·vx)·dt` (κ = độ cong line từ đường đã nhớ, 0 nếu không biết). Nhiễu quá trình Q tăng khi đi ngang (mecanum trượt).
- **Cập nhật** từ camera (đổi sang mét bằng homography): `z = [d_cam, ψ_cam]`, nhiễu đo **R = R0 / max(c, c_min)**. c thấp ⇒ R lớn ⇒ ít tin camera.
- **Cổng kiểm chứng (gating)**: khoảng cách Mahalanobis > ngưỡng ⇒ loại phép đo (chống nhận nhầm bóng, vết bẩn).
- Xuất: ước lượng, hiệp phương sai P, innovation, cờ "đo bị loại".

### 2.3 Bộ điều khiển và chọn tốc độ thích nghi (`adaptive_controller.py`)
- Điều khiển dùng **ước lượng Kalman** thay cho lỗi camera thô: `wz = PID(d̂, ψ̂)` (giữ được chế độ cũ để so sánh).
- Tốc độ: `v = v_max · g(c) · h(σ_d)`. g tăng theo độ tin cậy; h giảm khi độ bất định ngang σ_d = √P[0,0] tăng. σ_d > `sigma_stop` ⇒ dừng (LOST).
- **Trọng tài an toàn** (không trộn vào trung bình): LiDAR/siêu âm STOP ⇒ v = 0; SLOW ⇒ v = min(v, v_slow); dữ liệu cảm biến cũ ⇒ dừng. Lớp này luôn thắng.

### 2.4 Tái bắt line (`reacquisition.py`)
Điều kiện quay lại tin camera: `c ≥ c_reacq` liên tục N frame **và** phép đo nằm trong cổng Mahalanobis của dự đoán. Khi tái bắt: reset P vừa phải, không nhảy lệnh điều khiển (ramp). Ghi sự kiện + thời gian tái bắt.

### 2.5 Ba phương pháp để so sánh (bắt buộc có cờ chọn khi chạy)
- **M1 – Baseline:** PID trên lỗi camera thô (dừng khi mất line).
- **M2 – Luật:** máy trạng thái hiện có (RECOVERING / FOLLOW_MEMORY / REACQUIRE).
- **M3 – Fusion thích nghi:** 2.1 → 2.4.
Cùng tham số PID, cùng tốc độ tối đa, cùng tuyến để so sánh công bằng.

## 3. Hạ tầng ghi log và ground truth (làm trước khi chạy thí nghiệm)

- **Logger** (`pi/eval/recorder.py`): mỗi lần chạy lưu thư mục `runs/<ngày>_<thí nghiệm>_<điều kiện>_<phương pháp>/`: ảnh (JPEG, có thể lấy mẫu 10 Hz), CSV timestamp gồm odometry, IMU, scan tóm tắt, siêu âm, c và các thành phần, ước lượng KF, lệnh điều khiển, state, sự kiện, FPS, thời gian xử lý/frame, nhiệt độ CPU, điện áp pin; và `meta.yaml` (điều kiện: lux, tải, tốc độ, vật cản, phương pháp, ghi chú).
- **Chạy lại offline** (`pi/eval/replay.py`): chạy M1/M2/M3 trên cùng dữ liệu đã ghi để so sánh phần nhận diện/ước lượng mà không cần chạy xe lại.
- **Công cụ gán nhãn ground truth** (`pi/eval/label_line.py`): mở frame, click tâm line ở 1–2 dòng ảnh (hoặc "không có line"), lưu CSV; đổi ra cm bằng homography. Chọn ngẫu nhiên 50–100 frame mỗi điều kiện.
- **Đo thực tế:** ghi rõ trong hướng dẫn: đo lux bằng app/máy đo, đo khoảng cách bằng thước, đo sai số dừng bằng thước, khoảng cách an toàn tối thiểu bằng thước hoặc từ scan.
- **Phân tích** (`pi/eval/analyze.py`): sinh bảng (trung bình, độ lệch chuẩn, min/max, khoảng tin cậy 95%) + biểu đồ PNG vào `report_assets/expN/`. **Không bịa số liệu**: chưa đo thì ghi "chưa đo".

## 4. Thiết kế thí nghiệm (điều chỉnh cho khả thi với 1 robot và hạn 20/12)

### TN1 — Nhận diện line của camera
Điều kiện: E1 500–700 lux · E2 100–200 lux · E3 1000–1500 lux · E4 bóng đổ · E5 che 20–30% · E6 đoạn cong/góc 90° · E7 1–2 loại nền khác (giấy màu/hoa văn đặt dưới line).
Mỗi điều kiện ≥ 3 lần chạy + 50–100 frame có nhãn.
Chỉ số: độ chính xác phát hiện (%, so nhãn), sai số vị trí ngang (cm), thời gian xử lý (ms/frame), FPS, tỉ lệ mất line (%), **phân bố c** theo điều kiện (để chứng minh c phản ánh đúng chất lượng).

### TN2 — Phát hiện vật cản của LiDAR (bổ sung siêu âm)
Vật: thùng carton, pallet (mô hình), chân kệ, vật thấp, người, vật di chuyển ngang.
Khoảng cách 0.2 / 0.5 / 1.0 / 1.5 / 2.0 m; góc 0°, ±30°, ±60° (±60° nằm ngoài vùng lọc phía trước — ghi nhận là giới hạn thiết kế); đứng yên và chuyển động; 2–3 mức tốc độ xe.
Chỉ số: detection rate, false positive rate, false negative rate (%), sai số khoảng cách (cm), độ trễ phát hiện (ms, từ log), khoảng cách an toàn tối thiểu (cm).
So sánh **LiDAR / siêu âm / LiDAR + siêu âm** (đặc biệt với vật thấp, vật đen/bóng).

### TN3 — So sánh phương pháp bám line (TRỌNG TÂM ĐÓNG GÓP)
M1 vs M2 vs M3 trên cùng tuyến (thẳng + cong + góc 90°), 2 mức tốc độ, ≥ 5 lần/cấu hình.
Chỉ số: RMS & max sai số ngang (cm), % thời gian < 3 cm (cam kết C1), số lần mất line, thời gian hoàn thành, độ mượt lệnh (tổng |Δwz|).

### TN4 — Thích nghi khi cảm biến suy giảm
Giảm sáng (E2), lóa (E3), che 30% line, line gãy 5/10/20 cm, che một phần ống kính, thêm nhiễu odometry (đi ngang).
So M1/M2/M3. Chỉ số: tỉ lệ đi hết tuyến, số lần dừng do LOST, sai số ngang trong và sau vùng suy giảm, **thời gian tái bắt line**, số lần tái bắt sai.

### TN5 — Vận hành kho
T1 không vật cản (thời gian hoàn thành) · T2 vật cản cố định (tỉ lệ thành công: dừng chờ, hoặc né nếu đã có tính năng né) · T3 người cắt ngang (thời gian phản ứng) · T5 vật cản bất ngờ (khoảng cách dừng) · T6 có tải: **0%, 50%, 100% tải thiết kế** (độ lệch quỹ đạo, tỉ lệ hoàn thành).
**T4 (hai robot tại giao lộ) không thực hiện được vì chỉ có 1 robot ⇒ đưa vào "hướng phát triển"**; có thể thay bằng "hai vật cản liên tiếp".
Chỉ số: tỉ lệ thành công, tỉ lệ va chạm, khoảng cách an toàn tối thiểu, thời gian nhiệm vụ trung bình, độ lệch quỹ đạo, ảnh hưởng tải lên độ chính xác bám line.

### TN6 — Vận hành liên tục
1 giờ (mục tiêu 2 giờ nếu pin cho phép), 30–50 chu kỳ vận chuyển, các mức tải.
Theo dõi: nhiệt độ CPU (log tự động), nhiệt độ động cơ (đo bằng nhiệt kế hồng ngoại mỗi 10 phút, nhập tay vào dashboard), điện áp pin, số lần mất line / lỗi cảm biến / dừng khẩn cấp / mất kết nối, MTBF đơn giản.

## 5. Điều chỉnh test hiện có (agent phải làm)
1. Rà soát `pi/tests`, `docs/08_test_plan.md` (nếu có), `DEMO_PLAN.md`: thêm mục TN1–TN6, ánh xạ mỗi TN với cam kết C1–C10 và thuật toán liên quan.
2. Bổ sung **pytest offline**: camera_confidence (ảnh tổng hợp sáng/tối/lóa/che), line_kf (hội tụ, R tăng khi c thấp, gating loại outlier, dự đoán khi mất đo), adaptive_controller (v giảm theo c và σ, an toàn luôn thắng), reacquisition (không tái bắt nhầm vệt giả), so sánh M1/M2/M3 trên chuỗi dữ liệu giả có đoạn suy giảm.
3. Viết `docs/experiment_protocol.md`: quy trình từng thí nghiệm (chuẩn bị, bố trí, số lần, cách đo, lệnh chạy, file log sinh ra, checklist an toàn).
4. Thêm cấu hình `config/experiments.yaml` (danh sách điều kiện, số lần lặp) để `recorder` và `analyze` dùng chung.
5. Dashboard: thêm trang/khối "Thí nghiệm": chọn TN + điều kiện + phương pháp, bắt đầu/kết thúc ghi, nhập số đo tay (lux, khoảng cách dừng, nhiệt độ động cơ).

## 6. Tham số (thêm vào config, không hard-code)
`conf_weights: {bands: 0.35, align: 0.25, pixels: 0.2, image: 0.2}` · `conf_ema_alpha: 0.3` · `c_min: 0.05` · `c_reacq: 0.6` · `reacq_frames: 5` · `kf_R0: [0.0004, 0.004]` · `kf_Q: [...]` · `kf_Q_strafe_scale: 3.0` · `gate_chi2: 9.21` · `sigma_stop_m: 0.05` · `v_max` · `v_slow` · `method: M3`.

## 7. Thứ tự làm (mỗi pha xong: tóm tắt, lệnh test, việc chủ dự án làm trên xe, rồi dừng hỏi)
P1 Logger + replay + gán nhãn + analyze (cần cho mọi TN) → P2 camera_confidence + TN1 offline → P3 Kalman + controller + reacquisition (pytest) → P4 cờ M1/M2/M3 trên xe + TN3, TN4 → P5 TN2 (LiDAR + siêu âm) → P6 TN5 → P7 TN6 + tổng hợp bảng/biểu đồ cho báo cáo.
Nếu thiếu thời gian trước 20/12: ưu tiên P1 → P3 → TN3 → TN4 → TN1 → TN2; TN5 rút còn T1, T3, T6; TN6 chạy 1 giờ.

## 8. Luật
- An toàn luôn thắng fusion: không có trọng số nào làm yếu lệnh STOP; thiếu dữ liệu ⇒ dừng.
- Không bịa số liệu; mọi bảng sinh từ log thật, ghi số lần lặp và điều kiện.
- Không tự chạy lệnh làm xe di chuyển; đưa lệnh và checklist cho chủ dự án.
- Thuật toán viết dạng thư viện thuần, có docstring công thức để chép vào chương "Thuật toán" của báo cáo.
- Giải thích tiếng Việt, code và tên biến tiếng Anh.
