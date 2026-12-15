# Kịch bản đo sai lệch ngang thật (ground truth) — điền Hình 12 / mục 5.9

Mục tiêu: đo **độc lập với camera và encoder của xe** khoảng cách từ tâm xe tới tâm line trong lúc xe bám line,
để có RMS / max sai lệch thật cho M1 và M2 (xe dùng M2; M3 không chạy trên xe — đã ghi ở Hạn chế).

Cách chính: **điện thoại quay từ trên xuống** + marker ArUco (DICT_5X5_100, ID 60–64 — không trùng số nào với mã trên sa bàn 0–49; xe chỉ đọc 4X4 nên không nhầm
thành mã trạm — đã thử: 5 trang marker không bị bộ dò 4X4 nhận).
Cách dự phòng (nếu không treo được điện thoại): **bút vạch dưới tâm xe** (mục 7).

---

## 1. Các ô thí nghiệm (làm theo thứ tự ưu tiên)

| Ưu tiên | Ô | Điều kiện | M1 | M2 | Ghi chú |
|---|---|---|---|---|---|
| 1 | **P1** | đèn phòng bình thường, line nguyên | 10 | 10 | bắt buộc — đủ để vẽ Hình 12 |
| 2 | **P4** | che ~30 % một mép băng keo bằng giấy (vị trí cố định, chụp ảnh) | 10 | 10 | |
| 3 | **P3** | lóa: đèn pin/đèn bàn chiếu lên gạch bóng cạnh line (cố định chân đèn) | 10 | 10 | lần trước lóa quá nhẹ → chiếu mạnh hơn, gần line hơn |
| 4 | P6 | xuất phát lệch ngang 4 cm | 10 | 10 | đo được độ hội tụ (tùy chọn) |

- 1 lần chạy ≈ 7 s + đặt lại xe ≈ 1 phút → **P1 ≈ 25 phút**, P1+P4+P3 ≈ 1,5 giờ.
- Lần nào hỏng vẫn **ghi lại** (`completion = 0`), không xóa. Lần bị người/vật chen vào thì ghi `excluded` + lý do.
- Thứ tự M1/M2 **xen kẽ theo khối**: khối 1 = M1, M2; khối 2 = M2, M1; … (tránh pin yếu dần chỉ ảnh hưởng 1 phương pháp).

## 2. Chuẩn bị (1 lần)

**Đoạn line**: đoạn **thẳng dài ≥ 1,5 m** (dùng đoạn đã chạy 09/12 nếu đủ). Xe chạy 1,0 m (`--max-dist-m 1.0`),
cần thêm ~0,3 m trước và sau cho khung hình. Không có mã ArUco trạm trong đoạn này.

**Sơ đồ bố trí**: `paper/ground_truth/so_do_bo_tri.png`.

**In marker**: `paper/ground_truth/markers_ground_truth_A4.pdf` — in **100 % (Actual size)**, đo lại cạnh đen:
- ID 61–64 (cạnh 100 mm): dán trên sàn **4 góc** của vùng quay, cách tâm line **≥ 30 cm** về hai bên
  (ngoài tầm camera xe). Ghi lại cạnh đo thật.
- ID 60 (cạnh 80 mm, mũi tên in trên giấy chỉ về mũi xe): dán **nằm phẳng trên nóc xe** (tấm nâng hạ, càng ở vị trí thấp), **tâm marker trùng tâm xe**
  (giữa 4 bánh), cạnh marker song song trục xe. Nếu không trùng được: đo lệch dọc `dx`, lệch ngang `dy` (mm).

**Đo bằng thước** (ghi vào `setup.txt`):
1. Vị trí tâm 4 marker sàn trong hệ toạ độ sàn: gốc = tâm băng keo tại điểm xe bắt đầu, trục x dọc line (hướng xe
   chạy), trục y sang TRÁI. Đo x, y mỗi marker (mm). Dùng 4 vạch ngoài trên tờ giấy để tìm tâm.
2. **Hai điểm tâm băng keo** ở đầu và cuối đoạn (x = 0 và x = 1300 mm): y = ? (nếu line thẳng đúng trục thì = 0).
   Thêm 1 điểm giữa (x ≈ 650) để kiểm tra line có thẳng.
3. Độ cao marker trên xe so với sàn `h_robot` (mm).
4. Độ cao ống kính điện thoại so với sàn `H_cam` (mm) + điểm sàn ngay dưới ống kính (thả dây dọi, dán dấu "+",
   đo x, y của dấu này). Cần để hiệu chỉnh thị sai vì marker trên xe cao hơn sàn.

**Điện thoại**: treo **cao 1,6–2,0 m**, nhìn **thẳng xuống**, ngay trên **giữa đoạn line** (cán chổi + kẹp / giá
treo). Quay **1080p, ≥ 30 fps**, khoá lấy nét/phơi sáng (chạm giữ trên màn hình), **tắt chống rung**
(ổn định điện tử làm méo hình). Kiểm tra trên màn hình: thấy đủ 4 marker sàn + toàn bộ đoạn 1 m.
Tắt đèn flash. Không đổi vị trí điện thoại trong cả phiên — nếu bị chạm vào: dừng, đo lại mục 4, ghi "phiên mới".

## 3. An toàn (theo CLAUDE.md)

- Xe chỉ chạy khi bạn nói "ss". Người đứng gần cầm sẵn lệnh dừng (`touch ~/agv/STOP`).
- Khoảng trống ≥ 1 m quanh đoạn chạy; LiDAR vẫn bật (không dùng `--no-obstacle`).
- Không để chân giá treo / người đứng trong tầm LiDAR phía trước (lần 09/12 nhiều chuyến bị loại vì vật chắn).

## 4. Mỗi lần chạy

1. Đặt xe tại vạch xuất phát (đánh dấu băng keo trên sàn), **thẳng line, tâm xe trên tâm line** (P6: lệch 40 mm
   sang trái, đo bằng thước).
2. Bấm quay video điện thoại (1 video cho cả phiên là được — có thể quay liên tục).
3. **Vỗ tay / giơ tờ giấy ghi số lần** vào khung hình (để tách các lần trong video).
4. Trên Pi:
   ```
   cd ~/agv && python3 line_follow.py --method M2 --max-dist-m 1.0 --no-lift \
       --exp TN3 --cond P1 --note "GT P1 run 3 M2" --measure battery_V=12.4
   ```
   (`--method M1` cho M1; `--cond` = P1 / P3 / P4 / P6; `--note` ghi số lần để khớp với video.)
5. Xe dừng → ghi 1 dòng vào `log_runs.csv` (mục 6): thời gian, completion, có ai chạm vào xe không.
6. Đưa xe về vạch xuất phát.

Pin: đọc điện áp trước mỗi khối (dashboard hoặc log). Pin chưa hiệu chuẩn lại → chỉ ghi để tham khảo.
P3/P4: chụp 1 ảnh bố trí (đèn, giấy che) trước khi chạy, giữ nguyên cả loạt.

## 5. Sau phiên — cần mang về laptop

- Video điện thoại → `paper/data/physical/gt_<ngày>/video/`.
- `setup.txt` + ảnh bố trí.
- `log_runs.csv`.
- Thư mục `~/agv/runs/<ngày>_*` trên Pi (log xe, để lấy completion_time, c, số khung mất line).

Mình sẽ viết `analysis/overhead_track.py`: dò marker từng khung → homography sàn → hiệu chỉnh thị sai
(`H_cam`, `h_robot`) → sai lệch ngang tâm xe so với line mỗi 0,1 s → RMS / max mỗi lần → điền
`data/physical/*.csv` → `analysis/physical.py` vẽ Hình 12.

## 6. Bảng ghi tay (`log_runs.csv`)

```
date,session,block,run_no,scenario,method,start_offset_mm,battery_V,completion,manual_intervention,excluded,video_file,note
2026-12-14,S1,1,1,P1,M1,0,12.5,1,0,,VID_0001.mp4,
```

## 7. Cách dự phòng: bút vạch

Nếu không treo được điện thoại:
- Gắn **bút dạ** dưới gầm xe đúng tâm xe (hoặc phía trước giữa xe, ghi rõ điểm nào), đầu bút chạm nhẹ giấy.
- Trải **giấy A4/giấy khổ lớn** dọc line, dán băng keo giấy cố định; vạch sẵn tâm băng keo bằng thước.
- Sau mỗi lần: đo khoảng cách vạch bút → tâm line **mỗi 10 cm** (11 điểm / 1 m), độ chính xác ±1 mm.
  Mỗi lần dùng 1 tờ giấy mới hoặc bút màu khác.
- Nhược điểm: ma sát bút có thể làm lệch xe chút; chỉ được 11 điểm/lần (không có thời gian thực).
  Phải nêu rõ trong bài: "pen trace, 10 cm spacing, ±1 mm reading".
