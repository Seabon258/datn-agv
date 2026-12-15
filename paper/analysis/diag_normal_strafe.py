#!/usr/bin/env python3
"""Why is M3 not better than M2a in NORMAL and STRAFE? (diagnosis only - M3 parameters are NOT changed)

    cd /home/bon/datn/paper && python3 analysis/diag_normal_strafe.py

For seeds 0..9 (0.25 m/s) with traces from pi/fusion/sim_fusion.run_once(trace=True):
  * estimation error of the lateral state used by the controller: M2a/M1 use the raw measurement z (d_est = z),
    M3 the EKF estimate -> RMS(d_est - d_true), mean(d_est - d_true) (bias), and the lag (s) that maximises the
    cross-correlation between d_est and d_true;
  * in STRAFE, the same quantities restricted to the degraded (sliding) zone.
Output: results/sim/diag_normal_strafe.json
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), 'pi'))
import yaml  # noqa: E402

from fusion.sim_fusion import run_once  # noqa: E402

FCFG = yaml.safe_load(open(os.path.join(os.path.dirname(ROOT), 'pi', 'config.yaml')))['fusion']


def arr(rows, k):
    return np.array([np.nan if r[k] == '' else float(r[k]) for r in rows])


def lag_s(est, true, dt=1 / 30.0, maxlag=30):
    ok = ~np.isnan(est) & ~np.isnan(true)
    e, t = est[ok] - est[ok].mean(), true[ok] - true[ok].mean()
    best, bl = -1e9, 0
    for L in range(0, maxlag):
        c = np.dot(e[L:], t[:len(t) - L]) / (len(t) - L)
        if c > best:
            best, bl = c, L
    return bl * dt


def main():
    out = {}
    for cond in ('NORMAL', 'STRAFE'):
        for m in ('M2', 'M3'):
            acc = {'est_rms_mm': [], 'est_bias_mm': [], 'lag_s': [], 'zone_est_rms_mm': [], 'zone_bias_mm': [],
                   'zone_true_mean_mm': [], 'meas_rms_mm': []}
            for s in range(10):
                _, rows = run_once(m, cond, s, 0.25, fcfg=dict(FCFG), trace=True)
                dt_ = arr(rows, 'd_true_mm')
                z = arr(rows, 'z_d_mm')
                est = arr(rows, 'd_est_mm')
                zone = arr(rows, 'in_deg') > 0
                err = est - dt_
                acc['est_rms_mm'].append(float(np.sqrt(np.nanmean(err ** 2))))
                acc['est_bias_mm'].append(float(np.nanmean(err)))
                acc['meas_rms_mm'].append(float(np.sqrt(np.nanmean((z - dt_) ** 2))))
                acc['lag_s'].append(lag_s(est, dt_))
                if zone.any():
                    acc['zone_est_rms_mm'].append(float(np.sqrt(np.nanmean(err[zone] ** 2))))
                    acc['zone_bias_mm'].append(float(np.nanmean(err[zone])))
                    acc['zone_true_mean_mm'].append(float(np.nanmean(dt_[zone])))
            out['%s_%s' % (cond, 'M2a' if m == 'M2' else m)] = {k: (float(np.mean(v)) if v else None)
                                                                for k, v in acc.items()}
    p = os.path.join(ROOT, 'results', 'sim', 'diag_normal_strafe.json')
    json.dump(out, open(p, 'w'), indent=1)
    for k, v in out.items():
        print(k, {a: (None if b is None else round(b, 3)) for a, b in v.items()})


if __name__ == '__main__':
    main()
