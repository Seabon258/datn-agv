#!/usr/bin/env python3
"""Per-frame processing time of M2a-equivalent (detector only) vs M3 (detector + confidence + EKF/controller step)
ON THE RASPBERRY PI 4 (Stage 4.3). Pi was offline on 2026-12-09 -> not yet run.

Run on the Pi (does not open the UART, does not move the vehicle):
    scp analysis/pi_timing.py nhom6@192.168.29.51:/tmp/ && \
    ssh nhom6@192.168.29.51 'cd ~/agv && python3 /tmp/pi_timing.py videos/raw/trip_0108_raw.avi > /tmp/pi_timing.json'
    scp nhom6@192.168.29.51:/tmp/pi_timing.json results/replay/pi_timing.json
Every frame of the video is processed (30 Hz stream); times in ms with time.perf_counter().
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.getcwd())
import cv2  # noqa: E402
import yaml  # noqa: E402


def main(path):
    from fusion.camera_confidence import CameraConfidence
    from fusion.line_kf import LineKF
    from fusion.methods import make_method
    from line_vision import LineDetector
    cfg = yaml.safe_load(open('config.yaml'))
    gcal = json.load(open('ground_calib.json'))
    f = dict(cfg['fusion'])
    f['tape_width_mm'] = 34.0
    det = LineDetector(dict(cfg['line']), gcal)
    cc = CameraConfidence(f, cfg['line'], gcal)
    m3 = make_method('M3', f)
    cap = cv2.VideoCapture(path)
    det_ms, conf_ms, est_ms = [], [], []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        t0 = time.perf_counter()
        r = det.process(fr)
        t1 = time.perf_counter()
        c = cc.update(fr, det.last_mask)['c']
        t2 = time.perf_counter()
        z = None
        if r['found'] and r.get('g_offset_mm') is not None:
            z = LineKF.meas_from_detector(r['g_offset_mm'], r.get('g_angle') or 0.0)
        m3.step(0.0, 1 / 30.0, (0.2, 0.0, 0.0), z, c)
        t3 = time.perf_counter()
        det_ms.append((t1 - t0) * 1e3); conf_ms.append((t2 - t1) * 1e3); est_ms.append((t3 - t2) * 1e3)
    q = lambda v: {'n': len(v), 'mean': float(np.mean(v)), 'median': float(np.median(v)),
                   'p95': float(np.percentile(v, 95)), 'max': float(np.max(v))}
    tot2 = np.array(det_ms)
    tot3 = np.array(det_ms) + np.array(conf_ms) + np.array(est_ms)
    print(json.dumps({'video': path, 'machine': os.uname().nodename, 'detector_ms': q(det_ms), 'confidence_ms': q(conf_ms),
                      'ekf_ctrl_ms': q(est_ms), 'M2a_like_total_ms': q(tot2), 'M3_total_ms': q(tot3),
                      'run_at': time.strftime('%Y-%m-%d %H:%M:%S')}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
