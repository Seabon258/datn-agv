# PROGRESS — Manuscript v2 (Confidence-Aware Adaptive Visual Line Tracking)

Root: `/home/bon/datn/paper/`. Source manuscript: `/home/bon/datn/Manuscript v1.docx` (never modified; md5 8cb90810ba5330cca7de8b987c10d7ea).
Code commit at start: `df5a1aa` (branch `cap-nhat-20261204`).

## Checklist
- [x] Stage 0 — survey
- [ ] Stage 1 — technical/format fixes, references → `Manuscript_v2.docx`
- [ ] Stage 2 — simulation Group A
- [ ] Stage 3 — ablation + sensitivity
- [ ] Stage 4 — offline replay (confidence, false-line rejection, timing)
- [ ] Stage 5 — physical template/protocol/script
- [ ] Stage 6 — figures
- [ ] Stage 7 — writing
- [ ] Stage 8 — final checks

## Stage 0 — Survey (2026-12-09)

### Code inventory (relevant to the paper)
| Item | Path | Notes |
|---|---|---|
| Closed-loop simulator | `pi/fusion/sim_fusion.py` | 4.7 m route (straight 1 m, left arc R 0.8 m 60°, straight, right arc, straight). **Measurement-level** simulator: it does NOT render images; camera confidence `c` and detection probability are drawn per condition from fixed distributions (`CONDITIONS`). Degraded zone starts at s = 1.6 m, length 0.6 m (GAPx: x). Fake detections: 6–12 cm lateral offset, c ≈ 0.70, 5–20 frames. 30 Hz, 1-cycle delay, wheel scale error N(0, 3 %), gyro bias N(0, 0.5°/s). Run: `python3 -m fusion.sim_fusion --config config.yaml --seeds 10 [--speed 0.15] [--csv]`. |
| Methods | `pi/fusion/methods.py` | M1, M2a, M3 share the same `AdaptiveController` (state feedback k_d = wn²/v, k_psi = 2ζwn). M1: raw camera, stops at first missing frame. M2a: raw camera, odometry dead-reckoning ≤ 0.30 m after loss (approximation of the on-vehicle rule-based M2 state machine). M3: confidence + EKF + reacquisition + speed adaptation. |
| EKF | `pi/fusion/line_kf.py` | x = [d, ψ, κ], R = R0 / max(c, 0.05)^2 (exponent 2, manuscript writes c²), gating χ² 9.21, Joseph form. |
| Controller | `pi/fusion/adaptive_controller.py` | includes approach-angle limit `psi_ref_max_deg = 10` (added 2026-12-08 after on-vehicle trip 135) — **not described in Manuscript v1**. |
| Reacquisition | `pi/fusion/reacquisition.py` | TRACKING/DEGRADED, c_use 0.1, c_reacq 0.6, 5 points, reinit 45 frames. |
| Camera confidence | `pi/fusion/camera_confidence.py` | 4 components, weights 0.35/0.25/0.2/0.2, EMA 0.3. |
| Offline replay | `pi/eval/replay.py` | `python3 -m eval.replay <video> --pipe confidence|kalman|detector --step 3`. |
| Floor calibration | `pi/ground_calib.json` | 237 points, rms 1.995 mm, date 2026-11-23 (the calibration that was used in all recorded trips). |
| Parameters | `pi/config.yaml` section `fusion:` | `tape_width_mm` is now 46 (physical tape, measured 2026-12-08); Manuscript v1 says 34 mm. |
| On-vehicle data | Pi `~/agv/videos/raw/trip_NNNN_raw.avi` (trips 97–152, 1.3 GB), laptop `videos/raw/` (old trips 15–68), Pi `~/agv/agv.db`, `~/agv/runs/` (TN2 runs, M2) | No M1/M2a/M3 comparison on the vehicle with independent ground truth exists. M3 was tried on the vehicle (trips 135, 136, 138, 141, 2026-12-08) and oscillated / lost the line; the authors decided to keep M2 on the vehicle. |
| Physical data | `data/physical/*.csv` | does not exist. |
| Journal style | `journal_style.txt` | does not exist → IEEE style. |

### Manuscript v1 structure
Vietnamese notes (paras 0–55, incl. duplicate ablation table), title, Vietnamese title, authors, Sections 1–6 (headings use mixed Heading1/2/3), placeholders for Fig. 1–22 and Tables 9–15, Section 5 empty, 5.8.4/6 are Vietnamese bullets, References empty, DOIs inline as URLs. One embedded image (Fig. 2, Vietnamese labels).

### Tooling constraints
- No pandoc (binary download was blocked) → the manuscript is edited directly at XML level by `analysis/build_manuscript.py` (lxml), preserving the original OMML equations.
- LibreOffice is available for PDF rendering.

## Stage 1 — Technical and format fixes (2026-12-09) ✔
Script: `analysis/build_manuscript.py` (+ `analysis/docxlib.py`, `analysis/content.py`) rebuilds `Manuscript_v2.docx`
from v1 on every run; equation numbers and citation numbers are resolved automatically at build time
(`results/build_index.json`).

Done
- Removed v1 paragraphs 0–55 (Vietnamese notes "Nội dung cần bổ sung" 1–3 and the duplicated ablation table), the
  Vietnamese title, the highlighted notes in captions ("Vẽ lại từ Hình 3.2", "Hình 2.1 và bổ sung vị trí cảm biến",
  "Vẽ mới từ phương trình (1)–(4)", "Ảnh camera, tọa độ pixel …"), and the Vietnamese to-do list at the start of
  Section 5. They are recorded below as tasks.
- Section references: Introduction roadmap now 2 = system, 3 = method, 4 = setup, 5 = results, 6 = conclusion;
  2.6 "Section 4" → "Section 5"; 2.5 "described in Section 3" → "Section 3.2".
- All 46 display equations numbered continuously (1)–(46) with a centred/right-tab layout; Algorithm 1 now refers
  to (18) (confidence fusion). Eq. (10) rebuilt (v1 OMML was malformed and missing ")"); Eq. (12) now starts with
  `z_k =`; the duplicated state/prediction/Jacobian/measurement equations in 3.2 were removed and replaced by
  references to (9)–(12). The 3.3 first sentence is separated from the linearised dynamics (now Eq. (30)).
  The e_max equation index typo `e_k(k)` → `e_y(k)`. The ω limits equation rebuilt with units.
- Symbols: decimal commas → points; capital Κ → κ; "r_0 and r_0" → "r and r_0"; redundant parentheses around
  u, v, g, Y, ω, X(v), s(v), u_0, a_i, b_i, D, N_CPR, θ, q_κ, c_k removed; state symbol X_k → x_k;
  "-" in math → true minus sign; Table 4 "curvature coefficient q_ψ" corrected to q_κ.
- Added (technical correctness, matches the code that produced every result): the approach-angle limit
  ψ_ref,max = 10° (Eq. (33), `adaptive_controller.py`), ρ = 0.4 and ψ_full = 30°, k_i = 0, v_floor = 0.05 m/s,
  ε = c_min² with c_min = 0.05. Tables 3 and 4 rebuilt with these values.
- Tape width: Table 5 / Section 4.3.1 "approximately 34 mm" → 46 mm (physical, measured by the authors on
  2026-12-08). The confidence parameter W_tape stays 34 mm (value used in all reported runs), see decision D2.
- Faculty name unified: **"Faculty of Electronics Technology"** (affiliation already used it; Acknowledgement said
  "Faculty of Electronic Engineering"). Chosen because it is the English name IUH uses for Khoa Công nghệ Điện tử
  (fet.iuh.edu.vn) — authors please confirm. "Scholaryly" → "Scholarly".
- Headings: Heading 1 = "N.", Heading 2 = "N.M.", Heading 3 = "N.M.K." (v1 mixed Heading1/2/3 arbitrarily);
  new Caption style for every Fig./Table caption; "Algorithm 1" is a caption, not a heading. Body font Times New Roman.
- References: 25 DOIs found in v1 (no `?utm_source=chatgpt.com` remains: it was only in hyperlink targets, which are
  gone). Each DOI queried on Crossref (raw answers in `data/crossref/`) → `results/reference_check.csv`.
  19 kept and numbered in order of appearance (IEEE style; no `journal_style.txt`), 6 replaced by `[[TODO-REF]]`:
  - 10.3390/app12147112 → concrete piles (unrelated)
  - 10.3390/s22145243 → traffic-data GAN (unrelated)
  - 10.1016/j.robot.2021.103798 → deformable-object manipulation (unrelated)
  - 10.3390/app12168055 → ESR of human fingernails (unrelated)
  - 10.1109/ACCESS.2022.3171845 and 10.1007/s10846-023-01889-4 → no DOI record (doi.org 404)
  - partial matches kept: 10.1088/1361-6501/acd1a4 (visual SLAM; kept only for "camera-based approaches provide
    richer spatial information", removed from "vision-based line detection"), 10.7736/JKSPE.020.098 (no abstract),
    10.1080/01691864.2025.2497414 ("iterated ESKF" detail not verifiable from metadata).

Tasks moved from the removed notes
- Figures: Fig. 1 redraw from thesis Fig. 3.2 (system architecture); Fig. 2 = thesis Fig. 2.1 + sensor positions
  (v1 image has Vietnamese labels → redraw in English); Fig. 3 new from Eqs. (1)–(4) (camera image, pixel
  coordinates, floor transform, fitted line, d_cam, ψ_cam).
- Evidence still required (v1 Section 5 note): M1/M2a/M3 table for nine simulated conditions; confidence plot by
  line state; false-measurement rejection statistics; honest NORMAL/STRAFE analysis; physical P1, P2, P3, P5, P6
  with independent ground truth, recovery time, completion rate, completion time; ablation A1–A5; sensitivity of
  confidence and EKF parameters; computational overhead of M3 vs M2a.
- v1 note on physical repetitions (20 runs × 5 conditions per method, "100 runs") conflicts with 4.3.1 ("at least 10,
  20 preferable") → resolved in Stage 5 (use the number of runs actually in the data).

Problems found that need the authors (see "Decisions to confirm" at the end)
- D1. Group B (physical): no M1/M2a/M3 comparison with independent ground truth exists. M3 was tried on the vehicle
  (trips 135, 136, 138, 141, 2026-12-08): it oscillated / lost the line; the team kept M2 on the vehicle. Should
  5.8.4 Limitations state this explicitly? (recommended: yes, honestly).
- D2. W_tape = 34 mm vs physical 46 mm (34 mm compensates the lateral-scale error of the 23/11 floor calibration;
  that calibration's 2.0 mm RMS is a fit residual, not accuracy: a static check on 08/12 found ~12 cm longitudinal and
  −31 % lateral error). Confirm the wording in 3.1 / Table 3 and whether 2.2 must mention it.
- D3. ψ_ref,max = 10° was added to M3 after trip 135 (08/12); all simulations use the current code incl. this limit.
- D4. Faculty name "Faculty of Electronics Technology".

## Stage 2 — Simulation Group A ✔ (2026-12-09)
- `pi/fusion/sim_fusion.py` + metrics fake_frames / fake_rejected / true_frames / true_rejected / step_us;
  `pi/fusion/methods.py` flag `use_confidence` (default True). Behaviour unchanged, `pytest` 113 passed. Not committed.
- `analysis/run_sim.py main|traces` → `results/sim/runs_v025.csv`, `runs_v015.csv` (270 runs each), `traces/`.
- `analysis/stats_sim.py` → `results/sim/summary_v0*.csv`, `tests_v0*.csv`, `results/sim_stats.json`
  (mean, SD, 95 % CI, Shapiro–Wilk → paired t (d_z) or Wilcoxon (rank-biserial r), I_RMS).
- `analysis/diag_normal_strafe.py` → `results/sim/diag_normal_strafe.json` (why M3 loses in NORMAL/STRAFE).
Key findings (0.25 m/s, 10 paired seeds): M3 worse than M2a in NORMAL (I = −5.8 %) and STRAFE (−12.6 %); better in
GLARE (+15.3 %), GAP10 (+6.5 %), GAP20 (+34.2 %); no significant difference in DARK, COVER30, GAP5, LENS.
M3 used 0 of 29.8 fake frames per GLARE run (M2a used 19.1 of 19.1). J_ω 3–3.4× lower for M3. DARK: M3 completion
time 27.0 s vs 20.1 s (speed adaptation). M1 stops at the first missing frame → 0 % completion in all degraded
conditions; its RMS covers only the travelled part (not comparable).
Mechanism: in NORMAL the EKF estimate is 3× more accurate than the raw camera (1.0 vs 3.0 mm) but the tracking
error is dominated by the steady curve offset v²κ/ω_n² ≈ 19.5 mm common to all methods; in STRAFE the unmodelled
lateral slip (odometry reports v_y ≈ 0) biases the EKF by −4.7 mm with 0.13 s lag inside the slip zone.

## Stage 3 — Ablation and sensitivity ✔ (2026-12-09)
- Ablation A1–A5 = M3 code path switched only by configuration (`ABLATION` in `analysis/run_sim.py`):
  A1 c≡1 + R=R0 (no gating) + no speed adaptation + unverified reacquisition (1 frame); A2 adds confidence handling;
  A3 adds adaptive R + gating; A4 adds speed adaptation; A5 = M3. → `results/ablation/runs.csv`, `summary.csv`, `tests.csv`.
  Notable: in DARK, A4 (no verified reacquisition) has lower RMS (10.73 mm) than A5 (13.26 mm) — verification delays
  acceptance of genuine low-confidence measurements; it pays off only when false measurements exist (GLARE:
  A4 used 20.9/26.8 fakes, A5 0/29.8). A1 = A2 except DARK (c_use rarely binding).
- Sensitivity one-at-a-time ×{0.5, 0.8, 1.2, 1.5} of γ, c_reacq, n_good, ω_n, ζ on NORMAL/GLARE/GAP20/STRAFE →
  `results/sensitivity/runs.csv`, `summary.csv`. ω_n dominates (RMS ∝ ~1/ω_n², J_ω rises); γ = 4.6 breaks STRAFE
  (completion 0.9, RMS 25.4 mm). Confidence weights and α cannot be varied in the simulator (c is synthetic) → done
  on replay: `results/sensitivity/confidence_replay_tape34.csv`.

## Stage 4 — Offline replay ✔ partially (2026-12-09)
- `analysis/replay_all.py run|stats --tape 34|46` on 54 trips (laptop copies: 19 original AVI, trips 23–68; 35
  H.264 MP4 re-encodes, trips 77–112; Pi offline so the original AVIs of 77–152 could not be used) →
  `results/replay/tape34/*.csv`, `stats_tape34.json`, `per_trip_tape34.csv` (and tape46).
  Pooled: c median 0.875 when the detector finds the line (n = 18 019 frames), 0.159 when not (n = 14 403), AUC 0.991.
  Trip 108: 0.897 / 0.155 (v1 quoted 0.65 / 0.15 — the found-median differs; likely causes: detector HSV threshold
  changed on 2026-12-01 evening, lossy MP4, step 3 sampling). Trip 105: line found in 95.8 % (v1: 98 %), c 0.275 (v1 ≈ 0.27).
  Detector labels are operational, not ground truth (no manual labels exist).
- False-line rejection on real video: **no recordings with deliberate distractors** → `[[TODO-DATA]]`;
  `analysis/false_line_eval.py` ready (uses `pi/eval/label_line.py` + `eval.replay --pipe kalman`).
- Timing: laptop only (`results/replay/laptop_timing_trip108.json`: detector 0.40 ms, confidence 0.32 ms,
  EKF+controller 0.076 ms median). The "3.2 ms on the Pi" of v1 has no log file → `[[TODO-DATA]]`;
  `analysis/pi_timing.py` ready to run on the Pi.
- Note: replay uses the CURRENT detector configuration (`pi/config.yaml line:`), not necessarily the one active in
  older trips.

## Stage 5 — Physical (Group B) templates ✔ (2026-12-09)
- `data/physical/TEMPLATE.csv`, `PHYSICAL_PROTOCOL.md` (10 runs/method/scenario, randomised blocks, overhead camera
  ground truth), `analysis/physical.py` (tested: no data → `results/physical/stats.json` = no data). Section 5 keeps
  `[[TODO-DATA]]` for Group B.

## Stage 6 — Figures ✔ (2026-12-09)
- `analysis/make_diagrams.py` → Fig. 1–8 (graphviz/matplotlib, PNG 300 dpi + PDF). Content from code/docs:
  Fig. 1 architecture (UART 460800, I2C, DRV8871), Fig. 2 Mecanum frame (l_x + l_y = 274 mm; sensor positions
  schematic), Fig. 3 and Fig. 5 computed on a real frame (trip 108, frame 4221) with the vehicle detector /
  confidence code, Fig. 4/6/7/8 flow diagrams of the implemented algorithm.
- `analysis/make_figures.py` → Fig. 9–11, 13, 15–21 from `results/`. Colours: M1 #00b894, M2a #257de0, M3 #f47230
  (validated; markers/hatching as secondary encoding).
- NOT produced (placeholder `[[TODO-DATA]]` in docx): Fig. 12 (physical error distribution), Fig. 14 (real images per
  condition – simulator renders none), Fig. 22 (Pi timing).
- Fig. 21 = laptop timing, labelled as such.

## Stage 7 — Writing ✔ (2026-12-09)
- `analysis/results_text.py`: abstract (250 words), Contribution 4, Section 4 (done voice, actual sim design, Table 6
  condition parameters from code, Table 8 ablation definitions, replay method, Group B as planned), Section 5
  (5.1–5.9; Tables 9–18; Holm–Bonferroni added), Section 6. Every number goes through `V()` → `results/provenance.md`
  (≈550 entries). M3 weaknesses reported: NORMAL −5.8 %, STRAFE −12.6 %, DARK slower (27.0 vs 20.1 s), verified
  reacquisition hurts DARK (A4 10.73 vs A5 13.26 mm), γ = 4.6 breaks STRAFE, worse at 0.15 m/s in COVER30/GAP5/LENS.
- Section numbering changed: old "5.8 Overall discussion" became 5.9; new 5.8 = speed / ablation / sensitivity.
- Equations: physical-metric equations (ermsP, emaxP) dropped from Section 4 (no Group B data yet); emax now inline → 43 equations.
- Limitations (5.9.4) disclose D1 (M3 oscillated on the vehicle) with `[[TODO-CONFIRM]]`.

## Stage 8 — Checks ✔ (2026-12-09)
- `Manuscript_v2.docx` + `Manuscript_v2.pdf` (LibreOffice render, 29 pages); pages inspected visually.
- 12 numbers recomputed independently from raw `results/sim/runs_v025.csv` and replay CSVs (GAP20/GLARE/NORMAL RMS,
  STRAFE max, DARK time, GLARE fakes used, J_ω, reacq time, I_RMS GAP20, replay n and median) → all match the text.
- Cross-references: Fig. 1–22 and Table 1–18 all captioned and cited in text; equations (1)–(43) continuous;
  citations [1]–[19] all cited.
- Fixed `replay_all.py` docstring (current detector config, not the one of older trips).

## Remaining TODOs (in Manuscript_v2.docx), by priority
1. **TODO-DATA Group B** physical experiments P1–P6 (Section 4.4, 5.x, Fig. 12, Fig. 14) — protocol + template ready.
2. **TODO-DATA Pi timing** (Section 4.3, 5.7, Table 15 Pi column ×5, Fig. 22) — run `analysis/pi_timing.py` on the Pi (Pi was offline).
3. **TODO-DATA false-line on real images** (5.1.2, 5.4.1) — record distractors, label, `analysis/false_line_eval.py`.
4. **TODO-REF ×3** (Introduction) — replace invalid v1 DOIs with verified references.
5. **TODO-CONFIRM ×3**: W_tape 34 vs 46 mm explanation (D2); trip 108 median 0.65 vs 0.90 now; wording of the M3
   on-vehicle failure statement (D1).
6. **TODO data availability**: push `paper/` scripts + results and cite commit / Zenodo DOI.

## Decisions needing author confirmation
- D1 disclose M3 on-vehicle failures (trips 135, 136, 138, 141) in Limitations — currently disclosed, flagged.
- D2 W_tape: DECIDED 2026-12-10 → 46 mm (see update below).
- D3 ψ_ref,max = 10° (added after trip 135) is part of the method in Section 3.3 and the simulations.
- D4 Faculty name "Faculty of Electronics Technology".
- Section 5 restructured (new 5.8, old 5.8 → 5.9); Group B text written as "planned".
- Uncommitted code changes: `pi/fusion/sim_fusion.py` (metrics), `pi/fusion/methods.py` (`use_confidence` flag for
  ablation, default unchanged); 113 tests pass. Nothing committed/pushed.

## Update 2026-12-09 evening (Pi online)
- Pi timing measured (`analysis/pi_timing.py` on the Pi, trip 108 original AVI, 4 722 frames, 2 runs, vehicle program
  idle): detection 1.92 ms, confidence 1.67 ms, EKF+controller 0.39 ms, M3 total 3.88 ms median / 13.5 ms p95
  (run 2: 3.90 / 14.3). One 176 ms frame in run 1 (~1 min after boot), max 31 ms in run 2.
  → `results/replay/pi_timing.json`, `pi_timing_run2.json`; Section 4.3, 5.7, Table 15, Fig. 22 (new), Conclusion.
- Original AVIs of all trips copied from the Pi to `~/Videos/AGV_pi_raw/` (1.3 GB, 134 files); replay re-run on
  originals only (129 trips with frames, 68 667 frames). Old mixed AVI/MP4 replay kept in
  `results/replay/tape34_mixed_v1/`, `tape46_mixed_v1/`.
  New: found median 0.89, not-found 0.12, AUC 0.990 (W_tape 46: 0.986); trip 105 found 99.1 %, c 0.27 (matches v1
  98 % / 0.27); trip 108 found-median 0.90 (v1 said 0.65 → still TODO-CONFIRM).
- Fig. 10 right panel: tape visible but detector reports no line → caption says so (operational labels ≠ ground truth).
- Remaining TODOs in the docx: 13 (Group B ×several, Fig. 12, Fig. 14, false-line on real images, TODO-REF ×3,
  TODO-CONFIRM ×3, data availability).

## Physical runs 2026-12-09 night
- New STM32 board flashed (same firmware), lift `dir_sign` flipped to +1 (new board). M3 on vehicle trip 156: unstable →
  written into Limitations (author decision: vehicle uses M2).
- Runs summarised in `data/physical/runs_20261209_summary.md` (+ raw CSV). Not yet in the manuscript: no ground truth
  (RMS) and only 1–3 runs per cell. Decision needed: add a short "preliminary physical observations" paragraph?
- 2026-12-09 late: GLARE (177, 179, 180) and COVER (181, 182) runs added to 5.9. Fig. 14 now = real camera frames of
  the 2026-12-09 runs (`data/physical/img_20261209/`, selection.txt). Section 4 / 4.4 no longer say Group B "not done":
  preliminary subset reported in 5.9; full protocol with ground truth still TODO. Manuscript 31 pages, 10 TODOs left.

## Update 2026-12-10 — W_tape = 46 mm (author decision D2)
- Author confirmed the tape is 46 mm wide → the paper now uses W_tape = 46 mm everywhere (Eq. 13 text, Table 3,
  Section 5.1, Fig. 9, Fig. 10, Fig. 21, Table 9); 34 mm is kept only as a check ("earlier value"). TODO-CONFIRM for
  34 vs 46 removed. Code: `analysis/results_text.py` (TAPE / TAPE_ALT), `analysis/content.py`, `analysis/make_figures.py`.
- New values (replay, 129 trips, 68,667 frames): found median 0.88 (IQR 0.75–0.96), not-found 0.12, AUC 0.986;
  1.0 % of line frames below c_use, 16.1 % below c_reacq; trip 105 found-median 0.24 (was 0.27 at 34 mm);
  trip 108 found-median 0.86 (author 2026-12-10: drop the old thesis value 0.65, TODO-CONFIRM removed).
- Not re-run: Pi timing (`analysis/pi_timing.py` sets 34 mm; W_tape is only a width threshold, timing effect negligible).
- Previous build: `backup_tape34_20261210/`. `gui_thay_20261209/` left unchanged (copy sent on 2026-12-09).
- 2026-12-10: Section 3.1 "approximately 3.2 ms" (no log) → measured Pi median 1.7 ms, p95 3.1 ms (pi_timing.json run 1),
  via `sub_text` on O[193] in build_manuscript.py. Thesis v4 (`KLTN_AGV_ban_sach_v4_20261210.docx`) updated the same way.

## Update 2026-12-13 — TODO-REF ×3 replaced (Crossref-verified)
- Intro p1 (SME implementation): + Cheong & Lee 2018, 10.1016/j.procs.2018.10.222.
- Intro p2 (vision-based line detection): Wu et al. 2014 IJARS 10.5772/58218; Wu et al. 2020 RCIM
  10.1016/j.rcim.2019.101856; Wang et al. 2023 JPCS 10.1088/1742-6596/2476/1/012069.
- Intro p3 (EKF fusion): + Moore & Stouch 2016 (robot_localization), 10.1007/978-3-319-08338-4_25.
- Raw Crossref JSON in data/crossref/; refs.py: AUTHOR_FIX (swapped Chinese names), book-chapter format.
  Only titles/abstracts read (no full text). 24 references, 31 pages, 5 TODO left (TODO-DATA ×4, data availability).
- Previous build: backup_refs_20261213/.
