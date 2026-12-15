#!/usr/bin/env python3
"""Group B (physical AGV) analysis: reads data/physical/*.csv (columns of TEMPLATE.csv) and produces the same
statistics as the simulation (mean, SD, 95 % CI, I_RMS, paired tests by run order inside a session).

    cd /home/bon/datn/paper && python3 analysis/physical.py

Outputs: results/physical/summary.csv, results/physical/tests.csv, results/physical/stats.json,
         figures/fig12_physical_error.png (box plot per scenario and method).
With no data files (other than TEMPLATE.csv) it writes results/physical/stats.json = {"status": "no data"}.
Pairing: runs are paired by (scenario, gap_cm, session, run_id) between methods; unpaired runs are only described.
"""
import csv
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stats_sim import describe, paired  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'results', 'physical')
METRICS = ['rms_err_ground_truth', 'max_err', 'completion', 'completion_time', 'reacq_time', 'false_accept',
           'false_reject']


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load():
    rows = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'data', 'physical', '*.csv'))):
        if os.path.basename(p) == 'TEMPLATE.csv':
            continue
        with open(p) as f:
            for r in csv.DictReader(f):
                r['_file'] = os.path.basename(p)
                rows.append(r)
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = load()
    if not rows:
        json.dump({'status': 'no data'}, open(os.path.join(OUT, 'stats.json'), 'w'))
        print('no physical data in data/physical/ (only TEMPLATE.csv)')
        return
    groups = {}
    for r in rows:
        groups.setdefault((r['scenario'], r.get('gap_cm', ''), r['method']), []).append(r)
    summ = []
    for (sc, gap, m), L in sorted(groups.items()):
        row = {'scenario': sc, 'gap_cm': gap, 'method': m, 'n_runs': len(L)}
        for k in METRICS:
            d = describe([num(x.get(k)) for x in L])
            row.update({'%s_%s' % (k, s): d[s] for s in ('n', 'mean', 'sd', 'ci_lo', 'ci_hi', 'median')})
        summ.append(row)
    tests = []
    key = lambda r: (r['scenario'], r.get('gap_cm', ''), r.get('session', ''), r['run_id'])
    by = {(key(r), r['method']): r for r in rows}
    for (sc, gap) in sorted({(r['scenario'], r.get('gap_cm', '')) for r in rows}):
        for base in ('M1', 'M2a', 'M2'):
            ks = sorted({key(r) for r in rows if r['scenario'] == sc and r.get('gap_cm', '') == gap})
            pairs = [(num(by[(k, base)]['rms_err_ground_truth']), num(by[(k, 'M3')]['rms_err_ground_truth']))
                     for k in ks if (k, base) in by and (k, 'M3') in by]
            pairs = [p for p in pairs if None not in p]
            if len(pairs) >= 3:
                a, b = zip(*pairs)
                t = paired(a, b)
                t.update(scenario=sc, gap_cm=gap, baseline=base, n_pairs=len(pairs),
                         I_rms_pct=100 * (np.mean(a) - np.mean(b)) / np.mean(a))
                tests.append(t)
    for name, data in (('summary.csv', summ), ('tests.csv', tests)):
        if data:
            keys = list(dict.fromkeys(k for d in data for k in d))
            with open(os.path.join(OUT, name), 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=keys)
                w.writeheader()
                w.writerows(data)
    json.dump({'status': 'ok', 'n_rows': len(rows), 'summary': summ, 'tests': tests},
              open(os.path.join(OUT, 'stats.json'), 'w'), indent=1, default=float)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    scen = sorted({r['scenario'] for r in rows})
    fig, ax = plt.subplots(figsize=(7, 3))
    cols = {'M1': '#7f7f7f', 'M2a': '#1f77b4', 'M2': '#1f77b4', 'M3': '#d62728'}
    for i, sc in enumerate(scen):
        for j, m in enumerate(('M1', 'M2a', 'M2', 'M3')):
            v = [num(r['rms_err_ground_truth']) for r in rows if r['scenario'] == sc and r['method'] == m]
            v = [x for x in v if x is not None]
            if v:
                bp = ax.boxplot(v, positions=[i * 4 + j], widths=0.7, patch_artist=True)
                bp['boxes'][0].set_facecolor(cols[m])
    ax.set_xticks([i * 4 + 1.5 for i in range(len(scen))], scen)
    ax.set_ylabel('RMS lateral error (mm)')
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, 'figures', 'fig12_physical_error.png'), dpi=300)
    print('physical: %d rows, %d tests' % (len(rows), len(tests)))


if __name__ == '__main__':
    main()
