#!/usr/bin/env python3
"""Group A (simulation), ablation and sensitivity runs with pi/fusion/sim_fusion.py.

    cd /home/bon/datn/paper
    python3 analysis/run_sim.py main          # M1, M2a, M3 x 9 conditions x 10 seeds x {0.25, 0.15} m/s
    python3 analysis/run_sim.py ablation      # A1..A5 x 9 conditions x 10 seeds (0.25 m/s)
    python3 analysis/run_sim.py sensitivity   # one-at-a-time +-20/50 % on NORMAL, GLARE, GAP20, STRAFE
    python3 analysis/run_sim.py traces        # per-step traces of seed 0 for figures

Every run uses the fusion parameters of pi/config.yaml (section fusion:) unchanged, except for the explicit
overrides of the ablation / sensitivity design below. Seeds 0..9 are shared by all methods / configurations, so
run i of every method sees the same wheel-scale error, gyro bias and random-number stream (paired design).
"""
import csv
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = os.path.join(os.path.dirname(ROOT), 'pi')
sys.path.insert(0, PI)

import yaml  # noqa: E402

from fusion.sim_fusion import CONDITIONS, run_once  # noqa: E402

CONDS = ['NORMAL', 'DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS', 'STRAFE']
SEEDS = list(range(10))
FCFG = (yaml.safe_load(open(os.path.join(PI, 'config.yaml'))) or {}).get('fusion', {}) or {}

# ---- ablation (Table 8): all on the M3 code path, switched by configuration only
NO_CONF = {'use_confidence': False}
FIXED_EKF = {'kf_R_exp': 0.0, 'gate_chi2': 1e12}                        # R = R0 (no c), no Mahalanobis gating
NO_SPEED = {'g_min': 1.0, 'sigma_ok_m': FCFG.get('sigma_stop_m', 0.05) - 1e-6, 'slow_ratio': 1.0}  # v = v_max until LOST
NO_VERIFY = {'reacq_frames': 1, 'c_reacq': FCFG.get('c_use', 0.10), 'reinit_frames': 1, 'reinit_jump_m': 1e9}
ABLATION = {
    'A1': {**NO_CONF, **FIXED_EKF, **NO_SPEED, **NO_VERIFY},
    'A2': {**FIXED_EKF, **NO_SPEED, **NO_VERIFY},
    'A3': {**NO_SPEED, **NO_VERIFY},
    'A4': {**NO_VERIFY},
    'A5': {},
}

# ---- sensitivity: one at a time, factors 0.5, 0.8, 1.2, 1.5 of the nominal value
SENS_PARAMS = ['gate_chi2', 'c_reacq', 'reacq_frames', 'wn', 'zeta']
SENS_FACTORS = [0.5, 0.8, 1.2, 1.5]
SENS_CONDS = ['NORMAL', 'GLARE', 'GAP20', 'STRAFE']
NOMINAL = {'gate_chi2': 9.21, 'c_reacq': 0.6, 'reacq_frames': 5, 'wn': 2.0, 'zeta': 0.8}


def _one(job):
    method, cond, seed, v, over, tag = job
    cfg = dict(FCFG)
    cfg.update(over)
    r = run_once(method, cond, seed, v, fcfg=cfg)
    r['config'] = tag
    return r


def run_jobs(jobs, out_csv):
    t0 = time.time()
    with Pool(4) as p:
        res = p.map(_one, jobs, chunksize=4)
    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    with open(out_csv, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
        w.writeheader()
        w.writerows(res)
    print('%s: %d runs in %.0f s' % (out_csv, len(res), time.time() - t0))
    return res


def meta(kind, extra=None):
    commit = subprocess.run(['git', '-C', PI, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', '-C', PI, 'status', '--porcelain', 'fusion'], capture_output=True, text=True).stdout.strip()
    d = {'kind': kind, 'run_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'commit': commit,
         'fusion_dir_modified': bool(dirty), 'python': sys.version.split()[0], 'seeds': SEEDS,
         'conditions': {c: CONDITIONS[c] for c in CONDS}, 'fusion_cfg': FCFG}
    d.update(extra or {})
    return d


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else 'main'
    if what == 'main':
        for v in (0.25, 0.15):
            jobs = [(m, c, s, v, {}, m) for c in CONDS for m in ('M1', 'M2', 'M3') for s in SEEDS]
            run_jobs(jobs, os.path.join(ROOT, 'results', 'sim', 'runs_v%03d.csv' % round(v * 100)))
        json.dump(meta('main'), open(os.path.join(ROOT, 'results', 'sim', 'meta.json'), 'w'), indent=1)
    elif what == 'ablation':
        jobs = [('M3', c, s, 0.25, ABLATION[a], a) for a in ABLATION for c in CONDS for s in SEEDS]
        run_jobs(jobs, os.path.join(ROOT, 'results', 'ablation', 'runs.csv'))
        json.dump(meta('ablation', {'ablation': ABLATION}), open(os.path.join(ROOT, 'results', 'ablation', 'meta.json'), 'w'),
                  indent=1)
    elif what == 'sensitivity':
        jobs = [('M3', c, s, 0.25, {}, 'nominal') for c in SENS_CONDS for s in SEEDS]
        for prm in SENS_PARAMS:
            for f in SENS_FACTORS:
                val = NOMINAL[prm] * f
                jobs += [('M3', c, s, 0.25, {prm: val}, '%s=%g' % (prm, val)) for c in SENS_CONDS for s in SEEDS]
        run_jobs(jobs, os.path.join(ROOT, 'results', 'sensitivity', 'runs.csv'))
        json.dump(meta('sensitivity', {'params': SENS_PARAMS, 'factors': SENS_FACTORS, 'nominal': NOMINAL}),
                  open(os.path.join(ROOT, 'results', 'sensitivity', 'meta.json'), 'w'), indent=1)
    elif what == 'traces':
        outd = os.path.join(ROOT, 'results', 'sim', 'traces')
        os.makedirs(outd, exist_ok=True)
        for c in CONDS:
            for m in ('M1', 'M2', 'M3'):
                res, rows = run_once(m, c, 0, 0.25, fcfg=dict(FCFG), trace=True)
                with open(os.path.join(outd, '%s_%s_s0.csv' % (c, m)), 'w', newline='') as f:
                    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                    w.writeheader()
                    w.writerows(rows)
        print('traces ->', outd)


if __name__ == '__main__':
    main()
