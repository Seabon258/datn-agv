#!/usr/bin/env python3
"""Schematic figures Fig. 1-8 (graphviz + matplotlib), PNG 300 dpi + PDF.

    cd /home/bon/datn/paper && python3 analysis/make_diagrams.py

Content is taken from the code / docs, not invented:
  Fig. 1  docs/AGV_HARDWARE.md (UART 460800 8N1, PA2/PA3; MPU6050 I2C; 4 x DRV8871 + JGB37 Hall encoders) and
          pi/ (line_follow, fusion, lidar) - the lift (TMC2209) is shown greyed as it is outside this study.
  Fig. 2  X-type Mecanum layout (Eq. (5)), l_x + l_y = 274 mm (config.yaml), camera visible floor from
          ground_calib.json (d_bottom_mm), LiDAR longitudinal offset ~40 mm (CLAUDE.md). Other positions qualitative.
  Fig. 3  ground_calib.json (2026-11-23) curves X(v), s(v) + a real frame (trip 108, highest-confidence frame) processed by the vehicle detector.
  Fig. 5  components computed by pi/fusion/camera_confidence.py on the same real frame; g_b and c_pixels(q) curves
          with the Table 3 parameters.
"""
import json
import os
import subprocess
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.patches as mp  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = os.path.join(os.path.dirname(ROOT), 'pi')
sys.path.insert(0, PI)
FIG = os.path.join(ROOT, 'figures')
FONT = 'Liberation Serif'
plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Liberation Serif', 'DejaVu Serif'], 'font.size': 8,
                     'savefig.dpi': 300})
BLUE, ORANGE, GREY, INK = '#257de0', '#f47230', '#7a7a7a', '#222222'


def _html(label):
    """'a_{b}' / 'a_b' / '^{T}' -> graphviz HTML label with <SUB>/<SUP>; '\\n' -> <BR/>."""
    import re
    t = label.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    t = re.sub(r'_\{([^}]*)\}', r'<SUB>\1</SUB>', t)
    t = re.sub(r'\^\{([^}]*)\}', r'<SUP>\1</SUP>', t)
    t = re.sub(r'(?<=[A-Za-zσψωθκv̂d̂ψ̂x̂Pz])_([A-Za-z0-9]+)', r'<SUB>\1</SUB>', t)
    t = re.sub(r'\^([A-Z0-9])', r'<SUP>\1</SUP>', t)
    return '<' + t.replace('\\n', '<BR/>') + '>'


def dot(n, src):
    import re
    src = re.sub(r'label="((?:[^"\\]|\\.)*)"', lambda m: 'label=' + _html(m.group(1)), src)
    p = os.path.join(FIG, 'fig%02d' % n)
    open(p + '.dot', 'w').write(src)
    subprocess.run(['dot', '-Tpng', '-Gdpi=300', p + '.dot', '-o', p + '.png'], check=True)
    subprocess.run(['dot', '-Tpdf', p + '.dot', '-o', p + '.pdf'], check=True)
    print('fig%02d' % n)


HEAD = ('digraph G {{ graph [rankdir={rd}, fontname="{f}", fontsize=10, nodesep=0.25, ranksep=0.35, pad=0.1, '
        'splines=ortho]; node [shape=box, style="rounded,filled", fillcolor="#f4f7fb", color="#2a5d9f", '
        'fontname="{f}", fontsize=10, margin="0.12,0.06"]; edge [fontname="{f}", fontsize=8, color="#444444", '
        'arrowsize=0.6];\n')


def fig1():
    s = HEAD.format(rd='LR', f=FONT) + '''
subgraph cluster_s { label="Sensors"; style=rounded; color="#999999";
  cam [label="USB camera\\n320 × 240, 30 fps"]; lidar [label="Camsense 360° LiDAR"];
  enc [label="4 × Hall encoders\\n(JGB37 motors)"]; imu [label="MPU6050 IMU\\n(gyroscope)"]; }
subgraph cluster_pi { label="Raspberry Pi 4 Model B (Python)"; style=rounded; color="#2a5d9f";
  det [label="Line detection +\\nfloor calibration"]; conf [label="Camera confidence"];
  ekf [label="Confidence-adaptive EKF\\n+ verified reacquisition"]; ctl [label="Adaptive controller"];
  safe [label="LiDAR safety\\narbitration", fillcolor="#fdeee6", color="#c0562a"]; }
subgraph cluster_mcu { label="STM32F411 (C, HAL)"; style=rounded; color="#2a5d9f";
  pid [label="Wheel-speed PID\\n+ gyro heading stabilization"]; odo [label="Encoder / gyro\\nacquisition"]; }
drv [label="4 × DRV8871\\nmotor drivers"]; mot [label="4 Mecanum wheels\\n(X configuration)"];
cam -> det -> conf; det -> ekf; conf -> ekf; ekf -> ctl -> safe; lidar -> safe;
safe -> pid [xlabel="UART 460800 bd\\n(v, ω) commands"]; odo -> ekf [xlabel="UART telemetry\\n(odometry, gyro)"];
enc -> odo; imu -> odo [xlabel="I2C"]; pid -> drv -> mot;
}'''
    dot(1, s)


def fig4():
    s = HEAD.format(rd='LR', f=FONT) + '''
cam [label="Camera frame"]; det [label="Line detection\\n(mask, d_cam, ψ_cam)\\nEqs. (1)–(4)"];
conf [label="Camera confidence c_k\\nEqs. (13)–(18)"]; pred [label="EKF prediction\\n(odometry + gyro)\\nEqs. (10), (11), (19)–(21)"];
upd [label="Adaptive update\\nR = R0 / c²,\\nMahalanobis gating\\nEqs. (22)–(29)"]; re [label="TRACKING / DEGRADED\\nverified reacquisition"];
ctl [label="Gain-scheduled control\\n+ speed adaptation\\nEqs. (30)–(39)"]; safe [label="LiDAR safety\\narbitration", fillcolor="#fdeee6", color="#c0562a"];
out [label="(v, ω) → STM32"];
cam -> det -> conf; det -> upd; conf -> upd; pred -> upd; upd -> re; re -> upd [style=dashed];
upd -> ctl [xlabel="x̂, P"]; conf -> ctl [xlabel="c"]; ctl -> safe -> out;
}'''
    dot(4, s)


def fig6():
    s = HEAD.format(rd='TB', f=FONT) + '''
x0 [label="x̂_{k−1}, P_{k−1}"]; odo [label="v_x, v_y (encoders), ω (gyro)"];
pr [label="Prediction: x̂⁻_{k} = f(x̂_{k−1}, u_k),  P⁻_{k} = F P F^T + Q(v_y/v_x)"];
z [label="Camera z_k = [d_cam, ψ_cam]^T"]; c [label="Confidence c_k"];
R [label="R_k = R_0 / max(c_k, 0.05)²"];
g [label="D²_{k} = y^T S^{−1} y  <  9.21 ?", shape=diamond, fillcolor="#ffffff"];
up [label="Kalman gain, state update,\\nJoseph covariance update"]; rej [label="Reject: keep prediction,\\ncount rejections", fillcolor="#fdeee6", color="#c0562a"];
outp [label="x̂_k, P_k  →  controller (d̂, ψ̂, σ_d = √P_11)"];
x0 -> pr; odo -> pr; pr -> g; z -> g; c -> R -> g; g -> up [xlabel="yes"]; g -> rej [xlabel="no"]; up -> outp; rej -> outp;
}'''
    dot(6, s)


def fig7():
    s = HEAD.format(rd='LR', f=FONT) + '''
st [label="EKF: d̂, ψ̂, σ_d"]; c [label="c_k"];
gs [label="Gain scheduling\\nk_d = ω_{n}² / max(v, v_floor)\\nk_{ψ} = 2ζω_{n}"];
pr [label="Approach-angle limit\\nψ_ref = clip(−k_{d} d̂ / k_{ψ}, ±10°)"];
w [label="ω = −k_{ψ} (ψ̂ − ψ_ref)\\n|ω| ≤ 0.6 rad/s, |ω̇| ≤ 3 rad/s²"];
v [label="v_ref = v_max g(c) h(σ_d) a(ψ)\\nσ_d > σ_stop → stop\\n|v̇| ≤ 0.4 m/s²"];
safe [label="LiDAR STOP / SLOW,\\nstale data → stop", fillcolor="#fdeee6", color="#c0562a"]; out [label="(v, ω)"];
st -> gs -> pr -> w -> safe; st -> v; c -> v -> safe -> out; v -> gs [style=dashed, xlabel="v"];
}'''
    dot(7, s)


def fig8():
    s = ('digraph G { graph [rankdir=LR, fontname="%s", fontsize=10, pad=0.1, nodesep=0.6]; '
         'node [shape=ellipse, style=filled, fillcolor="#f4f7fb", color="#2a5d9f", fontname="%s", fontsize=11]; '
         'edge [fontname="%s", fontsize=8, color="#444444", arrowsize=0.6];\n' % (FONT, FONT, FONT)) + '''
T [label="TRACKING\\ncamera updates (c ≥ 0.1, gated)"];
D [label="DEGRADED\\nprediction (+ path memory)\\nspeed reduced by σ_d", fillcolor="#fdeee6", color="#c0562a"];
L [label="LOST (controller)\\nσ_d > σ_stop: stop and wait", shape=box, style="rounded,filled", fillcolor="#eeeeee", color="#777777"];
T -> D [label="5 frames without usable measurement\\nor 3 consecutive rejections"];
D -> T [label="n_good ≥ 5 (in gate: +1 if c ≥ 0.6, +0.5 if 0.1 ≤ c < 0.6;\\nout of gate resets) → P inflated to P_reacq"];
D -> T [label="reinit: 45 consistent frames (c ≥ 0.6, jump < 1 cm)\\noutside the gate → EKF reset, κ kept", style=dashed];
D -> L [label="σ_d > 5 cm", style=dotted]; L -> D [label="σ_d < 5 cm after\\nreacquisition", style=dotted];
}'''
    dot(8, s)


def fig2():
    fig, ax = plt.subplots(figsize=(4.6, 3.6))
    L, Wd = 0.30, 0.17                      # drawing half-sizes (schematic, l_x + l_y = 274 mm)
    ax.add_patch(mp.FancyBboxPatch((-L, -Wd), 2 * L, 2 * Wd, boxstyle='round,pad=0.01', fc='#e8eef8', ec='#2a5d9f', lw=1.2))
    wheels = {'FL': (L * 0.75, Wd + 0.05, 1), 'FR': (L * 0.75, -Wd - 0.05, -1), 'RL': (-L * 0.75, Wd + 0.05, -1),
              'RR': (-L * 0.75, -Wd - 0.05, 1)}
    for name, (x, y, sgn) in wheels.items():
        ax.add_patch(mp.FancyBboxPatch((x - 0.07, y - 0.035), 0.14, 0.07, boxstyle='round,pad=0.005', fc='white', ec='#2a5d9f'))
        for k in (-0.04, 0, 0.04):
            ax.plot([x + k - 0.02 * sgn, x + k + 0.02 * sgn], [y - 0.025, y + 0.025], color='#2a5d9f', lw=1.6)
        ax.text(x, y + (0.075 if y > 0 else -0.085), name, ha='center', fontsize=8, fontweight='bold')
    ax.annotate('', (0.16, 0), (0, 0), arrowprops=dict(arrowstyle='-|>', color=INK, lw=1.2))
    ax.annotate('', (0, 0.12), (0, 0), arrowprops=dict(arrowstyle='-|>', color=INK, lw=1.2))
    ax.text(0.10, 0.025, '$x$ (forward)', fontsize=8)
    ax.text(0.005, 0.125, '$y$ (left)', fontsize=8)
    ax.add_patch(mp.Arc((0, 0), 0.12, 0.12, theta1=200, theta2=320, color=ORANGE, lw=1.2))
    ax.annotate('', (0.048, -0.04), (0.04, -0.046), arrowprops=dict(arrowstyle='-|>', color=ORANGE, lw=1.0))
    ax.text(0.02, -0.085, '$\\omega$ (CCW +)', color=ORANGE, fontsize=8)
    ax.add_patch(mp.Rectangle((L - 0.06, -0.025), 0.05, 0.05, fc=BLUE, ec=INK))
    ax.text(L - 0.035, -0.06, 'camera', ha='center', fontsize=7, color=BLUE)
    ax.add_patch(mp.Polygon([[L, 0.03], [L + 0.33, 0.07], [L + 0.33, -0.07], [L, -0.03]], closed=True, fc=BLUE, alpha=0.12,
                            ec=BLUE, ls='--'))
    ax.text(L + 0.17, 0.085, 'camera field of view\n(floor ≥ 258 mm ahead of centre)', ha='center', fontsize=6.5, color=BLUE)
    ax.add_patch(mp.Circle((-0.17, -0.07), 0.035, fc='#fdeee6', ec='#c0562a'))
    ax.text(-0.125, -0.07, 'LiDAR (≈ 40 mm off\nthe longitudinal axis)', va='center', fontsize=6.5, color='#c0562a')
    ax.add_patch(mp.Rectangle((-0.16, 0.03), 0.06, 0.04, fc='#eeeeee', ec=INK))
    ax.text(-0.13, 0.08, 'IMU', ha='center', fontsize=7)
    ax.annotate('', (L * 0.75, -Wd - 0.17), (0, -Wd - 0.17), arrowprops=dict(arrowstyle='<->', color=GREY))
    ax.text(L * 0.375, -Wd - 0.20, '$l_x$', ha='center', fontsize=8)
    ax.annotate('', (-L - 0.07, Wd + 0.05), (-L - 0.07, 0), arrowprops=dict(arrowstyle='<->', color=GREY))
    ax.text(-L - 0.11, (Wd + 0.05) / 2, '$l_y$', va='center', fontsize=8)
    ax.text(-0.42, -0.46, 'X-type rollers; $l_x + l_y$ = 274 mm (identified). Sensor positions are schematic.',
            fontsize=6.5, color=GREY)
    ax.set_xlim(-0.45, 0.68); ax.set_ylim(-0.48, 0.34); ax.set_aspect('equal'); ax.axis('off')
    fig.savefig(os.path.join(FIG, 'fig02.png'), bbox_inches='tight'); fig.savefig(os.path.join(FIG, 'fig02.pdf'), bbox_inches='tight')
    plt.close(fig)
    print('fig02')


def _frame():
    import cv2
    import yaml
    from line_vision import LineDetector
    cfg = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))
    gcal = json.load(open(os.path.join(PI, 'ground_calib.json')))
    import csv
    rows = list(csv.DictReader(open(os.path.join(ROOT, 'results', 'replay', 'tape34', 'trip_0108.csv'))))
    best = max((x for x in rows if x['found'] == '1'), key=lambda x: float(x['c']))   # same frame as Fig. 10 (left)
    cap = cv2.VideoCapture('/home/bon/Videos/AGV_pi_raw/trip_0108_raw.avi')
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(best['frame']))
    ok, fr = cap.read()
    cap.release()
    det = LineDetector(dict(cfg['line']), gcal)
    r = det.process(fr)
    return fr, det, r, cfg, gcal


def fig3():
    import cv2
    from line_vision import ground_dist_mm, ground_scale
    fr, det, r, cfg, g = _frame()
    h, w = fr.shape[:2]
    y0 = int(h * cfg['line']['roi_top'])
    m = det.last_mask
    rows, cx = [], []
    for yy in range(0, m.shape[0], 6):
        xs = np.nonzero(m[yy])[0]
        if len(xs) > 3:
            rows.append(y0 + yy); cx.append(xs.mean())
    rows, cx = np.array(rows), np.array(cx)
    fig, axs = plt.subplots(1, 3, figsize=(6.8, 2.2), gridspec_kw={'width_ratios': [1.2, 1, 1]})
    axs[0].imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    axs[0].axhline(y0, color='white', lw=0.8, ls='--')
    axs[0].plot(cx, rows, '.', color=ORANGE, ms=3)
    axs[0].axvline(w / 2, color='white', lw=0.6)
    axs[0].set_title('(a) image: line centres (u, v), ROI', fontsize=7.5)
    axs[0].set_xticks([0, 160, 320]); axs[0].set_yticks([0, 120, 240])
    yn = np.linspace(g['y_min'], g['y_max'], 50)
    ax = axs[1]
    ax.plot(yn * h, ground_dist_mm(g, yn), color=BLUE, label='$X(v)$ (mm), Eq. (1)')
    ax2 = ax.twinx()
    ax2.plot(yn * h, ground_scale(g, yn), color=ORANGE, ls='--', label='$s(v)$ (mm/px), Eq. (2)')
    ax.set_xlabel('image row $v$ (px)'); ax.set_ylabel('$X(v)$ (mm)', color=BLUE); ax2.set_ylabel('$s(v)$ (mm/px)', color=ORANGE)
    ax.set_title('(b) calibration, %d points, RMS %.1f mm' % (g['points'], g['rms_mm']), fontsize=7.5)
    sel = (rows / h >= g['y_min']) & (rows / h <= g['y_max'])
    X = ground_dist_mm(g, rows[sel] / h)
    Y = (w / 2 - cx[sel]) * ground_scale(g, rows[sel] / h)
    a, b = np.polyfit(X, Y, 1)
    ax = axs[2]
    ax.plot(Y, X, '.', color=ORANGE, ms=3, label='line centres on floor')
    xx = np.linspace(0, X.max(), 10)
    ax.plot(a * xx + b, xx, color=INK, lw=1, label='fitted line')
    ax.plot([0, 0], [0, X.max()], color=GREY, lw=0.8, ls=':')
    ax.annotate('', (b, 0), (0, 0), arrowprops=dict(arrowstyle='<->', color=BLUE))
    ax.text(b / 2, 25, '$g$', color=BLUE, ha='center')
    ax.text(0.95, 0.55, '$\\phi$ = %.1f°' % np.degrees(np.arctan(a)), fontsize=7, transform=ax.transAxes, ha='right')
    ax.set_xlabel('$Y$ (mm, left +)'); ax.set_ylabel('$X$ (mm, forward)')
    ax.invert_xaxis()
    ax.set_title('(c) floor frame → $d_{cam}$, $\\psi_{cam}$ (Eq. (4))', fontsize=7.5)
    ax.legend(fontsize=6, loc='lower right')
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig03.png'), bbox_inches='tight'); fig.savefig(os.path.join(FIG, 'fig03.pdf'), bbox_inches='tight')
    plt.close(fig)
    print('fig03')


def fig5():
    import cv2
    import yaml
    from fusion.camera_confidence import CameraConfidence, _trap
    from line_vision import ground_dist_mm, ground_scale
    fr, det, r, cfg, g = _frame()
    f = dict(cfg['fusion']); f['tape_width_mm'] = 34.0
    cc = CameraConfidence(f, cfg['line'], g)
    h, w = fr.shape[:2]
    y0 = int(h * cfg['line']['roi_top'])
    res = cc.evaluate(fr, det.last_mask)
    cb, pts = cc.bands(det.last_mask, y0, h)
    fig, axs = plt.subplots(1, 4, figsize=(7.0, 1.9))
    ax = axs[0]
    ax.imshow(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
    rh = h - y0
    for k in range(7):
        ax.axhline(y0 + rh * k / 6, color='white', lw=0.5)
    for yn_, x_ in pts:
        ax.plot(x_, yn_ * h, 'o', color=ORANGE, ms=3)
    ax.set_title('(a) bands: $c_{bands}$ = %.2f' % res['c_bands'], fontsize=7.5); ax.axis('off')
    ax = axs[1]
    yn = np.array([p[0] for p in pts]); xp = np.array([p[1] for p in pts])
    ys = ground_dist_mm(g, yn); xs = (xp - w / 2) * ground_scale(g, yn)
    co = np.polyfit(ys, xs, 2 if len(pts) >= 4 else 1)
    ax.plot(xs, ys, 'o', color=ORANGE, ms=3)
    yy = np.linspace(ys.min(), ys.max(), 30)
    ax.plot(np.polyval(co, yy), yy, color=INK, lw=1)
    ax.set_xlabel('lateral (mm)', fontsize=7); ax.set_ylabel('forward (mm)', fontsize=7)
    ax.set_title('(b) align: $c_{align}$ = %.2f' % res['c_align'], fontsize=7.5)
    ax = axs[2]
    q = np.linspace(0, 5, 300)
    lo, hi = 0.2, 4.0
    cp = np.where(q <= lo, 0, np.where(q < 1, (q - lo) / (1 - lo), np.where(q <= hi, (hi - q) / (hi - 1), 0)))
    ax.plot(q, cp, color=BLUE); ax.axvline(res['px_q'], color=ORANGE, ls='--', lw=0.8)
    ax.set_xlabel('$q = r / r_0$', fontsize=7)
    ax.set_title('(c) pixels: $c_{pixels}$ = %.2f' % res['c_pixels'], fontsize=7.5)
    ax = axs[3]
    b = np.linspace(0, 255, 256)
    ax.plot(b, [_trap(x, 25, 60, 200, 245) for x in b], color=BLUE); ax.axvline(res['brightness'], color=ORANGE, ls='--', lw=0.8)
    ax.set_xlabel('mean brightness $b$ (V)', fontsize=7)
    ax.set_title('(d) image: $c_{image}$ = %.2f' % res['c_image'], fontsize=7.5)
    for a_ in axs[1:]:
        a_.tick_params(labelsize=6); a_.spines['top'].set_visible(False); a_.spines['right'].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'fig05.png'), bbox_inches='tight'); fig.savefig(os.path.join(FIG, 'fig05.pdf'), bbox_inches='tight')
    plt.close(fig)
    print('fig05')


if __name__ == '__main__':
    for f in (fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8):
        f()
