# Physical experiment protocol (Group B, scenarios P1–P6)

Status 2026-12-09: **no Group B data exist**. This protocol and `analysis/physical.py` are ready; once
`data/physical/*.csv` are filled (same columns as `data/physical/TEMPLATE.csv`), run
`python3 analysis/physical.py` and rebuild the manuscript.

Safety: follow the repository rules — wheels-off-ground check after any code change, the robot moves only when the
operator says "ss"; LiDAR safety layer active; manual stop (`touch ~/agv/STOP`) ready; clear area ≥ 1 m around the
route for P5/P6.

## 1. Number of runs
- Target: **10 runs per method per scenario** (the minimum stated in Section 4.3.1). 20 runs are preferable but
  are optional. The v1 note proposing "20 runs × 5 conditions = 100 runs per method" is replaced by this rule.
- The manuscript reports **exactly the number of rows present in the CSV**; failed runs are kept
  (`completion = 0`), never deleted.
- P5: 10 runs per method **for each gap length** (5, 10, 20 cm; column `gap_cm`).

## 2. Order of methods (randomised, balanced)
Within each session, run the three methods in blocks of three; the order inside each block is a random permutation
(e.g. `python3 -c "import random; random.seed(<session no.>); print([random.sample(['M1','M2a','M3'],3) for _ in range(10)])"`).
Record `order_in_session`. Record battery voltage before every run (`battery_V`; note the voltage divider is not
re-calibrated after the circuit repair, so report it as an indicative reading).

## 3. Scenarios
| Code | Set-up | Extra measurement |
|---|---|---|
| P1 | intact line, normal room light | lux at 3 points along the route (mean in `lux`) |
| P2 | lights reduced | lux (lux meter, not qualitative) |
| P3 | glossy sheet / lamp creating a reflection next to the line | photo of the set-up |
| P4 | ≈ 30 % of the line covered (paper strips), positions fixed | covered length / total length |
| P5 | removable 5 / 10 / 20 cm gap | `gap_cm`, `reacq_time` |
| P6 | start 4 cm lateral offset or commanded strafe before the line | offset used |

M1 stops at the first missing frame by design: in P2–P5 a stop counts as `completion = 0`.
M3 on the vehicle: run `line_follow.py --method M3 --vmax 0.25 …`; M2a in this paper is a simulation-only
approximation — on the vehicle the comparison is with the vehicle's rule-based M2 (`--method M1|M2`); report it as
"M2 (vehicle)" and state the difference.

## 4. Ground truth (independent of the robot's camera and odometry)
Preferred: overhead camera (≥ 1080p, ≥ 30 fps) above the test segment, two coloured markers on the vehicle
centreline, floor calibrated with a checkerboard (≥ 4 reference points measured with a tape). Lateral error =
signed distance of the vehicle reference point to the line centre in the overhead image, sampled at 10 Hz.
Fallback: chalk/pen trace of the vehicle centre (marker pen under the chassis) measured every 10 cm with a ruler;
report the resolution (10 cm spacing, ±1 mm reading).

## 5. Columns (`data/physical/*.csv`)
`rms_err_ground_truth`, `max_err` in mm (ground truth); `completion` 0/1; `completion_time` s; `reacq_time` s from
line reappearance (overhead video) to the robot's TRACKING state (robot log); `false_accept` / `false_reject` =
counts of camera measurements accepted on a non-line feature / rejected while on the line (from the robot log
`kf_rejected` + manual labelling with `pi/eval/label_line.py`); `manual_intervention` 0/1.

## 6. Synchronised logs to keep
`pi/eval/recorder.py` output for every run (frames, raw camera error, c, EKF state + covariance, encoders, IMU,
commands, LiDAR state, timestamps) + overhead video, file names containing `run_id`.
