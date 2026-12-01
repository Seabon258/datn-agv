# Quy trình thí nghiệm (TN3, TN4 — so sánh M1 / M2 / M3)

Tài liệu đi kèm `docs/feature_fusion_experiments.md`. Mọi số liệu trong báo cáo phải sinh từ log thật trong `~/agv/runs/`.
Chưa đo thì ghi "chưa đo". **Chỉ chạy xe khi người vận hành có mặt và sẵn sàng bấm dừng.**

## 0. Ba phương pháp

| Mã | Bám line | Mất line |
|---|---|---|
| **M1** baseline | PID trên lỗi camera thô | **Dừng ngay**, chuyến = `LINE_LOST` |
| **M2** luật (mặc định) | PID + điều tốc hiện tại | Chạy thêm ở cuối line / bộ nhớ đường / nhìn quanh / xoay tìm |
| **M3** fusion | Kalman `[d, ψ, κ]` + độ tin cậy camera c + điều khiển thích nghi | Chạy theo dự đoán tối đa 30 cm (chậm dần theo σ_d) → LOST: dừng chờ tái bắt 5 s → phục hồi như M2 |

Cả ba dùng **chung**: ngã rẽ (APPROACH/CREEP/TURN), vào trạm, né vật, an toàn LiDAR, tốc độ tối đa (`--vmax`).
M3 chỉ thay phần bám line trong FOLLOW. Tham số: `pi/config.yaml` mục `fusion:`.

## 1. Chuẩn bị (mỗi buổi đo)

1. Sạc pin. Ghi điện áp đầu buổi.
2. Lau camera; xe đặt đúng trên line ở điểm xuất phát, mũi xe hướng theo tuyến.
3. Đo **lux** tại 3 điểm trên tuyến (đầu / giữa / vùng suy giảm) bằng app hoặc máy đo lux, đặt máy nằm ngang trên sàn. Lấy trung bình.
4. Càng nâng ở đáy (`lift`), không chở hàng (trừ khi TN yêu cầu).
5. Trên Pi: `cd ~/agv && python3 main.py`, rồi gõ `progress TN3` để xem còn thiếu bao nhiêu lần chạy.
6. Checklist an toàn: không có người trong vùng xe chạy, vùng quay đầu trống, đường thoát khi xe lệch line, người vận hành cầm laptop ở chế độ gõ `stop`.

## 2. TN3 — So sánh bám line (trọng tâm)

**Tuyến**: một tuyến cố định có đoạn thẳng, đoạn cong (nếu có thì R ≥ 60 cm) và 1 góc 90°, dài ≥ 3 m. Đánh dấu điểm xuất phát bằng băng keo.
Đặt tuyến đến 1 trạm, ví dụ `--dest ZONE_A`, hoặc chạy hết line.

**Điều kiện** (`experiments.yaml`): S1 chậm, S2 nhanh. Đề xuất `--vmax 2500` cho S1 (~16 cm/s) và `--vmax 4000` cho S2 (~25 cm/s).

**Mỗi lần chạy** (5 lần cho mỗi phương pháp × điều kiện, **xen kẽ** M1→M2→M3→M1… để ánh sáng / pin không thiên vị):

```
exp TN3 S1 M1 lux=520 --vmax 2500 --dest ZONE_A
exp TN3 S1 M2 lux=520 --vmax 2500 --dest ZONE_A
exp TN3 S1 M3 lux=520 --vmax 2500 --dest ZONE_A
```

Sau mỗi lần: đặt xe lại đúng vạch xuất phát. Nếu có số đo tay (vd sai số dừng), ghi ngay bằng `measure stop_error_mm=12`.

**Chỉ số**: RMS và max sai số ngang (cm), % thời gian < 3 cm (C1), số lần mất line, thời gian hoàn thành, độ mượt Σ|Δwz|.
Sai số ngang lấy từ nhãn tay (`eval/label_line.py`, 60 khung / điều kiện) và từ `g_offset_mm` (camera, có nhiễu).

## 3. TN4 — Thích nghi khi cảm biến suy giảm

Dùng tuyến thẳng ≥ 2,5 m, vùng suy giảm bắt đầu **1,2 m** sau điểm xuất phát (ghi `degrade_start_m=1.2`).

| Mã | Cách tạo | Ghi thêm |
|---|---|---|
| DARK | che đèn / tắt đèn vùng giữa, đo lux tại vùng tối (mục tiêu 100–200 lux) | `lux=` (tại vùng tối) |
| GLARE | đèn pin / đèn bàn chiếu xiên xuống sàn bóng tạo vệt lóa trên line | `lux=` (tại vệt lóa) |
| COVER30 | dán giấy cùng màu sàn che ~30 % bề rộng line, dài 20 cm | `degrade_len_cm=20` |
| GAP5 / GAP10 / GAP20 | bóc / che hẳn line 5 / 10 / 20 cm | `degrade_len_cm=` |
| LENS | dán băng keo trong mờ che ~1/3 dưới ống kính (gỡ ngay sau lần chạy) | — |
| STRAFE | chưa có kịch bản chạy thật an toàn — **bỏ qua trên xe**, chỉ có trong mô phỏng | — |

Mỗi điều kiện × M1/M2/M3 × **3 lần**:

```
exp TN4 GAP20 M3 degrade_start_m=1.2 degrade_len_cm=20 lux=520 --vmax 2500
```

**Chỉ số**: tỉ lệ đi hết tuyến, số lần dừng LOST, sai số ngang trong và sau vùng suy giảm, **thời gian tái bắt** (sự kiện `M3 reacquired <giây>` trong log; M1/M2 tính từ cuối vùng suy giảm tới khung thấy line đầu tiên), số lần tái bắt sai.

## 4. Sau khi đo

Trên laptop:
```
bash pi/tools/lay_database.sh                     # lấy DB về (nếu cần)
scp -r nhom6@192.168.29.51:agv/runs ~/Downloads/agv_runs
cd pi && python3 -m eval.label_line ~/Downloads/agv_runs/<lan_chay>     # gán nhãn ground truth
python3 -m eval.replay ~/Downloads/agv_runs/<lan_chay> --pipe kalman    # (tùy chọn) M3 ngoài vòng trên cùng dữ liệu
python3 -m eval.analyze TN3 --runs ~/Downloads/agv_runs --out report_assets/exp3
```
Bảng (trung bình, độ lệch chuẩn, min/max, KTC 95 %) và biểu đồ PNG nằm ở `report_assets/expN/`.

## 5. Mô phỏng (không thay thí nghiệm thật)

- `python3 -m fusion.sim_fusion --config config.yaml [--speed 0.15]`: so sánh M1 / M2a (bản xấp xỉ M2) / M3 trên mô hình động học + mô hình camera tự đặt, 9 điều kiện. Dùng để **minh họa thiết kế** trong chương thuật toán, ghi rõ "mô phỏng".
- `python3 sim_world.py <thư_mục> gap --method M3`: chạy nguyên `line_follow.py` với camera/LiDAR/STM32 giả, kiểm tra logic trước khi lên xe.
