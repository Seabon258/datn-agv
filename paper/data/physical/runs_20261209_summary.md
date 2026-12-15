# Physical runs 2026-12-09 (vehicle, new STM32 board, M2 = vehicle rule-based, 1 m straight segment)
Raw per-run summary: `runs_20261209_raw.csv` (from Pi `~/agv/runs/20261209_*`: frames.csv, meta.yaml, img/).
Image brightness = median of grey mean over every 5th stored frame (0-255). No lux meter, no ground truth (no overhead camera).

| Cond | Method | Trips | Valid | Result |
|---|---|---|---|---|
| S1 normal light (brightness ~96) | M2 | 172, 173 (+171 with 60 s wait) | 3 | 3/3 completed 1 m, 0 lost frames; time 6.6, 7.0 s |
| S1 normal light (~97) | M1 | 174, 175, 176 | 3 | 3/3 completed, 0 lost frames; time 6.2, 5.9, 5.9 s |
| DARK, brightness 13-23 | M2 | 158, 160, 161 | 3 | line never detected -> vehicle did not start (NO_LINE_AT_START) |
| DARK, brightness ~75 (mildly dark) | M2 | 163 | 1 | completed 1 m (+ ~30 s wait for a person in front) |
| One paper sheet over line (~10-20 cm) | M2 | 164, 165 | 2 | camera never lost the line (look-ahead ~35 cm bridges the cover) |
| Excluded | M2 | 157, 159, 162, 166, 167, 168, 169, 170 | - | blocked by box/furniture/person, lights changed mid-run, or USB-UART disconnect |
Author decision (2026-12-09): DARK conclusion = when the camera cannot see the line, the vehicle does not start.
| GLARE (torch, ≤ 6.4 % saturated pixels) | M2 | 177, 179 (+178 interrupted, excluded) | 2 | 2/2 completed, 0 lost frames; c min 0.79–0.84 |
| GLARE (torch) | M1 | 180 | 1 | completed 5.9 s, 0 lost frames; c min 0.63 |
| COVER (paper over one edge of tape) | M2 | 181 | 1 | completed 6.0 s, 0 lost frames; c min 0.63 |
| COVER (paper over one edge of tape) | M1 | 182 | 1 | completed (10.0 s incl. ~3 s wait), 0 lost frames; c min 0.49 |
