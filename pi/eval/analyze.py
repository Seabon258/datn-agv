#!/usr/bin/env python3
"""Phan tich thi nghiem -> bang + bieu do cho bao cao. Moi so tinh tu log THAT; cau hinh chua chay -> "chua do".

    python3 -m eval.analyze --progress              # tien do: moi (dieu kien x phuong phap) da chay bao nhieu / can bao nhieu
    python3 -m eval.analyze TN3 [--runs runs] [--out ../report_assets]
    -> report_assets/TN3/runs.csv (chi so tung lan chay), summary.csv, summary.md, *.png (neu co matplotlib)

Chi so tung lan chay (run_metrics):
  duration_s, frames, fps_mean, proc_ms_mean / proc_ms_p95 : thoi gian, toc do xu ly
  lost_pct      : % khung KHONG thay line khi dang o che do bam line (TRACK_MODES)
  n_lost        : so lan mat line (chuoi >= LOST_MIN_FRAMES khung lien tiep khong thay)
  smooth_wz     : do muot lenh = tong |delta wz| / thoi gian (xung/s^2), nho = muot
  c_mean        : do tin cay camera trung binh (khi co, P2)
  Tu NHAN (labels.csv, eval.label_line):
  det_acc_pct, det_fp_pct, det_fn_pct : nhan dien co/khong line so voi nhan
  det_err_cm_mean / det_err_cm_max    : |g_offset_mm (detector) - off_mm (nhan)| / 10
  track_rms_cm, track_max_cm, track_pct3 : lech ngang THAT cua xe (= off_mm nhan) khi dang bam line; % < 3 cm (C1)
Tong hop theo (dieu kien, phuong phap): n, mean, sd, min, max, ci95 (nua do rong, phan phoi t).
"""
import argparse
import csv
import math
import os
import sys

import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

TRACK_MODES = {'FOLLOW', 'APPROACH', 'MEMORY', 'ALIGN', 'REACQUIRE', 'SEARCH'}
FOLLOW_MODES = {'FOLLOW', 'MEMORY'}
LOST_MIN_FRAMES = 3
NOT_MEASURED = 'chưa đo'
# t(0.975, df) cho df = 1..30 (khong can scipy tren Pi)
T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
        2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]
KEY_METRICS = {
    'TN1': ['det_acc_pct', 'det_err_cm_mean', 'lost_pct', 'c_mean', 'fps_mean', 'proc_ms_mean'],
    'TN2': ['duration_s', 'lost_pct'],
    'TN3': ['track_rms_cm', 'track_max_cm', 'track_pct3', 'n_lost', 'duration_s', 'smooth_wz'],
    'TN4': ['track_rms_cm', 'track_pct3', 'n_lost', 'lost_pct', 'completed_pct', 'duration_s'],
    'TN5': ['completed_pct', 'duration_s'],
    'TN6': ['duration_s', 'cpu_temp_max', 'n_lost'],
}
UNITS = {'det_acc_pct': '%', 'det_fp_pct': '%', 'det_fn_pct': '%', 'det_err_cm_mean': 'cm', 'det_err_cm_max': 'cm',
         'lost_pct': '%', 'c_mean': '', 'fps_mean': 'fps', 'proc_ms_mean': 'ms', 'proc_ms_p95': 'ms',
         'track_rms_cm': 'cm', 'track_max_cm': 'cm', 'track_pct3': '%', 'n_lost': 'lan', 'duration_s': 's',
         'smooth_wz': 'xung/s²', 'completed_pct': '%', 'cpu_temp_max': '°C', 'frames': 'khung', 'n_labels': 'khung'}


def _f(v):
    try:
        return float(v) if v not in (None, '') else None
    except ValueError:
        return None


def stats(vals):
    """-> dict n, mean, sd, min, max, ci95 (None neu khong co du lieu). sd/ci95 can n >= 2."""
    v = [x for x in vals if x is not None and not (isinstance(x, float) and math.isnan(x))]
    n = len(v)
    if n == 0:
        return {'n': 0, 'mean': None, 'sd': None, 'min': None, 'max': None, 'ci95': None}
    m = sum(v) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n >= 2 else None
    t = T975[n - 2] if 2 <= n <= 31 else 1.96
    return {'n': n, 'mean': m, 'sd': sd, 'min': min(v), 'max': max(v), 'ci95': (t * sd / math.sqrt(n)) if sd is not None else None}


def load_runs(base, exp=None):
    out = []
    if not os.path.isdir(base):
        return out
    for d in sorted(os.listdir(base)):
        p = os.path.join(base, d, 'meta.yaml')
        if not os.path.exists(p):
            continue
        meta = yaml.safe_load(open(p)) or {}
        if exp and meta.get('exp') != exp:
            continue
        out.append({'dir': os.path.join(base, d), 'meta': meta})
    return out


def read_csv(p):
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return list(csv.DictReader(f))


def run_metrics(run_dir, meta=None):
    meta = meta or yaml.safe_load(open(os.path.join(run_dir, 'meta.yaml')))
    rows = read_csv(os.path.join(run_dir, 'frames.csv'))
    m = {'run': os.path.basename(run_dir.rstrip('/')), 'exp': meta.get('exp'), 'cond': meta.get('cond'),
         'method': meta.get('method'), 'result': meta.get('result'), 'final_state': meta.get('final_state'),
         'frames': len(rows), 'dropped': meta.get('dropped')}
    m['completed_pct'] = 100.0 if meta.get('result') == 'ok' else (0.0 if meta.get('result') else None)
    for k, v in (meta.get('measures') or {}).items():
        m['measure_' + k] = v
    ts = [_f(r.get('t')) for r in rows]
    ts = [t for t in ts if t is not None]
    m['duration_s'] = meta.get('duration_s') or ((ts[-1] - ts[0]) if len(ts) > 1 else None)
    fps = [_f(r.get('fps')) for r in rows if _f(r.get('fps'))]
    m['fps_mean'] = sum(fps) / len(fps) if fps else None
    pm = sorted(x for x in (_f(r.get('proc_ms')) for r in rows) if x is not None)
    m['proc_ms_mean'] = sum(pm) / len(pm) if pm else None
    m['proc_ms_p95'] = pm[min(len(pm) - 1, int(0.95 * len(pm)))] if pm else None
    tr = [r for r in rows if r.get('mode') in TRACK_MODES]
    m['lost_pct'] = 100.0 * sum(1 for r in tr if r.get('found') in ('0', 'False', '')) / len(tr) if tr else None
    n_lost, run = 0, 0
    for r in tr:
        if r.get('found') in ('0', 'False', ''):
            run += 1
            if run == LOST_MIN_FRAMES:
                n_lost += 1
        else:
            run = 0
    m['n_lost'] = n_lost if tr else None
    wz = [(_f(r.get('t')), _f(r.get('wz'))) for r in rows]
    wz = [x for x in wz if x[0] is not None and x[1] is not None]
    if len(wz) > 1 and wz[-1][0] > wz[0][0]:
        m['smooth_wz'] = sum(abs(b[1] - a[1]) for a, b in zip(wz, wz[1:])) / (wz[-1][0] - wz[0][0])
    else:
        m['smooth_wz'] = None
    cs = [_f(r.get('c')) for r in rows if _f(r.get('c')) is not None]
    m['c_mean'] = sum(cs) / len(cs) if cs else None
    temps = [_f(r.get('cpu_temp_c')) for r in rows if _f(r.get('cpu_temp_c')) is not None]
    m['cpu_temp_max'] = max(temps) if temps else None
    # ----- theo nhan -----
    labels = read_csv(os.path.join(run_dir, 'labels.csv'))
    m['n_labels'] = len(labels)
    by_img = {r['img']: r for r in rows if r.get('img')}
    tp = tn = fp = fn = 0
    det_err, track = [], []
    for lb in labels:
        fr = by_img.get(lb['img'])
        if fr is None:
            continue
        truth = lb.get('has_line') == '1'
        found = fr.get('found') in ('1', 'True')
        tp += truth and found
        tn += (not truth) and (not found)
        fp += (not truth) and found
        fn += truth and (not found)
        if truth and found and _f(fr.get('g_offset_mm')) is not None and _f(lb.get('off_mm')) is not None:
            det_err.append(abs(_f(fr['g_offset_mm']) - _f(lb['off_mm'])) / 10.0)
        if truth and _f(lb.get('off_mm')) is not None and fr.get('mode') in FOLLOW_MODES:
            track.append(abs(_f(lb['off_mm'])) / 10.0)
    nl = tp + tn + fp + fn
    m['det_acc_pct'] = 100.0 * (tp + tn) / nl if nl else None
    m['det_fp_pct'] = 100.0 * fp / (fp + tn) if (fp + tn) else None
    m['det_fn_pct'] = 100.0 * fn / (fn + tp) if (fn + tp) else None
    m['det_err_cm_mean'] = sum(det_err) / len(det_err) if det_err else None
    m['det_err_cm_max'] = max(det_err) if det_err else None
    m['track_rms_cm'] = math.sqrt(sum(x * x for x in track) / len(track)) if track else None
    m['track_max_cm'] = max(track) if track else None
    m['track_pct3'] = 100.0 * sum(1 for x in track if x < 3.0) / len(track) if track else None
    return m


def summarize(exp, runs, exp_cfg):
    """-> list dong tong hop. Moi (dieu kien x phuong phap) trong experiments.yaml deu co dong, chua chay -> n = 0."""
    metrics = [run_metrics(r['dir'], r['meta']) for r in runs]
    keys = KEY_METRICS.get(exp, ['duration_s'])
    combos = [(c, me) for c in (exp_cfg.get('conditions') or {}) for me in (exp_cfg.get('methods') or [])]
    for mt in metrics:                             # lan chay ngoai cau hinh (ma moi) van hien
        if (mt['cond'], mt['method']) not in combos:
            combos.append((mt['cond'], mt['method']))
    out = []
    for c, me in combos:
        grp = [mt for mt in metrics if mt['cond'] == c and mt['method'] == me]
        row = {'cond': c, 'method': me, 'runs': len(grp), 'need': exp_cfg.get('repeats')}
        for k in keys:
            row[k] = stats([mt.get(k) for mt in grp])
        out.append(row)
    return metrics, out


def fmt(s, digits=2):
    if s is None or s['n'] == 0 or s['mean'] is None:
        return NOT_MEASURED
    txt = '%.*f' % (digits, s['mean'])
    if s['sd'] is not None:
        txt += ' ± %.*f' % (digits, s['ci95'])
    return txt + (' (n=%d)' % s['n'])


def write_outputs(exp, exp_cfg, metrics, summary, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    if metrics:
        keys = sorted({k for mt in metrics for k in mt})
        first = ['run', 'exp', 'cond', 'method', 'result']
        keys = first + [k for k in keys if k not in first]
        with open(os.path.join(out_dir, 'runs.csv'), 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(metrics)
    mk = KEY_METRICS.get(exp, ['duration_s'])
    with open(os.path.join(out_dir, 'summary.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['cond', 'method', 'runs', 'need'] + ['%s_%s' % (k, s) for k in mk for s in ('n', 'mean', 'sd', 'min', 'max', 'ci95')])
        for r in summary:
            w.writerow([r['cond'], r['method'], r['runs'], r['need']] +
                       [('' if r[k][s] is None else round(r[k][s], 4)) for k in mk for s in ('n', 'mean', 'sd', 'min', 'max', 'ci95')])
    conds = exp_cfg.get('conditions') or {}
    with open(os.path.join(out_dir, 'summary.md'), 'w') as f:
        f.write('# %s — %s\n\n' % (exp, exp_cfg.get('name', '')))
        f.write('Giá trị: trung bình ± nửa khoảng tin cậy 95%% (phân phối t), n = số lần chạy có dữ liệu. '
                'Ô "%s" = chưa có dữ liệu thật.\n\n' % NOT_MEASURED)
        f.write('| Điều kiện | Phương pháp | Lần chạy | ' + ' | '.join('%s (%s)' % (k, UNITS.get(k, '')) for k in mk) + ' |\n')
        f.write('|' + '---|' * (3 + len(mk)) + '\n')
        for r in summary:
            d = conds.get(r['cond'], {}).get('desc', '')
            f.write('| %s %s | %s | %d / %s | ' % (r['cond'], ('(%s)' % d) if d else '', r['method'], r['runs'], r['need'] or '-') +
                    ' | '.join(fmt(r[k]) for k in mk) + ' |\n')
    _plots(exp, summary, mk, out_dir)


def _plots(exp, summary, keys, out_dir):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        return False                               # Pi khong co matplotlib: chi xuat bang
    for k in keys:
        rows = [r for r in summary if r[k]['n'] > 0]
        if not rows:
            continue
        labels = ['%s\n%s' % (r['cond'], r['method']) for r in rows]
        means = [r[k]['mean'] for r in rows]
        errs = [r[k]['ci95'] or 0 for r in rows]
        fig, ax = plt.subplots(figsize=(max(4, 0.9 * len(rows) + 2), 3.2))
        ax.bar(range(len(rows)), means, yerr=errs, capsize=4, color='#4c78a8')
        ax.set_xticks(range(len(rows)))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_ylabel('%s (%s)' % (k, UNITS.get(k, '')))
        ax.set_title('%s — %s (thanh lỗi: CI95)' % (exp, k), fontsize=10)
        for i, r in enumerate(rows):
            ax.text(i, means[i], 'n=%d' % r[k]['n'], ha='center', va='bottom', fontsize=7)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, '%s.png' % k), dpi=150)
        plt.close(fig)
    return True


def progress(cfg, runs_dir):
    """-> list (exp, cond, method, done_ok, done_total, need)."""
    runs = load_runs(runs_dir)
    out = []
    for exp, ex in (cfg.get('experiments') or {}).items():
        for c in ex.get('conditions') or {}:
            for me in ex.get('methods') or []:
                grp = [r for r in runs if r['meta'].get('exp') == exp and r['meta'].get('cond') == c and r['meta'].get('method') == me]
                ok = sum(1 for r in grp if r['meta'].get('result') == 'ok')
                out.append((exp, c, me, ok, len(grp), ex.get('repeats', 1)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('exp', nargs='?')
    ap.add_argument('--progress', action='store_true')
    ap.add_argument('--config', default=os.path.join(HERE, 'experiments.yaml'))
    ap.add_argument('--runs')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(HERE), 'report_assets'))
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    runs_dir = a.runs or os.path.join(HERE, cfg.get('runs_dir', 'runs'))
    if a.progress or not a.exp:
        cur = None
        for exp, c, me, ok, tot, need in progress(cfg, runs_dir):
            if exp != cur:
                cur = exp
                print('\n%s — %s' % (exp, cfg['experiments'][exp].get('name', '')))
            bar = '#' * min(ok, need) + '.' * max(0, need - ok)
            print('  %-8s %-3s  [%s] %d/%d ok%s' % (c, me, bar, ok, need, ('  (+%d loi/dung)' % (tot - ok)) if tot > ok else ''))
        return
    ex = cfg['experiments'].get(a.exp)
    if ex is None:
        sys.exit('khong co %s trong %s' % (a.exp, a.config))
    runs = load_runs(runs_dir, a.exp)
    metrics, summary = summarize(a.exp, runs, ex)
    out_dir = os.path.join(a.out, a.exp)
    write_outputs(a.exp, ex, metrics, summary, out_dir)
    print(open(os.path.join(out_dir, 'summary.md')).read())
    print('-> %s (%d lan chay)' % (out_dir, len(runs)))


if __name__ == '__main__':
    main()
