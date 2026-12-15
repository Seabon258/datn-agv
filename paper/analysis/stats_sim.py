#!/usr/bin/env python3
"""Statistics for the simulation runs (Group A, ablation, sensitivity).

    cd /home/bon/datn/paper && python3 analysis/stats_sim.py

Inputs : results/sim/runs_v025.csv, runs_v015.csv, results/ablation/runs.csv, results/sensitivity/runs.csv
Outputs: results/sim/summary_v025.csv, summary_v015.csv   (per condition x method: mean, SD, 95 % CI ...)
         results/sim/tests_v025.csv, tests_v015.csv       (paired M3 vs M1 / M2a on rms_mm, same seed)
         results/ablation/summary.csv, results/sensitivity/summary.csv
         results/sim_stats.json                            (everything the manuscript text reads)

Paired test choice: Shapiro-Wilk on the 10 paired differences; p >= 0.05 -> paired t-test with Cohen's d_z,
otherwise Wilcoxon signed-rank with matched-pairs rank-biserial r. Differences that are all zero -> no test.
95 % CI of a mean: t distribution with n-1 dof. I_RMS = (mean_base - mean_M3) / mean_base x 100.
Runs that did not complete are INCLUDED; their RMS is computed over the travelled part only (flag completed=0).
"""
import csv
import json
import math
import os

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONDS = ['NORMAL', 'DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS', 'STRAFE']
METRICS = ['rms_mm', 'max_mm', 'completed', 't_s', 'smooth', 'reacq_s', 'fake_frames', 'fake_used', 'fake_rejected',
           'true_frames', 'true_rejected', 'n_lost', 't_lost_s', 'step_us']


def load(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def describe(v):
    v = np.array([x for x in v if x is not None], float)
    n = len(v)
    if n == 0:
        return {'n': 0, 'mean': None, 'sd': None, 'ci_lo': None, 'ci_hi': None, 'median': None}
    m = float(v.mean())
    sd = float(v.std(ddof=1)) if n > 1 else 0.0
    h = float(stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n)) if n > 1 else 0.0
    return {'n': n, 'mean': m, 'sd': sd, 'ci_lo': m - h, 'ci_hi': m + h, 'median': float(np.median(v))}


def paired(a, b):
    """a = baseline, b = M3 (same seeds). -> dict with test, p, effect size, mean diff CI (b - a)."""
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    out = describe(d)
    out = {'diff_' + k: v for k, v in out.items()}
    if np.allclose(d, 0):
        out.update(test='none (identical)', shapiro_p=None, p=None, effect=None, effect_name='')
        return out
    sw = stats.shapiro(d).pvalue if len(d) >= 3 else 0.0
    if sw >= 0.05:
        r = stats.ttest_rel(b, a)
        dz = float(d.mean() / d.std(ddof=1)) if d.std(ddof=1) > 0 else None
        out.update(test='paired t', shapiro_p=float(sw), p=float(r.pvalue), effect=dz, effect_name='d_z')
    else:
        r = stats.wilcoxon(b, a, zero_method='wilcox')
        nz = d[d != 0]
        ranks = stats.rankdata(np.abs(nz))
        rpos, rneg = ranks[nz > 0].sum(), ranks[nz < 0].sum()
        rb = float((rpos - rneg) / ranks.sum()) if ranks.sum() else None
        out.update(test='Wilcoxon', shapiro_p=float(sw), p=float(r.pvalue), effect=rb, effect_name='r_rb')
    return out


def summarize(rows, key='method'):
    out = []
    groups = {}
    for r in rows:
        groups.setdefault((r['cond'], r[key]), []).append(r)
    for (c, m), L in groups.items():
        row = {'cond': c, key: m, 'n_runs': len(L)}
        for k in METRICS:
            if k not in L[0]:
                continue
            d = describe([num(x[k]) for x in L])
            for s in ('mean', 'sd', 'ci_lo', 'ci_hi', 'median', 'n'):
                row['%s_%s' % (k, s)] = d[s]
        out.append(row)
    out.sort(key=lambda r: (CONDS.index(r['cond']) if r['cond'] in CONDS else 99, r[key]))
    return out


def write(rows, p):
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(p, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})


def tests(rows):
    by = {}
    for r in rows:
        by[(r['cond'], r['method'], int(r['seed']))] = r
    out = []
    for c in CONDS:
        m3 = [num(by[(c, 'M3', s)]['rms_mm']) for s in range(10)]
        for base in ('M1', 'M2'):
            b = [num(by[(c, base, s)]['rms_mm']) for s in range(10)]
            t = paired(b, m3)
            mb, mm = float(np.mean(b)), float(np.mean(m3))
            t.update(cond=c, baseline='M2a' if base == 'M2' else base, metric='rms_mm', base_mean=mb, m3_mean=mm,
                     I_rms_pct=100 * (mb - mm) / mb,
                     base_completed=float(np.mean([num(by[(c, base, s)]['completed']) for s in range(10)])),
                     m3_completed=float(np.mean([num(by[(c, 'M3', s)]['completed']) for s in range(10)])))
            out.append(t)
        # smoothness and completion time too (vs M2a only: M1 fails in degraded conditions)
        for met in ('smooth', 't_s', 'max_mm'):
            b = [num(by[(c, 'M2', s)][met]) for s in range(10)]
            mm = [num(by[(c, 'M3', s)][met]) for s in range(10)]
            t = paired(b, mm)
            t.update(cond=c, baseline='M2a', metric=met, base_mean=float(np.mean(b)), m3_mean=float(np.mean(mm)))
            out.append(t)
    return out


def main():
    allj = {}
    for v in ('025', '015'):
        p = os.path.join(ROOT, 'results', 'sim', 'runs_v%s.csv' % v)
        rows = load(p)
        s = summarize(rows)
        t = tests(rows)
        write(s, os.path.join(ROOT, 'results', 'sim', 'summary_v%s.csv' % v))
        write(t, os.path.join(ROOT, 'results', 'sim', 'tests_v%s.csv' % v))
        allj['sim_v' + v] = {'summary': s, 'tests': t}
    p = os.path.join(ROOT, 'results', 'ablation', 'runs.csv')
    if os.path.exists(p):
        rows = load(p)
        s = summarize(rows, 'config')
        write(s, os.path.join(ROOT, 'results', 'ablation', 'summary.csv'))
        # paired A_i vs A5 on rms
        by = {(r['cond'], r['config'], int(r['seed'])): r for r in rows}
        tt = []
        for c in CONDS:
            a5 = [num(by[(c, 'A5', i)]['rms_mm']) for i in range(10)]
            for a in ('A1', 'A2', 'A3', 'A4'):
                b = [num(by[(c, a, i)]['rms_mm']) for i in range(10)]
                t = paired(b, a5)
                t.update(cond=c, baseline=a, metric='rms_mm', base_mean=float(np.mean(b)), m3_mean=float(np.mean(a5)))
                tt.append(t)
        write(tt, os.path.join(ROOT, 'results', 'ablation', 'tests.csv'))
        allj['ablation'] = {'summary': s, 'tests': tt}
    p = os.path.join(ROOT, 'results', 'sensitivity', 'runs.csv')
    if os.path.exists(p):
        rows = load(p)
        s = summarize(rows, 'config')
        write(s, os.path.join(ROOT, 'results', 'sensitivity', 'summary.csv'))
        allj['sensitivity'] = {'summary': s}
    json.dump(allj, open(os.path.join(ROOT, 'results', 'sim_stats.json'), 'w'), indent=0)
    for r in allj['sim_v025']['summary']:
        print('%-8s %-3s rms %6.2f ± %5.2f  max %6.2f  compl %.1f  t %5.2f  J %6.2f  fake %5.1f/%5.1f  reacq %s' % (
            r['cond'], r['method'], r['rms_mm_mean'], r['rms_mm_sd'], r['max_mm_mean'], r['completed_mean'],
            r['t_s_mean'], r['smooth_mean'], r['fake_used_mean'], r['fake_frames_mean'],
            None if r['reacq_s_mean'] is None else round(r['reacq_s_mean'], 3)))
    print()
    for t in allj['sim_v025']['tests']:
        if t['metric'] == 'rms_mm':
            print('%-8s M3 vs %-3s I=%6.1f%%  %-9s p=%s eff=%s' % (t['cond'], t['baseline'], t['I_rms_pct'], t['test'],
                  None if t['p'] is None else '%.4f' % t['p'], None if t['effect'] is None else '%.2f' % t['effect']))


if __name__ == '__main__':
    main()
