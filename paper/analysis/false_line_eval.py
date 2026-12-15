#!/usr/bin/env python3
"""False-line rejection metrics on LABELLED recordings (Stage 4.2). Ready to run; no labelled data existed on
2026-12-09 (no recording with deliberate distractors: same-colour tape, reflections, shadows, shelf edges).

Workflow per recording run (pi/eval/recorder.py output dir with frames.csv + img/):
  1. label ground truth:  cd pi && python3 -m eval.label_line runs/<run> --n 200        -> runs/<run>/labels.csv
  2. replay M3 offline:   cd pi && python3 -m eval.replay runs/<run> --pipe kalman        -> runs/<run>/replay_kalman.csv
  3. metrics:             cd paper && python3 analysis/false_line_eval.py ../pi/runs/<run> [...] --tag DISTRACTOR_TAPE

Definitions (per labelled frame; tolerance --tol mm, default 30 mm on the lateral offset at the vehicle centre):
  false measurement  = detector reports a line AND (label has no line OR |g_offset - off_label| > tol)
  FPR                = false measurements / labelled frames without a line or with a distractor
  rejection rate     = false measurements NOT used by M3 (kf_rejected = 1 or c < c_use or DEGRADED) / false measurements
  acceptance rate    = true measurements used by M3 / true measurements
  verified reacquisition time = time from the first true labelled line frame after a no-line stretch to the
                                'reacquired' / TRACKING transition in replay_kalman.csv
Output: results/false_line/<tag>.json
"""
import argparse
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fl(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def evaluate(run, tol):
    lab = {r['img']: r for r in csv.DictReader(open(os.path.join(run, 'labels.csv')))}
    rep = list(csv.DictReader(open(os.path.join(run, 'replay_kalman.csv'))))
    n_neg = n_fm = n_fm_rej = n_true = n_true_acc = 0
    reacq, t_first, prev_state = [], None, None
    for r in rep:
        L = lab.get(r.get('img'))
        state = r.get('m3_state', '')
        if L is not None:
            has = L['has_line'] in ('1', 'True', 'true')
            found = r.get('found') == '1'
            g, off = fl(r.get('g_offset_mm')), fl(L.get('off_mm'))
            used = r.get('kf_rejected') == '0' and state == 'TRACKING'
            if not has:
                n_neg += 1
            false_m = found and (not has or (g is not None and off is not None and abs(g - off) > tol))
            if false_m:
                n_fm += 1
                n_fm_rej += int(not used)
            elif found and has:
                n_true += 1
                n_true_acc += int(used)
            if has and prev_state == 'DEGRADED' and t_first is None:
                t_first = fl(r.get('t'))
        if prev_state == 'DEGRADED' and state == 'TRACKING' and t_first is not None:
            reacq.append(fl(r.get('t')) - t_first)
            t_first = None
        prev_state = state
    return dict(neg_frames=n_neg, false_meas=n_fm, false_rejected=n_fm_rej, true_meas=n_true, true_accepted=n_true_acc,
                reacq_times_s=reacq)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--tag', required=True)
    ap.add_argument('--tol', type=float, default=30.0)
    a = ap.parse_args()
    tot = {}
    per = {}
    for run in a.runs:
        e = evaluate(run, a.tol)
        per[os.path.basename(run.rstrip('/'))] = e
        for k, v in e.items():
            tot[k] = tot.get(k, [] if isinstance(v, list) else 0) + v
    res = {'tag': a.tag, 'tol_mm': a.tol, 'per_run': per, 'total': tot,
           'FPR': tot['false_meas'] / max(1, tot['neg_frames'] + tot['false_meas']),
           'rejection_rate': tot['false_rejected'] / tot['false_meas'] if tot['false_meas'] else None,
           'acceptance_rate': tot['true_accepted'] / tot['true_meas'] if tot['true_meas'] else None,
           'reacq_mean_s': sum(tot['reacq_times_s']) / len(tot['reacq_times_s']) if tot['reacq_times_s'] else None}
    os.makedirs(os.path.join(ROOT, 'results', 'false_line'), exist_ok=True)
    json.dump(res, open(os.path.join(ROOT, 'results', 'false_line', a.tag + '.json'), 'w'), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != 'per_run'}, indent=1))


if __name__ == '__main__':
    main()
