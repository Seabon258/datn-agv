#!/usr/bin/env python3
"""Offline replay of the camera-confidence estimator on recorded trip videos (Stage 4).

    cd /home/bon/datn/paper
    python3 analysis/replay_all.py run [--tape 34] [--step 3]   # per-frame CSV per trip -> results/replay/tape34/
    python3 analysis/replay_all.py stats [--tape 34]            # -> results/replay/stats_tape34.json + per-trip CSV

Videos (laptop copies; the original AVI files are on the Pi, which was offline on 2026-12-09):
  * /home/bon/datn/videos/raw/trip_NNNN_raw.avi            trips 23-68 (original MJPG AVI)
  * /home/bon/Videos/AGV_video_tong_hop/chuyen/trip_NNNN_raw.mp4  trips 77-112 (H.264 re-encoded copies, lossy)
  * /home/bon/Videos/AGV_pi_raw/trip_NNNN_raw.avi  copy of the Pi's ~/agv/videos/raw (original AVI, all trips; preferred)
Detector (pi/line_vision.LineDetector) and confidence (pi/fusion/camera_confidence.py) are the vehicle code with the
CURRENT config.yaml 'line:' section (not necessarily the thresholds active during older trips) and
ground_calib.json (2026-11-23); only
fusion.tape_width_mm is set explicitly (--tape; 34 mm = value used on the vehicle until 2026-12-08).
The detector mask is reused by the confidence estimator (as on the vehicle) and both stages are timed separately.
Labels: NO manual labels exist; 'found' = the vehicle detector reported a line. This is the operational label used
on the vehicle, not ground truth.
"""
import argparse
import csv
import glob
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = os.path.join(os.path.dirname(ROOT), 'pi')
sys.path.insert(0, PI)

import cv2  # noqa: E402
import yaml  # noqa: E402

def _videos():
    """One video per trip, original MJPEG AVI preferred over the lossy MP4 copy."""
    best = {}
    for pat in ('/home/bon/Videos/AGV_video_tong_hop/chuyen/trip_*_raw.mp4',   # lowest priority
                '/home/bon/datn/videos/raw/trip_*_raw.avi',
                '/home/bon/Videos/AGV_pi_raw/trip_*_raw.avi'):                 # copy of Pi ~/agv/videos/raw (2026-12-09)
        for p in glob.glob(pat):
            if os.path.getsize(p) > 0:
                best[int(os.path.basename(p).split('_')[1])] = p
    return [best[k] for k in sorted(best)]


VIDEOS = _videos()
COMP = ('c_bands', 'c_align', 'c_pixels', 'c_image')


def trip_id(p):
    return int(os.path.basename(p).split('_')[1])


def replay(path, tape, step, outd):
    from fusion.camera_confidence import CameraConfidence
    from line_vision import LineDetector
    cfg = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))
    gcal = json.load(open(os.path.join(PI, 'ground_calib.json')))
    f = dict(cfg.get('fusion', {}))
    f['tape_width_mm'] = tape
    det = LineDetector(dict(cfg['line']), gcal)
    cc = CameraConfidence(f, cfg['line'], gcal)
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    rows, i = [], 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % step == 0:
            t0 = time.perf_counter()
            r = det.process(fr)
            t1 = time.perf_counter()
            c = cc.update(fr, getattr(det, 'last_mask', None))
            t2 = time.perf_counter()
            row = {'frame': i, 't': round(i / fps, 3), 'found': int(r['found']),
                   'g_offset_mm': '' if r.get('g_offset_mm') is None else round(r['g_offset_mm'], 1),
                   'det_ms': round((t1 - t0) * 1e3, 3), 'conf_ms': round((t2 - t1) * 1e3, 3)}
            row.update({k: round(float(c[k]), 4) for k in ('c', 'c_raw') + COMP + ('brightness', 'f_sat', 'f_dark', 'px_q')})
            rows.append(row)
        i += 1
    cap.release()
    if rows:
        with open(os.path.join(outd, 'trip_%04d.csv' % trip_id(path)), 'w', newline='') as fo:
            w = csv.DictWriter(fo, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return len(rows)


def ema(raw, a):
    out, prev = np.empty_like(raw), None
    for i, x in enumerate(raw):
        prev = x if prev is None else a * x + (1 - a) * prev
        out[i] = prev
    return out


def auc(pos, neg):
    """P(c_found > c_notfound) (Mann-Whitney AUC)."""
    if len(pos) == 0 or len(neg) == 0:
        return None
    from scipy.stats import mannwhitneyu
    u = mannwhitneyu(pos, neg, alternative='two-sided').statistic
    return float(u / (len(pos) * len(neg)))


def stats(tape):
    d = os.path.join(ROOT, 'results', 'replay', 'tape%d' % tape)
    trips = {}
    for p in sorted(glob.glob(os.path.join(d, 'trip_*.csv'))):
        with open(p) as f:
            trips[int(os.path.basename(p)[5:9])] = list(csv.DictReader(f))
    per, allf, allnf = [], [], []
    comps = {k: [] for k in COMP}
    found_all, det_ms, conf_ms = [], [], []
    for tid, rows in trips.items():
        c = np.array([float(r['c']) for r in rows])
        fd = np.array([int(r['found']) for r in rows], bool)
        per.append({'trip': tid, 'frames': len(rows), 'found_pct': 100 * fd.mean(),
                    'c_median_found': float(np.median(c[fd])) if fd.any() else None,
                    'c_median_notfound': float(np.median(c[~fd])) if (~fd).any() else None,
                    'c_median_all': float(np.median(c)), 'auc': auc(c[fd], c[~fd])})
        allf += list(c[fd]); allnf += list(c[~fd])
        for k in COMP:
            comps[k].append(np.array([float(r[k]) for r in rows]))
        found_all.append(fd)
        det_ms += [float(r['det_ms']) for r in rows]
        conf_ms += [float(r['conf_ms']) for r in rows]
    allf, allnf = np.array(allf), np.array(allnf)
    q = lambda v: {'n': int(len(v)), 'median': float(np.median(v)), 'q25': float(np.percentile(v, 25)),
                   'q75': float(np.percentile(v, 75)), 'mean': float(v.mean())} if len(v) else None
    res = {'tape_mm': tape, 'n_trips': len(trips), 'trips': sorted(trips), 'found': q(allf), 'notfound': q(allnf),
           'auc_pooled': auc(allf, allnf),
           'frac_found_c_below_use': float(np.mean(allf < 0.10)) if len(allf) else None,
           'frac_found_c_below_reacq': float(np.mean(allf < 0.6)) if len(allf) else None,
           'frac_notfound_c_above_reacq': float(np.mean(allnf >= 0.6)) if len(allnf) else None,
           'det_ms': q(np.array(det_ms)), 'conf_ms': q(np.array(conf_ms)),
           'conf_ms_p95': float(np.percentile(conf_ms, 95)), 'det_ms_p95': float(np.percentile(det_ms, 95)),
           'per_trip': per}
    # sensitivity of weights and alpha (one at a time, components re-combined offline; same frames)
    base_w = {'c_bands': 0.35, 'c_align': 0.25, 'c_pixels': 0.2, 'c_image': 0.2}
    sens = []

    def score(w, a):
        pos, neg = [], []
        for cs, fd in zip(zip(*[comps[k] for k in COMP]), found_all):
            raw = np.clip(sum(w[k] * v for k, v in zip(COMP, cs)), 0, 1)
            c = ema(raw, a)
            pos += list(c[fd]); neg += list(c[~fd])
        pos, neg = np.array(pos), np.array(neg)
        return {'auc': auc(pos, neg), 'median_found': float(np.median(pos)), 'median_notfound': float(np.median(neg)),
                'frac_found_ge_reacq': float(np.mean(pos >= 0.6))}
    sens.append(dict(param='nominal', value='', **score(base_w, 0.3)))
    for k in COMP:
        for f in (0.5, 0.8, 1.2, 1.5):
            w = dict(base_w)
            w[k] = base_w[k] * f            # weights not re-normalised (as in the vehicle code: clip to [0, 1])
            sens.append(dict(param='w_' + k[2:], value=round(w[k], 3), **score(w, 0.3)))
    for f in (0.5, 0.8, 1.2, 1.5):
        sens.append(dict(param='alpha', value=round(0.3 * f, 3), **score(base_w, 0.3 * f)))
    res['sensitivity'] = sens
    out = os.path.join(ROOT, 'results', 'replay', 'stats_tape%d.json' % tape)
    json.dump(res, open(out, 'w'), indent=1)
    with open(os.path.join(ROOT, 'results', 'replay', 'per_trip_tape%d.csv' % tape), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(per[0]))
        w.writeheader()
        w.writerows(per)
    with open(os.path.join(ROOT, 'results', 'sensitivity', 'confidence_replay_tape%d.csv' % tape), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(sens[0]))
        w.writeheader()
        w.writerows(sens)
    print(json.dumps({k: v for k, v in res.items() if k not in ('per_trip', 'sensitivity', 'trips')}, indent=1))
    for p in per:
        if p['trip'] in (105, 108):
            print(p)
    for s in sens:
        print(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('what', choices=['run', 'stats'])
    ap.add_argument('--tape', type=int, default=34)
    ap.add_argument('--step', type=int, default=3)
    a = ap.parse_args()
    if a.what == 'run':
        outd = os.path.join(ROOT, 'results', 'replay', 'tape%d' % a.tape)
        os.makedirs(outd, exist_ok=True)
        t0 = time.time()
        for p in VIDEOS:
            n = replay(p, a.tape, a.step, outd)
            print('%s %d frames' % (os.path.basename(p), n), flush=True)
        json.dump({'run_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'videos': VIDEOS, 'step': a.step, 'tape_mm': a.tape,
                   'machine': 'laptop', 'elapsed_s': round(time.time() - t0)},
                  open(os.path.join(outd, 'meta.json'), 'w'), indent=1)
    else:
        stats(a.tape)


if __name__ == '__main__':
    main()
