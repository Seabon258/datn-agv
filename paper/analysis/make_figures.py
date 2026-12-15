#!/usr/bin/env python3
"""Result figures (Fig. 9-22) from results/*.csv|json.   cd /home/bon/datn/paper && python3 analysis/make_figures.py

Every figure is saved as figures/figNN.png (300 dpi) and figures/figNN.pdf (vector). Method colours are fixed per
entity (validated with the dataviz palette validator, light mode): M1 aqua #00b894, M2a blue #257de0,
M3 orange #f47230; marker shape is a secondary encoding (M1 square, M2a circle, M3 triangle) because two colours are
below 3:1 contrast on white. Figures whose data do not exist (Fig. 12 physical, Fig. 14 real images per condition,
Fig. 22 Pi timing) are not generated; the manuscript keeps a [[TODO-DATA]] placeholder.
"""
import csv
import glob
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, 'figures')
os.makedirs(FIG, exist_ok=True)
COL = {'M1': '#00b894', 'M2': '#257de0', 'M3': '#f47230'}
MRK = {'M1': 's', 'M2': 'o', 'M3': '^'}
LAB = {'M1': 'M1', 'M2': 'M2a', 'M3': 'M3'}
CONDS = ['NORMAL', 'DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS', 'STRAFE']
INK, INK2, GRID = '#222222', '#555555', '#dddddd'
plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Liberation Serif', 'DejaVu Serif'], 'font.size': 8,
                     'axes.edgecolor': INK2, 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
                     'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True, 'grid.color': GRID,
                     'grid.linewidth': 0.5, 'axes.axisbelow': True, 'legend.frameon': False, 'lines.linewidth': 1.2,
                     'savefig.dpi': 300})


def save(fig, n):
    fig.savefig(os.path.join(FIG, 'fig%02d.png' % n), bbox_inches='tight')
    fig.savefig(os.path.join(FIG, 'fig%02d.pdf' % n), bbox_inches='tight')
    plt.close(fig)
    print('fig%02d' % n)


def rcsv(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def trace(cond, m):
    rows = rcsv(os.path.join(ROOT, 'results', 'sim', 'traces', '%s_%s_s0.csv' % (cond, m)))
    out = {}
    for k in rows[0]:
        try:
            out[k] = np.array([np.nan if r[k] == '' else float(r[k]) for r in rows])
        except ValueError:
            out[k] = np.array([r[k] for r in rows])
    return out


def shade_deg(ax, tr):
    z = tr['in_deg'] > 0
    if z.any():
        ax.axvspan(tr['t'][z][0], tr['t'][z][-1], color='#000000', alpha=0.07, lw=0)


# ------------------------------------------------------------------ Fig. 9 confidence distributions (replay)
def fig9():
    xs = {0: [], 1: []}
    for p in glob.glob(os.path.join(ROOT, 'results', 'replay', 'tape46', 'trip_*.csv')):
        for r in rcsv(p):
            xs[int(r['found'])].append(float(r['c']))
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    bins = np.linspace(0, 1, 41)
    ax.hist(xs[1], bins, color='#257de0', alpha=0.85, label='line detected (n = %d)' % len(xs[1]), edgecolor='white', lw=0.3)
    ax.hist(xs[0], bins, color='#7a7a7a', alpha=0.75, label='no line detected (n = %d)' % len(xs[0]), edgecolor='white',
            lw=0.3, hatch='///')
    for v, lab in ((0.1, '$c_{use}$'), (0.6, '$c_{reacq}$')):
        ax.axvline(v, color=INK2, lw=0.8, ls='--')
        ax.text(v, ax.get_ylim()[1] * 0.95, ' ' + lab, color=INK2, fontsize=7, va='top')
    ax.set_xlabel('camera confidence $c_k$')
    ax.set_ylabel('frames')
    ax.legend(fontsize=7, loc='lower center', bbox_to_anchor=(0.5, 1.02), ncol=1)
    save(fig, 9)


# ------------------------------------------------------------------ Fig. 10 example frames (replay)
def fig10():
    import cv2
    picks = [('/home/bon/Videos/AGV_pi_raw/trip_0108_raw.avi', 108, 'hi'),
             ('/home/bon/Videos/AGV_pi_raw/trip_0105_raw.avi', 105, 'found_low'),
             ('/home/bon/Videos/AGV_pi_raw/trip_0108_raw.avi', 108, 'notfound')]
    fig, axs = plt.subplots(1, 3, figsize=(6.6, 1.9))
    for ax, (vid, tid, kind) in zip(axs, picks):
        rows = rcsv(os.path.join(ROOT, 'results', 'replay', 'tape46', 'trip_%04d.csv' % tid))
        if kind == 'hi':
            r = max((x for x in rows if x['found'] == '1'), key=lambda x: float(x['c']))
        elif kind == 'found_low':
            cand = [x for x in rows if x['found'] == '1']
            r = sorted(cand, key=lambda x: float(x['c']))[len(cand) // 2]
        else:
            cand = [x for x in rows if x['found'] == '0']
            r = sorted(cand, key=lambda x: float(x['c']))[len(cand) // 2]
        cap = cv2.VideoCapture(vid)
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(r['frame']))
        ok, fr = cap.read()
        cap.release()
        ax.imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title('trip %d, frame %s: %s\n$c$ = %.2f (bands %.2f, align %.2f, pixels %.2f, image %.2f)' % (
            tid, r['frame'], 'line detected' if r['found'] == '1' else 'no line detected', float(r['c']),
            float(r['c_bands']), float(r['c_align']), float(r['c_pixels']), float(r['c_image'])), fontsize=6.5)
    fig.tight_layout()
    save(fig, 10)


# ------------------------------------------------------------------ Fig. 11 RMS per condition (simulation)
def fig11():
    S = {(r['cond'], r['method']): r for r in rcsv(os.path.join(ROOT, 'results', 'sim', 'summary_v025.csv'))}
    fig, ax = plt.subplots(figsize=(6.6, 2.4))
    x = np.arange(len(CONDS))
    for j, m in enumerate(('M1', 'M2', 'M3')):
        mean = np.array([float(S[(c, m)]['rms_mm_mean']) for c in CONDS])
        lo = mean - np.array([float(S[(c, m)]['rms_mm_ci_lo']) for c in CONDS])
        hi = np.array([float(S[(c, m)]['rms_mm_ci_hi']) for c in CONDS]) - mean
        comp = np.array([float(S[(c, m)]['completed_mean']) for c in CONDS])
        xx = x + (j - 1) * 0.27
        bars = ax.bar(xx, mean, 0.25, color=COL[m], label=LAB[m], edgecolor='white', lw=0.6)
        for b, cp in zip(bars, comp):
            if cp < 1:
                b.set_hatch('////'); b.set_alpha(0.45)
        ax.errorbar(xx, mean, yerr=[lo, hi], fmt='none', ecolor=INK, elinewidth=0.7, capsize=1.5)
    ax.set_xticks(x, CONDS)
    ax.set_ylabel('RMS lateral error (mm)')
    ax.legend(ncol=3, fontsize=7, loc='upper left')
    ax.text(0.99, 0.97, 'hatched: run stopped before the end of the route (0 % completion)\nerror bars: 95 % CI, n = 10',
            transform=ax.transAxes, ha='right', va='top', fontsize=6.5, color=INK2)
    save(fig, 11)


# ------------------------------------------------------------------ Fig. 13 error profiles
def fig13():
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.1), sharey=True)
    for ax, cond in zip(axs, ('NORMAL', 'GAP20')):
        for m in ('M1', 'M2', 'M3'):
            tr = trace(cond, m)
            ax.plot(tr['s'], tr['d_true_mm'], color=COL[m], label=LAB[m], lw=1.0)
            ax.plot(tr['s'][-1], tr['d_true_mm'][-1], MRK[m], color=COL[m], ms=4)
        tr = trace(cond, 'M3')
        z = tr['in_deg'] > 0
        if z.any() and cond != 'NORMAL':
            ax.axvspan(tr['s'][z][0], tr['s'][z][-1], color='#000', alpha=0.07, lw=0)
        ax.set_title(cond + ' (seed 0)', fontsize=8)
        ax.set_xlabel('distance along route (m)')
    axs[0].set_ylabel('true lateral error $d$ (mm)')
    axs[0].legend(ncol=3, fontsize=7)
    fig.tight_layout()
    save(fig, 13)


# ------------------------------------------------------------------ Fig. 15 visual degradation: max error
def fig15():
    S = {(r['cond'], r['method']): r for r in rcsv(os.path.join(ROOT, 'results', 'sim', 'summary_v025.csv'))}
    conds = ['DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS']
    fig, ax = plt.subplots(figsize=(6.6, 2.2))
    x = np.arange(len(conds))
    for j, m in enumerate(('M2', 'M3')):
        mean = np.array([float(S[(c, m)]['max_mm_mean']) for c in conds])
        sd = np.array([float(S[(c, m)]['max_mm_sd']) for c in conds])
        ax.bar(x + (j - 0.5) * 0.36, mean, 0.34, yerr=sd, color=COL[m], label=LAB[m], edgecolor='white',
               error_kw={'elinewidth': 0.7, 'capsize': 1.5, 'ecolor': INK})
    ax.set_xticks(x, conds)
    ax.set_ylabel('maximum lateral error (mm)')
    ax.legend(fontsize=7, loc='upper left')
    save(fig, 15)


# ------------------------------------------------------------------ Fig. 16 false detections and gating (GLARE)
def fig16():
    fig, axs = plt.subplots(2, 1, figsize=(6.6, 3.0), sharex=True)
    for ax, m in zip(axs, ('M2', 'M3')):
        tr = trace('GLARE', m)
        fk = tr['fake'] > 0
        ax.plot(tr['t'], tr['d_true_mm'], color=INK, lw=1.0, label='true $d$')
        ax.plot(tr['t'], tr['d_est_mm'], color=COL[m], lw=1.0, label='%s estimate used by controller' % LAB[m])
        ax.scatter(tr['t'][fk], tr['z_d_mm'][fk], s=6, color='#c0392b', marker='x', lw=0.7, label='false measurement')
        ax.scatter(tr['t'][~fk], tr['z_d_mm'][~fk], s=2, color='#999999', lw=0, label='true measurement')
        shade_deg(ax, tr)
        ax.set_ylabel('lateral (mm)')
        ax.set_title('GLARE, seed 0 – %s' % LAB[m], fontsize=8)
        ax.legend(ncol=4, fontsize=6.5, loc='lower left')
    axs[1].set_xlabel('time (s)')
    fig.tight_layout()
    save(fig, 16)


# ------------------------------------------------------------------ Fig. 17 EKF during line loss (GAP20)
def fig17():
    tr = trace('GAP20', 'M3')
    fig, axs = plt.subplots(2, 1, figsize=(6.6, 2.8), sharex=True)
    t = tr['t']
    axs[0].plot(t, tr['d_true_mm'], color=INK, lw=1.0, label='true $d$')
    axs[0].plot(t, tr['d_est_mm'], color=COL['M3'], lw=1.0, label='EKF $\\hat d$')
    axs[0].fill_between(t, tr['d_est_mm'] - 2 * tr['sd_mm'], tr['d_est_mm'] + 2 * tr['sd_mm'], color=COL['M3'], alpha=0.2,
                        lw=0, label='$\\hat d \\pm 2\\sigma_d$')
    axs[0].set_ylabel('lateral (mm)')
    axs[0].legend(ncol=3, fontsize=7)
    axs[1].plot(t, tr['sd_mm'], color=COL['M3'], lw=1.0)
    deg = np.array([s == 'DEGRADED' for s in tr['state']])
    axs[1].fill_between(t, 0, np.nanmax(tr['sd_mm']), where=deg, color='#7a7a7a', alpha=0.25, lw=0, step='mid')
    axs[1].text(0.01, 0.9, 'grey: DEGRADED state', transform=axs[1].transAxes, fontsize=6.5, color=INK2, va='top')
    axs[1].set_ylabel('$\\sigma_d$ (mm)')
    axs[1].set_xlabel('time (s)')
    for ax in axs:
        shade_deg(ax, tr)
    a = np.where(tr['in_deg'] > 0)[0]
    for ax in axs:
        ax.set_xlim(t[a[0]] - 2, t[a[-1]] + 3)
    fig.tight_layout()
    save(fig, 17)


# ------------------------------------------------------------------ Fig. 18 before / during / after GAP20
def fig18():
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    for m in ('M1', 'M2', 'M3'):
        tr = trace('GAP20', m)
        ax.plot(tr['s'], tr['d_true_mm'], color=COL[m], label=LAB[m])
        ax.plot(tr['s'][-1], tr['d_true_mm'][-1], MRK[m], color=COL[m], ms=4)
    tr = trace('GAP20', 'M3')
    z = tr['in_deg'] > 0
    ax.axvspan(tr['s'][z][0], tr['s'][z][-1], color='#000', alpha=0.1, lw=0)
    ax.set_xlim(1.2, 2.8)
    ax.set_xlabel('distance along route (m)')
    ax.set_ylabel('true lateral error (mm)')
    ax.legend(fontsize=7)
    save(fig, 18)


# ------------------------------------------------------------------ Fig. 19 angular velocity commands
def fig19():
    fig, ax = plt.subplots(figsize=(6.6, 2.0))
    for m in ('M2', 'M3'):
        tr = trace('NORMAL', m)
        ax.plot(tr['t'], tr['wz'], color=COL[m], lw=0.8, label=LAB[m] + (' (M1 identical in NORMAL)' if m == 'M2' else ''))
    ax.set_xlabel('time (s)')
    ax.set_ylabel('$\\omega$ command (rad/s)')
    ax.legend(fontsize=7, ncol=2)
    ax.set_title('NORMAL, seed 0', fontsize=8)
    save(fig, 19)


# ------------------------------------------------------------------ Fig. 20 confidence, sigma, speed (DARK, M3)
def fig20():
    tr = trace('DARK', 'M3')
    fig, axs = plt.subplots(3, 1, figsize=(6.6, 3.2), sharex=True)
    axs[0].plot(tr['t'], tr['c'], color='#257de0', lw=0.6)
    axs[0].set_ylabel('$c_k$')
    axs[1].plot(tr['t'], tr['sd_mm'], color=COL['M3'], lw=0.9)
    axs[1].set_ylabel('$\\sigma_d$ (mm)')
    axs[2].plot(tr['t'], tr['v'], color=COL['M3'], lw=0.9, label='M3')
    tr2 = trace('DARK', 'M2')
    axs[2].plot(tr2['t'], tr2['v'], color=COL['M2'], lw=0.9, ls='--', label='M2a')
    axs[2].set_ylabel('$v$ (m/s)')
    axs[2].set_xlabel('time (s)')
    axs[2].legend(fontsize=7, ncol=2)
    for ax in axs:
        shade_deg(ax, tr)
    axs[0].set_title('DARK, seed 0 (grey band: degraded zone)', fontsize=8)
    fig.tight_layout()
    save(fig, 20)


# ------------------------------------------------------------------ Fig. 21 processing time (laptop replay)
def fig21():
    det, conf = [], []
    for p in glob.glob(os.path.join(ROOT, 'results', 'replay', 'tape46', 'trip_*.csv')):
        for r in rcsv(p):
            det.append(float(r['det_ms'])); conf.append(float(r['conf_ms']))
    fig, ax = plt.subplots(figsize=(3.4, 2.1))
    bins = np.linspace(0, 4, 81)
    ax.hist(det, bins, color='#257de0', alpha=0.85, label='line detection', edgecolor='white', lw=0.3)
    ax.hist(conf, bins, color=COL['M3'], alpha=0.75, label='confidence estimation', edgecolor='white', lw=0.3, hatch='///')
    ax.set_xlabel('time per frame (ms), laptop CPU')
    ax.set_ylabel('frames')
    ax.legend(fontsize=7)
    save(fig, 21)


# ------------------------------------------------------------------ Fig. 22 Pi vs laptop timing (summary data)
def fig22():
    P1 = json.load(open(os.path.join(ROOT, 'results', 'replay', 'pi_timing.json')))
    P2 = json.load(open(os.path.join(ROOT, 'results', 'replay', 'pi_timing_run2.json')))
    L = json.load(open(os.path.join(ROOT, 'results', 'replay', 'laptop_timing_trip108.json')))
    keys = [('detector_ms', 'line\ndetection'), ('confidence_ms', 'camera\nconfidence'), ('ekf_ctrl_ms', 'EKF +\ncontroller'),
            ('M3_total_ms', 'total M3')]
    fig, ax = plt.subplots(figsize=(5.0, 2.3))
    x = np.arange(len(keys))
    for j, (d, lab, col, hatch) in enumerate(((P1, 'Raspberry Pi 4, run 1', '#257de0', ''),
                                              (P2, 'Raspberry Pi 4, run 2', '#7fb1ef', '///'),
                                              (L, 'laptop', '#7a7a7a', ''))):
        med = np.array([d[k]['median'] for k, _ in keys]); p95 = np.array([d[k]['p95'] for k, _ in keys])
        xx = x + (j - 1) * 0.27
        ax.bar(xx, med, 0.25, color=col, hatch=hatch, edgecolor='white', lw=0.5, label=lab)
        ax.errorbar(xx, med, yerr=[np.zeros_like(med), p95 - med], fmt='none', ecolor=INK, elinewidth=0.7, capsize=1.5)
    ax.axhline(1000 / 30, color='#c0392b', lw=0.8, ls='--')
    ax.text(len(keys) - 0.5, 1000 / 30, '33.3 ms frame period (30 fps)', color='#c0392b', ha='right', va='bottom', fontsize=6.5)
    ax.set_xticks(x, [l for _, l in keys])
    ax.set_ylabel('time per frame (ms)')
    ax.set_ylim(0, 40)
    ax.legend(fontsize=6.5, loc='upper left', bbox_to_anchor=(0.0, 0.86))
    ax.text(0.99, 0.80, 'bar: median; whisker: 95th percentile', transform=ax.transAxes, ha='right', fontsize=6.5, color=INK2)
    save(fig, 22)


# ------------------------------------------------------------------ Fig. 14 real camera frames, 2026-12-09 runs
def fig14():
    import cv2
    d = os.path.join(ROOT, 'data', 'physical', 'img_20261209')
    sel = {l.split()[0]: l.split() for l in open(os.path.join(d, 'selection.txt')) if l.strip()}
    order = [('S1', 'normal light'), ('DARKMILD', 'mildly dark'), ('DARK', 'dark: no line detected'),
             ('GLARE', 'torch glare'), ('COVER', 'paper at one tape edge'), ('PAPER', 'paper sheet across tape')]
    fig, axs = plt.subplots(2, 3, figsize=(6.6, 4.0))
    for ax, (lab, title) in zip(axs.ravel(), order):
        _, run, f, found, c, br, sat = sel[lab]
        im = cv2.imread(os.path.join(d, '%s_%s_%s' % (lab, run[9:15], f)))
        ax.imshow(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title('%s\nbrightness %s, c = %.2f%s' % (title, br, float(c), '' if found == '1' else ' (no line)'), fontsize=7)
    fig.tight_layout()
    save(fig, 14)


if __name__ == '__main__':
    for f in (fig9, fig10, fig11, fig13, fig15, fig16, fig17, fig18, fig19, fig20, fig21, fig22, fig14):
        f()
