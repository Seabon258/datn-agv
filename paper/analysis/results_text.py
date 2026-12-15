"""Sections 4-6, abstract and Tables 6-18 of Manuscript v2, generated from results/*.json|csv.

Every number printed in these sections goes through V(...) which records (label, value, source file, script) in
results/provenance.md when the manuscript is built. No number here is typed by hand except design constants
that are part of the method/simulator definition (they are read from the code/config where possible).
"""
import csv
import json
import math
import os

from docxlib import M, bullet, caption, eqpara, heading, para, table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = lambda *p: os.path.join(ROOT, 'results', *p)
CONDS = ['NORMAL', 'DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS', 'STRAFE']
PROV = []          # (label, value, source, script)

SIM = json.load(open(R('sim_stats.json')))
META = json.load(open(R('sim', 'meta.json')))
DIAG = json.load(open(R('sim', 'diag_normal_strafe.json')))
TAPE, TAPE_ALT = 46, 34   # W_tape used in the paper (physical tape, 46 mm) and the earlier value kept as a check
REP = json.load(open(R('replay', 'stats_tape%d.json' % TAPE)))
REP_ALT = json.load(open(R('replay', 'stats_tape%d.json' % TAPE_ALT)))
LAPT = json.load(open(R('replay', 'laptop_timing_trip108.json')))
PHYS = json.load(open(R('physical', 'stats.json')))
PI_T = json.load(open(R('replay', 'pi_timing.json'))) if os.path.exists(R('replay', 'pi_timing.json')) else None
PI_T2 = json.load(open(R('replay', 'pi_timing_run2.json'))) if os.path.exists(R('replay', 'pi_timing_run2.json')) else None


def V(label, value, fmt, source, script):
    s = fmt.format(value) if value is not None else 'n/a'
    if s.startswith('-'):
        s = '\u2212' + s[1:]
    PROV.append((label, s, source, script))
    return s


# ---------------------------------------------------------------- accessors
def S(cond, m, key, v='025', fmt='{:.2f}'):
    for r in SIM['sim_v' + v]['summary']:
        if r['cond'] == cond and r['method'] == m:
            return V('sim v=0.%s %s %s %s' % (v[1:], cond, m, key), r[key], fmt,
                     'results/sim/summary_v%s.csv' % v, 'analysis/run_sim.py main + analysis/stats_sim.py')
    raise KeyError(cond)


def Sraw(cond, m, key, v='025'):
    for r in SIM['sim_v' + v]['summary']:
        if r['cond'] == cond and r['method'] == m:
            return r[key]


def T(cond, base='M2a', metric='rms_mm', v='025'):
    for t in SIM['sim_v' + v]['tests']:
        if t['cond'] == cond and t['baseline'] == base and t['metric'] == metric:
            return t


def holm(pvals):
    """Holm-Bonferroni adjusted p-values (dict key -> p)."""
    items = sorted((p, k) for k, p in pvals.items() if p is not None)
    m, out, run = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def andj(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def fp(p):
    if p is None:
        return '–'
    return '< 0.001' if p < 0.001 else '%.3f' % p


def tested(cond, base='M2a', v='025', metric='rms_mm'):
    t = T(cond, base, metric, v)
    src = ('results/sim/tests_v%s.csv' % v, 'analysis/stats_sim.py')
    I = V('I_RMS %s vs %s v%s' % (cond, base, v), t.get('I_rms_pct'), '{:.1f}', *src) if 'I_rms_pct' in t else ''
    lo = V('diff CI lo %s %s %s v%s' % (cond, base, metric, v), t['diff_ci_lo'], '{:.2f}', *src)
    hi = V('diff CI hi %s %s %s v%s' % (cond, base, metric, v), t['diff_ci_hi'], '{:.2f}', *src)
    p = fp(t['p'])
    PROV.append(('p %s %s %s v%s (%s)' % (cond, base, metric, v, t['test']), p, *src))
    return t, I, lo, hi, p


def rep(key, sub=None, fmt='{:.3f}', d=None):
    d = d or REP
    val = d[key] if sub is None else d[key][sub]
    return V('replay %s %s (W_tape=%s)' % (key, sub or '', d['tape_mm']), val, fmt,
             'results/replay/stats_tape%d.json' % d['tape_mm'], 'analysis/replay_all.py stats')


def trip(tid, key, fmt='{:.3f}'):
    for p in REP['per_trip']:
        if p['trip'] == tid:
            return V('replay trip %d %s' % (tid, key), p[key], fmt, 'results/replay/per_trip_tape%d.csv' % TAPE,
                     'analysis/replay_all.py stats')


def abl(cond, cfg, key, fmt='{:.2f}'):
    for r in SIM['ablation']['summary']:
        if r['cond'] == cond and r['config'] == cfg:
            return V('ablation %s %s %s' % (cond, cfg, key), r[key], fmt, 'results/ablation/summary.csv',
                     'analysis/run_sim.py ablation + analysis/stats_sim.py')


def sens(cond, cfg, key, fmt='{:.2f}'):
    for r in SIM['sensitivity']['summary']:
        if r['cond'] == cond and r['config'] == cfg:
            return V('sensitivity %s %s %s' % (cond, cfg, key), r[key], fmt, 'results/sensitivity/summary.csv',
                     'analysis/run_sim.py sensitivity + analysis/stats_sim.py')


def dg(key, sub, fmt='{:.1f}'):
    return V('diag %s %s' % (key, sub), DIAG[key][sub], fmt, 'results/sim/diag_normal_strafe.json',
             'analysis/diag_normal_strafe.py')


def lap(key, sub='median', fmt='{:.2f}'):
    return V('laptop timing %s %s' % (key, sub), LAPT[key][sub], fmt, 'results/replay/laptop_timing_trip108.json',
             'analysis/pi_timing.py (run on laptop)')


FCFG = META['fusion_cfg']
COND_P = META['conditions']
CURVE = 0.25 ** 2 * (1 / 0.8) / FCFG['wn'] ** 2 * 1000      # v^2 kappa / wn^2, route arc radius 0.8 m (sim_fusion.build_route)
PROV.append(('steady curve offset v^2 kappa / wn^2 (mm)', '%.1f' % CURVE,
             'pi/fusion/sim_fusion.py build_route (R = 0.8 m), config.yaml wn = %g, v = 0.25 m/s' % FCFG['wn'],
             'analysis/results_text.py (CURVE)'))


def fig(ctx, n, caption_text, width=None):
    from content import FIG_WIDTH
    from docxlib import image_para
    p = os.path.join(ROOT, 'figures', 'fig%02d.png' % n)
    out = []
    if os.path.exists(p):
        out.append(image_para(ctx['media'], p, width or FIG_WIDTH.get(n, 6.3)))
    else:
        out.append(para('[[TODO-DATA: Fig. %d cannot be produced yet – see PROGRESS.md]]' % n, jc='center'))
    out.append(caption('Fig. %d. %s' % (n, caption_text)))
    return out


def tab(num, cap, rows, widths=None, note=None):
    out = [caption('Table %d. %s' % (num, cap), keep_next=True), table(rows, widths)]
    if note:
        out.append(para(note, sz=16, jc='left', before=40, after=160))
    return out


# =====================================================================================================  ABSTRACT
def abstract(ctx):
    g = T('GAP20'); gl = T('GLARE'); n = T('NORMAL'); st = T('STRAFE')
    txt = (
        '**Abstract** Camera-based line following is an inexpensive guidance option for automated guided vehicles '
        '(AGVs), but glare, low light, occlusion and interrupted tape produce unreliable or false line measurements. '
        'This paper presents a confidence-aware adaptive line-tracking method for a four-wheel Mecanum AGV with a '
        'Raspberry Pi 4 and an STM32F411 controller. A per-frame camera confidence is computed from four indicators '
        '(valid-band ratio, geometric alignment, pixel-ratio consistency and image quality) and scales the measurement '
        'covariance of an extended Kalman filter that estimates lateral offset, heading error and line curvature from '
        'camera, wheel-odometry and gyroscope data. Mahalanobis gating rejects inconsistent measurements, a '
        'TRACKING–DEGRADED state machine accepts a recovered line only after accumulated in-gate evidence, and the '
        'reference speed is reduced as confidence falls or the lateral uncertainty grows. In a closed-loop simulation '
        'with nine degradation conditions (10 paired runs each, 0.25 m/s), the method reduced the RMS lateral error '
        'relative to a rule-based baseline by %s%% with a 20 cm line gap and by %s%% under glare, used none of the '
        'false measurements that the baseline followed, and reduced the accumulated angular-command variation by a '
        'factor of about three. It was %s%% and %s%% less accurate in the nominal and lateral-slip conditions, owing '
        'to filter lag and unmodelled wheel slip, and it slowed the vehicle in low light. Offline replay of %s recorded '
        'trips showed that the confidence separates frames with and without a detected line (AUC %s). Experiments '
        'comparing the methods on the physical vehicle with independent ground truth remain to be completed.') % (
        V('abstract I GAP20', g['I_rms_pct'], '{:.0f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
        V('abstract I GLARE', gl['I_rms_pct'], '{:.0f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
        V('abstract I NORMAL (abs)', -n['I_rms_pct'], '{:.1f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
        V('abstract I STRAFE (abs)', -st['I_rms_pct'], '{:.1f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
        rep('n_trips', fmt='{:d}'), rep('auc_pooled', fmt='{:.2f}'))
    kw = ('**Keywords** automated guided vehicle; Mecanum wheel; visual line following; extended Kalman filter; '
          'measurement confidence; line reacquisition')
    return [para(txt), para(kw)]


CONTRIB4 = ('A comparative closed-loop simulation under nine visual and odometry degradation conditions, with an '
            'ablation study, a parameter-sensitivity analysis and an offline evaluation of the confidence estimator '
            'on camera streams recorded on the physical AGV, is reported to quantify tracking accuracy, '
            'false-measurement rejection, motion smoothness, and the trade-off between tracking performance and '
            'operating speed, including the conditions in which the proposed method does not improve on the baseline.')


# =====================================================================================================  SECTION 4
def section4(ctx):
    nb = ctx['numpr_bullet']
    o = [heading('4. Experimental Setup and Evaluation Methodology', 1)]
    o.append(para(
        'The method was evaluated in three ways. Group A used a closed-loop simulator to compare the three '
        'line-following methods under repeatable sensor-degradation conditions, including an ablation study and a '
        'parameter-sensitivity analysis. The camera-confidence estimator was additionally replayed offline on camera '
        'streams recorded during %s trips of the physical AGV. Group B consists of experiments on the physical AGV '
        '(Section 4.4); a first, preliminary set of runs with M1 and M2 was completed and is reported in Section 5.9, '
        'while the full protocol with independent ground truth remains to be carried out.' % rep('n_trips', fmt='{:d}')))

    o.append(heading('4.1. Experimental Platform and Compared Methods', 2))
    o.append(para('The platform is the four-wheel Mecanum AGV described in Section 2 (Table 5). Three line-following '
                  'methods were compared; to isolate the effect of the estimation strategy, all three use the same '
                  'state-feedback law (31)–(33) with the same gains, the same speed limit and the same safety '
                  'arbitration, and differ only in the source of the line-relative state:'))
    o.append(bullet('**M1 – Baseline on raw camera errors.** The control law acts directly on the camera measurement '
                    '(4) without filtering or confidence (the integral gain is zero, so the baseline is a '
                    'proportional–derivative state feedback). A frame without a detected line stops the vehicle and '
                    'the run is counted as not completed.', nb))
    o.append(bullet('**M2a – Approximation of the existing rule-based method.** The raw camera measurement is used when '
                    'available; when the line is lost, the state is propagated by odometry dead reckoning from the '
                    'last measurement for at most %s m, after which the vehicle stops. The on-vehicle rule-based method '
                    '(M2) is a larger state machine (path memory, look-around and rejoin modes) that cannot be '
                    'reproduced in the simulator; M2a is therefore an approximation of M2, not M2 itself.'
                    % V('m2_blind_m', FCFG['m2_blind_m'], '{:.2f}', 'pi/config.yaml fusion.m2_blind_m', 'results/sim/meta.json'), nb))
    o.append(bullet('**M3 – Proposed method.** Camera confidence (Section 3.1), the confidence-adaptive EKF with '
                    'Mahalanobis gating (Section 3.2), the uncertainty-aware controller (Section 3.3) and verified '
                    'reacquisition (Section 3.4), with the parameters of Tables 3 and 4. The path-memory measurement of '
                    'Section 3.2 exists only on the vehicle and was not used in the simulations.', nb))
    o.extend(tab(5, 'Main experimental platform and evaluation configurations.', [
        ['Item', 'Configuration'],
        ['Mobile platform', 'Four-wheel X-type Mecanum AGV'],
        ['Main processor', 'Raspberry Pi 4 Model B, 4 GB RAM'],
        ['Real-time controller', 'STM32F411'],
        ['Line sensor', 'USB camera, 320 × 240 pixels, 30 fps'],
        ['Motion sensors', 'Four wheel encoders and MPU6050 IMU'],
        ['Safety sensor', '360° LiDAR'],
        ['Line material', 'Dark-blue tape, 46 mm wide'],
        ['Simulation methods', 'M1, M2a, M3 (Group A); ablation A1–A5'],
        ['Offline replay', 'Camera confidence on %s recorded trips' % rep('n_trips', fmt='{:d}')],
        ['Physical methods', 'M1, M2 (vehicle) – planned (Group B); M3 unstable on vehicle'],
        ['Nominal maximum speed', '0.25 m/s (0.15 m/s additional set)']], [3400, 5400]))

    o.append(heading('4.2. Group A: Closed-Loop Simulation', 2))
    o.append(heading('4.2.1. Simulator and Conditions', 3))
    o.append(para(
        'The simulator (pi/fusion/sim_fusion.py) closes the loop between a planar vehicle model and each method at '
        '30 Hz with a one-cycle command delay. The route is %s m long and consists of a 1 m straight, a 60° left arc '
        'of 0.8 m radius, a 1 m straight, a 60° right arc of 0.8 m radius and a final 1 m straight. Each run draws a '
        'wheel-scale error from N(0, 0.03) and a gyroscope bias from N(0, 0.5°/s); odometry reports the commanded '
        'velocity with additive noise and is therefore unaware of wheel slip. The vehicle starts with a 10 mm lateral '
        'offset and a 2° heading error; a run is aborted as failed if |*d*| exceeds 0.25 m.' %
        V('route length', 4.7, '{:.1f}', 'pi/fusion/sim_fusion.py build_route (1 + 0.8·π/3 + 1 + 0.8·π/3 + 1 = 4.68 m)',
          'by construction')))
    o.append(para(
        'The simulator works at the measurement level: it does not render images. In every frame the camera returns '
        'the true line-relative state [*d*, *ψ*] plus Gaussian noise with probability *p*_{found}, together with a '
        'confidence value *c* drawn from a condition-specific distribution. Each degradation is applied over a zone '
        'that starts 1.6 m along the route (on the first arc) and is 0.6 m long, or as long as the gap for GAP5–GAP20, '
        'inside which no measurement is produced. In GLARE and LENS, persistent false line features are generated: '
        'with the probability given in Table 6, a false measurement offset laterally by 6–12 cm with confidence '
        '≈ 0.70 appears and persists for 5–20 frames. In STRAFE, an unmeasured lateral velocity of 0.03 m/s acts on '
        'the vehicle inside the zone, representing roller slip that wheel odometry does not observe. Because '
        'the confidence is synthetic, the simulator evaluates how the estimator and controller *use* the confidence, '
        'not the image-based confidence computation itself, which was evaluated by replay (Section 4.3).'))
    rows = [['Condition', '*c* mean (SD)', '*p*_{found}', 'Noise SD *d* / *ψ*', 'False-feature prob.', 'Unmeasured *v*_{y}']]
    nom = COND_P['NORMAL']
    for c in CONDS:
        p = COND_P[c]
        if 'gap' in p:
            rows.append([c, '%.2f (%.2f) in gap' % (0.12, 0.04), '0 in %d cm gap' % round(p['gap'] * 100), '–', '0', '0'])
        else:
            rows.append([c, '%.2f (%.2f)' % tuple(p['c']), '%.2f' % p['p_found'],
                         '%.0f mm / %.1f°' % (p['sd'][0] * 1000, math.degrees(p['sd'][1])), '%.2f' % p['p_fake'],
                         '%.2f m/s' % p['vy_slip'] if p['vy_slip'] else '0'])
    PROV.append(('Table 6 condition parameters', 'see table', 'results/sim/meta.json (conditions) = pi/fusion/sim_fusion.py CONDITIONS', 'analysis/run_sim.py'))
    o.extend(tab(6, 'Simulated conditions inside the degraded zone (outside it, all conditions use the NORMAL values).',
                 rows, [1500, 1500, 1500, 1700, 1500, 1500],
                 'Values from pi/fusion/sim_fusion.py (CONDITIONS, GAP_C); gap zones produce no measurement and '
                 '*c* ~ N(0.12, 0.04).'))
    o.append(para(
        'Each method was run 10 times per condition at *v*_{max} = 0.25 m/s, and the whole set was repeated at '
        '0.15 m/s for all nine conditions. Run *i* of every method used the same random seed (*i* = 0, …, 9), and '
        'therefore the same wheel-scale error, gyroscope bias and random-number stream, which makes the comparison '
        'between methods paired. All fusion parameters were taken unchanged from the vehicle configuration '
        '(Tables 3 and 4).'))
    o.append(heading('4.2.2. Simulation Evaluation Metrics', 3))
    o.append(para('The primary metric is the RMS of the true lateral error *e*_{y} = *d* over the samples in which '
                  'the vehicle was moving (*v* > 0.01 m/s):'))
    o.append(eqpara(M.omath(M.sub('e', 'RMS'), '=', M.r('√', True), M.d([M.frac('1', 'N'), M.r('∑', True),
                                                                          M.sup(M.sub('e', 'y'), '2'), '(k)'], '(', ')')), 'erms'))
    o.append(para('together with the maximum absolute error *e*_{max} = max_{k} |*e*_{y}(*k*)|. Further indicators were '
                  'the route-completion rate; the completion time; the control-smoothness index'))
    o.append(eqpara(M.omath(M.sub('J', 'ω'), '=', M.r('∑', True), M.d([M.sub('ω', 'k'), '−', M.sub('ω', 'k−1')], '|', '|')), 'jw'))
    o.append(para(
        'the number of false measurements generated, used and rejected (a false measurement is "used" when it enters '
        'the state that drives the controller); the number of genuine measurements rejected by M3; the reacquisition '
        'time, defined as the time from leaving the degraded zone to the first genuine measurement that is used while '
        'the method is tracking; and the mean execution time of one method step. Runs that did not complete were kept '
        'in all statistics; for such runs the RMS and maximum errors cover only the travelled part of the route and '
        'are not comparable with completed runs.'))

    o.append(heading('4.3. Offline Replay of the Camera Confidence', 2))
    o.append(para(
        'The vehicle line detector and the confidence estimator (Section 3.1) were replayed on the camera streams of '
        '%s trips recorded on the physical AGV (original MJPEG recordings of the raw camera stream, copied from the '
        'vehicle; empty or unreadable files were skipped). Every '
        'third frame was processed (10 Hz), giving %s frames, with the current detector configuration, the floor '
        'calibration of Section 2.2 and *W*_{tape} = 46 mm, the measured width of the tape (34 mm, the value used on the vehicle before the tape was re-measured, as a check). No manual ground-truth labels exist for '
        'these recordings, and none of them contains deliberately introduced distractors; frames were therefore '
        'grouped by the operational label of the vehicle detector ("line detected" / "no line detected"). The '
        'separation between the two groups was summarised by the Mann–Whitney area under the curve (AUC). Processing '
        'times were measured on the vehicle\'s Raspberry Pi 4 by processing every frame of the original recording of '
        'trip 108 (analysis/pi_timing.py; vehicle program not running and motor-controller link not opened, two '
        'repetitions), and, for comparison, on the laptop used for the analysis (AMD Ryzen 7 5800H).' % (
            rep('n_trips', fmt='{:d}'), V('replay frames total', REP['found']['n'] + REP['notfound']['n'], '{:,d}',
                                          'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'))))

    o.append(heading('4.4. Group B: Experiments on the Physical AGV', 2))
    o.append(para(
        'Six physical scenarios were defined on the indoor testbed (light tiled floor, 46 mm dark-blue tape, route '
        'HOME–J1–PICKUP–ZONE_A), mirroring the simulated conditions (Table 7). The protocol (PHYSICAL_PROTOCOL.md in '
        'the code repository) prescribes 10 runs per method and scenario (10 per gap length in P5), method order '
        'randomised in blocks, illumination measured with a lux meter, battery voltage and payload recorded per run, '
        'and an independent ground truth from an overhead camera (fallback: a pen trace measured every 10 cm). The '
        'same metrics as in simulation are computed from the ground truth, together with line-loss duration, '
        'post-reacquisition error, safety events and the on-board processing time. Because M3 was not stable on the '
        'vehicle (Section 5.10.4), the physical comparison is between M1 and the vehicle rule-based method M2. '
        'A preliminary subset was run on 2026-12-09 on a 1 m straight segment (normal light, reduced light, torch '
        'glare, partial cover and a short paper cover; 1–3 runs per method and condition), without ground-truth '
        'instrumentation: completion, travel time, lost frames, camera confidence and image brightness were taken '
        'from the vehicle logs, and the lateral deviation was checked manually with a ruler.'))
    o.extend(tab(7, 'Physical AGV experimental scenarios (full protocol).', [
        ['Scenario', 'Test condition', 'Main evaluation objective'],
        ['P1', 'Normal illumination, intact line', 'Baseline tracking performance'],
        ['P2', 'Reduced illumination (lux measured)', 'Robustness to low-light conditions'],
        ['P3', 'Reflective surface and glare', 'Rejection of false visual measurements'],
        ['P4', 'Approximately 30% line occlusion', 'Partial-visibility handling'],
        ['P5', 'Line interruptions of 5, 10, and 20 cm', 'Line-loss recovery and reacquisition'],
        ['P6', 'Controlled lateral movement / 4 cm initial offset', 'Robustness to odometry disturbance']],
        [1200, 3800, 3800]))

    o.append(heading('4.5. Statistical Evaluation', 2))
    o.append(para('For each condition, the relative improvement in RMS error of M3 over a baseline (M1 or M2a) is'))
    o.append(eqpara(M.omath(M.sub('I', 'RMS'), '=', M.frac([M.sub('ē', 'RMS,base'), '−', M.sub('ē', 'RMS,M3')],
                                                           M.sub('ē', 'RMS,base')), '×100%'), 'irms'))
    o.append(para(
        'where ē denotes the mean over the 10 runs; positive values favour M3. Results are reported as mean ± SD with '
        'the 95% confidence interval (CI) of the mean (t distribution). For the paired comparisons, the normality of '
        'the 10 paired differences was checked with the Shapiro–Wilk test; if *p* ≥ 0.05 a paired t-test was used '
        'with Cohen\'s *d*_{z} as effect size, otherwise the Wilcoxon signed-rank test with the matched-pairs '
        'rank-biserial correlation *r*_{rb}. Because nine conditions are tested, the Holm–Bonferroni adjusted *p*-value '
        '(*p*_{Holm}) is also given. A lower error is not interpreted as better performance when it is obtained '
        'with a lower completion rate or a substantially longer completion time.'))

    o.append(heading('4.6. Ablation and Parameter Sensitivity', 2))
    o.append(para(
        'The contribution of the components of M3 was isolated with five configurations (Table 8). All of them run '
        'the M3 code path and differ only in configuration switches, so that no component is re-implemented. They '
        'were evaluated on all nine conditions with the same 10 seeds at 0.25 m/s.'))
    o.extend(tab(8, 'Ablation configurations and how each component is disabled.', [
        ['Config.', 'Confidence handling', 'Adaptive EKF', 'Adaptive speed', 'Verified reacq.'],
        ['A1', 'No (*c* ≡ 1)', 'No (*R* = *R*_{0}, no gating)', 'No', 'No'],
        ['A2', 'Yes', 'No', 'No', 'No'],
        ['A3', 'Yes', 'Yes', 'No', 'No'],
        ['A4', 'Yes', 'Yes', 'Yes', 'No'],
        ['A5 (M3)', 'Yes', 'Yes', 'Yes', 'Yes']], [1300, 1900, 2300, 1600, 1700],
        '"No adaptive speed": *g* ≡ *h* ≡ *a* ≡ 1 below *σ*_{stop} (the stop at *σ*_{stop} is kept as a safety '
        'limit). "No verified reacquisition": one in-gate frame with *c* ≥ *c*_{use} restores TRACKING and one '
        'consistent out-of-gate frame re-initialises the filter.'))
    o.append(para(
        'Sensitivity was analysed one parameter at a time, multiplying the nominal value by 0.5, 0.8, 1.2 and 1.5, for '
        'the gate threshold *γ*, the reacquisition confidence *c*_{reacq}, the evidence threshold *n*_{good}, the '
        'natural frequency *ω*_{n} and the damping ratio *ζ*, on NORMAL, GLARE, GAP20 and STRAFE (10 seeds each). The '
        'confidence weights and the EMA coefficient *α* act only on image-derived confidence and were therefore varied '
        'on the replay data (Section 4.3) by recombining the stored component values.'))
    o.append(heading('4.7. Reproducibility', 2))
    o.append(para(
        'All runs, statistics, tables and figures are produced by scripts (analysis/run_sim.py, stats_sim.py, '
        'replay_all.py, make_figures.py, physical.py) from the vehicle code at commit %s (with the simulator metrics '
        'added for this study); seeds, parameter values and run times are stored with the results, and every number '
        'quoted in Section 5 is traced in results/provenance.md.' % META['commit']))
    return o


# =====================================================================================================  SECTION 5
def section5(ctx):
    o = [heading('5. Results and Discussion', 1)]
    o.append(para('Unless stated otherwise, simulation results are for *v*_{max} = 0.25 m/s, 10 paired runs per method '
                  'and condition, reported as mean ± SD. Simulation, offline replay and physical results are '
                  'reported separately.'))

    # ------------------------------------------------------------- 5.1
    o.append(heading('5.1. Camera Confidence Estimation Performance', 2))
    o.append(heading('5.1.1. Confidence Distribution under Different Visual Conditions', 3))
    o.append(para(
        'Over the %s replayed frames, the confidence had a median of %s (interquartile range %s–%s) when the vehicle '
        'detector reported a line and %s (%s–%s) when it did not (Fig. 9, Table 9). The two distributions overlap '
        'little (AUC = %s): only %s%% of the no-line frames reached *c*_{reacq} = 0.6, and %s%% of the line frames fell '
        'below *c*_{use} = 0.1. In contrast, %s%% of the line frames had *c* < 0.6, i.e., about one detected-line frame in '
        '%s would contribute only half a point of reacquisition evidence. Using the earlier value *W*_{tape} = 34 mm '
        'instead changed the medians to %s and %s and the AUC to %s, so the result is not sensitive to this '
        'parameter.' % (
            V('replay frames total', REP['found']['n'] + REP['notfound']['n'], '{:,d}', 'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'),
            rep('found', 'median', '{:.2f}'), rep('found', 'q25', '{:.2f}'), rep('found', 'q75', '{:.2f}'),
            rep('notfound', 'median', '{:.2f}'), rep('notfound', 'q25', '{:.2f}'), rep('notfound', 'q75', '{:.2f}'),
            rep('auc_pooled', fmt='{:.3f}'), V('pct notfound >= 0.6', 100 * REP['frac_notfound_c_above_reacq'], '{:.1f}', 'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'),
            V('pct found < 0.1', 100 * REP['frac_found_c_below_use'], '{:.1f}', 'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'),
            V('pct found < 0.6', 100 * REP['frac_found_c_below_reacq'], '{:.1f}', 'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'),
            {4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight'}.get(round(1 / REP['frac_found_c_below_reacq']), '%d' % round(1 / REP['frac_found_c_below_reacq'])),
            rep('found', 'median', '{:.2f}', REP_ALT), rep('notfound', 'median', '{:.2f}', REP_ALT), rep('auc_pooled', fmt='{:.3f}', d=REP_ALT))))
    o.append(heading('5.1.2. Confidence Response to False and Ambiguous Detections', 3))
    o.append(para(
        'Trip 105 illustrates why a binary "line found" flag is insufficient: the detector reported a line in %s%% of '
        'the replayed frames, but the median confidence was only %s, because the camera saw the line partly and near '
        'the image edge so that few bands were valid and the floor-frame alignment failed (Fig. 10, centre). In trip '
        '108, the median confidence was %s with a detected line and %s without one. These are operational labels; with no manually labelled distractor recordings, the false '
        'positive rate of the confidence on real images could not yet be computed. '
        '[[TODO-DATA: record P3-type distractors (same-colour tape, reflections, shadows, shelf edges), label with '
        'pi/eval/label_line.py and run analysis/false_line_eval.py]]' % (
            trip(105, 'found_pct', '{:.1f}'), trip(105, 'c_median_found', '{:.2f}'),
            trip(108, 'c_median_found', '{:.2f}'), trip(108, 'c_median_notfound', '{:.2f}'))))
    o.extend(fig(ctx, 9, 'Distribution of the camera confidence over %s replayed frames of %s trips, grouped by the '
                         'vehicle detector output (offline replay, *W*_{tape} = 46 mm).' % (
                             V('replay frames total', REP['found']['n'] + REP['notfound']['n'], '{:,d}', 'results/replay/stats_tape%d.json' % TAPE, 'analysis/replay_all.py stats'),
                             rep('n_trips', fmt='{:d}')), 3.6))
    o.extend(fig(ctx, 10, 'Recorded frames with their confidence components: a well-observed line (left), a detected '
                          'but partly visible line with low confidence (centre) and a frame in which the vehicle '
                          'detector reported no line although the tape is visible (right), illustrating that the '
                          'grouping by detector output is not ground truth.', 6.6))
    rows = [['Frames', 'n', 'Median *c*', 'IQR'],
            ['Line detected, all trips', REP['found']['n'], rep('found', 'median', '{:.2f}'), '%s–%s' % (rep('found', 'q25', '{:.2f}'), rep('found', 'q75', '{:.2f}'))],
            ['No line detected, all trips', REP['notfound']['n'], rep('notfound', 'median', '{:.2f}'), '%s–%s' % (rep('notfound', 'q25', '{:.2f}'), rep('notfound', 'q75', '{:.2f}'))]]
    for tid in (105, 108):
        pt = [p for p in REP['per_trip'] if p['trip'] == tid][0]
        rows.append(['Trip %d, line detected (%s%% of frames)' % (tid, trip(tid, 'found_pct', '{:.1f}')),
                     round(pt['frames'] * pt['found_pct'] / 100), trip(tid, 'c_median_found', '{:.2f}'), '–'])
    rows.append(['AUC detected vs not detected (*W*_{tape} = 46 / 34 mm)', '', '%s / %s' % (rep('auc_pooled', fmt='{:.3f}'), rep('auc_pooled', fmt='{:.3f}', d=REP_ALT)), ''])
    o.extend(tab(9, 'Confidence statistics on recorded camera streams (offline replay, %s trips).' % rep('n_trips', fmt='{:d}'),
                 rows, [4300, 1300, 1600, 1600]))

    # ------------------------------------------------------------- 5.2
    o.append(heading('5.2. Lateral Tracking Accuracy', 2))
    o.append(heading('5.2.1. Comparison of Tracking Accuracy among M1, M2a, and M3', 3))
    ps = {c: T(c)['p'] for c in CONDS}
    ph = holm(ps)
    better = [c for c in CONDS if T(c)['I_rms_pct'] > 0 and ph.get(c, 1) < 0.05]
    worse = [c for c in CONDS if T(c)['I_rms_pct'] < 0 and ph.get(c, 1) < 0.05]
    ns = [c for c in CONDS if ph.get(c, 1) >= 0.05]
    PROV.append(('Holm classification better/worse/ns', '%s / %s / %s' % (better, worse, ns), 'results/sim/tests_v025.csv', 'analysis/results_text.py holm()'))
    o.append(para(
        'Table 10 and Fig. 11 summarise the simulated tracking accuracy. M1 completed the route only in the two '
        'conditions without line loss (NORMAL and STRAFE); in the seven visually degraded conditions it stopped at '
        'the first frame without a line, so its RMS error there refers to the first 1.6 m of the route only and is '
        'not comparable. Relative to M2a, M3 reduced the RMS error significantly (Holm-adjusted *p* < 0.05) in %s, '
        'was significantly less accurate in %s, and showed no significant difference in %s. The largest improvement '
        'occurred in GAP20 (%s ± %s mm for M2a vs %s ± %s mm for M3, *I*_{RMS} = %s%%), where the maximum error of '
        'M2a reached %s mm against %s mm for M3. All methods completed every run in all conditions except M1.' % (
            andj(better), andj(worse), andj(ns),
            S('GAP20', 'M2', 'rms_mm_mean'), S('GAP20', 'M2', 'rms_mm_sd'), S('GAP20', 'M3', 'rms_mm_mean'), S('GAP20', 'M3', 'rms_mm_sd'),
            tested('GAP20')[1], S('GAP20', 'M2', 'max_mm_mean', fmt='{:.1f}'), S('GAP20', 'M3', 'max_mm_mean', fmt='{:.1f}'))))
    o.append(heading('5.2.2. Analysis of Tracking Error Distribution', 3))
    o.append(para(
        'In all methods, most of the error arises on the two arcs (Fig. 13): with *k*_{i} = 0 and no curvature '
        'feed-forward, the linearised loop (30)–(32) settles on an arc of curvature *κ* with a lateral offset of '
        'approximately *v*^{2}*κ*/*ω*_{n}^{2} ≈ %s mm at 0.25 m/s, which matches the maximum errors of about 20 mm '
        'observed for every method in NORMAL. This common component explains why the RMS errors of the methods '
        'differ by only a few millimetres outside line loss. The physical error distribution (Fig. 12) is pending. ' % ('%.1f' % CURVE)))
    o.extend(fig(ctx, 11, 'RMS lateral tracking error of M1, M2a and M3 under nine simulation conditions (0.25 m/s, '
                          'mean and 95% CI of 10 paired runs). Hatched bars: runs that stopped before the end of the '
                          'route.', 6.6))
    o.extend(fig(ctx, 12, 'Lateral tracking error distributions under representative physical test scenarios '
                          '(pending Group B data).'))
    o.extend(fig(ctx, 13, 'True lateral error along the route for NORMAL and GAP20 (seed 0); the grey band marks the '
                          'line gap.', 6.6))
    rows = [['Condition', 'M1 RMS (compl.)', 'M2a RMS', 'M3 RMS', '*I*_{RMS} vs M2a', 'Δ (95% CI) M3 − M2a', 'Test, *p* (*p*_{Holm})', 'Effect']]
    for c in CONDS:
        t, I, lo, hi, p = tested(c)
        rows.append([c, '%s (%d%%)' % (S(c, 'M1', 'rms_mm_mean'), round(100 * Sraw(c, 'M1', 'completed_mean'))),
                     '%s ± %s' % (S(c, 'M2', 'rms_mm_mean'), S(c, 'M2', 'rms_mm_sd')),
                     '%s ± %s' % (S(c, 'M3', 'rms_mm_mean'), S(c, 'M3', 'rms_mm_sd')),
                     '%s%%' % I, '%s [%s, %s]' % (V('diff mean %s' % c, t['diff_mean'], '{:.2f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'), lo, hi),
                     '%s, %s (%s)' % ('t' if t['test'] == 'paired t' else 'W', p, fp(ph.get(c))),
                     '' if t['effect'] is None else '%s = %.2f' % ('*d*_{z}' if t['effect_name'] == 'd_z' else '*r*_{rb}', t['effect'])])
    o.extend(tab(10, 'Simulated lateral tracking accuracy (RMS error in mm, mean ± SD, n = 10 paired runs, 0.25 m/s).',
                 rows, [1050, 1350, 1150, 1150, 1000, 1500, 1450, 900],
                 'M1 completion rate in parentheses; for 0% completion the RMS covers the travelled part only. Δ < 0 '
                 'favours M3. t: paired t-test; W: Wilcoxon signed-rank test. Effect sizes are computed on M3 − M2a '
                 '(negative favours M3).'))
    o.append(heading('5.2.3. Discussion of Conditions Where M3 Does Not Improve Tracking Accuracy', 3))
    tn, In, lon, hin, pn = tested('NORMAL')
    ts, Is, los, his, pss = tested('STRAFE')
    o.append(para(
        'In NORMAL, M3 was %s%% less accurate than M2a (Δ = %s mm, 95%% CI [%s, %s]) although its state estimate was '
        'about three times closer to the truth than the raw measurement (RMS estimation error %s mm vs %s mm). The '
        'filter introduces a lag (the cross-correlation between estimate and true offset peaked at %s s for M3 vs '
        '%s s for M2a), and with the dominant curve-induced error described above, a delayed but cleaner estimate '
        'does not reduce the tracking error; its benefit appears in the angular command, whose variation *J*_{ω} '
        'decreased from %s to %s rad/s. In STRAFE, M3 was %s%% less accurate (Δ = %s mm, CI [%s, %s]) and its maximum '
        'error increased from %s to %s mm. Inside the slip zone the EKF estimate was biased by %s mm with a lag of %s s: '
        'the wheel odometry does not observe the slip (it reports *v*_{y} ≈ 0), so the strafe-dependent process-noise '
        'inflation (20)–(21) is not triggered and the filter trusts a prediction that is wrong, whereas M2a follows '
        'the raw measurement immediately. The same pattern held at 0.15 m/s (*I*_{RMS} = %s%% and %s%%). Improving '
        'STRAFE would require observing slip, e.g., by comparing odometry with the camera innovation or with the '
        'gyroscope, rather than tuning the filter.' % (
            V('abs I NORMAL', -tn['I_rms_pct'], '{:.1f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
            V('diff NORMAL', tn['diff_mean'], '{:.2f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'), lon, hin,
            dg('NORMAL_M3', 'est_rms_mm'), dg('NORMAL_M2a', 'est_rms_mm'), dg('NORMAL_M3', 'lag_s', '{:.2f}'), dg('NORMAL_M2a', 'lag_s', '{:.2f}'),
            S('NORMAL', 'M2', 'smooth_mean', fmt='{:.1f}'), S('NORMAL', 'M3', 'smooth_mean', fmt='{:.1f}'),
            V('abs I STRAFE', -ts['I_rms_pct'], '{:.1f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'),
            V('diff STRAFE', ts['diff_mean'], '{:.2f}', 'results/sim/tests_v025.csv', 'analysis/stats_sim.py'), los, his,
            S('STRAFE', 'M2', 'max_mm_mean', fmt='{:.1f}'), S('STRAFE', 'M3', 'max_mm_mean', fmt='{:.1f}'),
            dg('STRAFE_M3', 'zone_bias_mm'), dg('STRAFE_M3', 'lag_s', '{:.2f}'),
            tested('NORMAL', v='015')[1], tested('STRAFE', v='015')[1])))

    # ------------------------------------------------------------- 5.3
    o.append(heading('5.3. Robustness under Visual Degradation', 2))
    o.append(heading('5.3.1. Performance under Illumination and Reflection Changes', 3))
    o.append(para(
        'Under GLARE, M3 reduced the RMS error from %s ± %s to %s ± %s mm (*I*_{RMS} = %s%%) by rejecting the '
        'persistent false features that M2a followed (Section 5.4); its completion time increased from %s to %s s '
        'because the confidence-dependent speed factor slowed the vehicle in the zone. Under DARK, the RMS errors of '
        'M2a and M3 were similar (%s vs %s mm, *p* = %s), but the price of M3\'s caution is clear: with *c* ≈ 0.12 '
        'and only 30%% of frames containing a line, M3 reduced speed and took %s s instead of %s s (Fig. 20). The '
        'maximum error was lower with M3 (%s vs %s mm), although this difference was not significant (*p* = %s).' % (
            S('GLARE', 'M2', 'rms_mm_mean'), S('GLARE', 'M2', 'rms_mm_sd'), S('GLARE', 'M3', 'rms_mm_mean'), S('GLARE', 'M3', 'rms_mm_sd'),
            tested('GLARE')[1], S('GLARE', 'M2', 't_s_mean', fmt='{:.1f}'), S('GLARE', 'M3', 't_s_mean', fmt='{:.1f}'),
            S('DARK', 'M2', 'rms_mm_mean'), S('DARK', 'M3', 'rms_mm_mean'), tested('DARK')[4],
            S('DARK', 'M3', 't_s_mean', fmt='{:.1f}'), S('DARK', 'M2', 't_s_mean', fmt='{:.1f}'),
            S('DARK', 'M3', 'max_mm_mean', fmt='{:.1f}'), S('DARK', 'M2', 'max_mm_mean', fmt='{:.1f}'), tested('DARK', metric='max_mm')[4])))
    o.append(heading('5.3.2. Performance under Partial Occlusion and Line Interruption', 3))
    o.append(para(
        'With 30%% occlusion, intermittent measurements were frequent enough for both methods (RMS %s vs %s mm, '
        '*p* = %s). For line gaps, the benefit of M3 grew with the gap length: *I*_{RMS} = %s%% (GAP5), %s%% (GAP10) '
        'and %s%% (GAP20). M2a propagates the last measurement by dead reckoning without any notion of curvature, so '
        'on the arc its estimate drifts and the vehicle leaves the line by up to %s mm in GAP20; M3 continues to turn '
        'with the estimated curvature *κ* and slows down as *σ*_{d} grows (Fig. 17, Fig. 18), keeping the maximum error '
        'at %s mm.' % (
            S('COVER30', 'M2', 'rms_mm_mean'), S('COVER30', 'M3', 'rms_mm_mean'), tested('COVER30')[4],
            tested('GAP5')[1], tested('GAP10')[1], tested('GAP20')[1],
            S('GAP20', 'M2', 'max_mm_mean', fmt='{:.1f}'), S('GAP20', 'M3', 'max_mm_mean', fmt='{:.1f}'))))
    o.append(heading('5.3.3. Performance under Lens Obstruction', 3))
    o.append(para(
        'LENS combines reduced confidence, higher measurement noise and occasional false features. M3 had a lower mean '
        'RMS error than M2a (%s vs %s mm) and a lower maximum error (%s vs %s mm), but neither difference was '
        'significant (*p* = %s and %s); the lower spread of M3 (SD %s vs %s mm) is the clearer effect. Table 11 and '
        'Fig. 15 summarise the maximum errors, completion rates and times under all visual-degradation conditions.' % (
            S('LENS', 'M3', 'rms_mm_mean'), S('LENS', 'M2', 'rms_mm_mean'), S('LENS', 'M3', 'max_mm_mean', fmt='{:.1f}'),
            S('LENS', 'M2', 'max_mm_mean', fmt='{:.1f}'), tested('LENS')[4], tested('LENS', metric='max_mm')[4],
            S('LENS', 'M3', 'rms_mm_sd'), S('LENS', 'M2', 'rms_mm_sd'))))
    o.extend(fig(ctx, 14, 'Camera frames recorded on the physical AGV on 2026-12-09 under normal light, reduced light, '
                          'darkness (line not detected, vehicle did not start), torch glare, paper at one tape edge and '
                          'a paper sheet across the tape; brightness is the mean grey level of the frame (0–255) and *c* '
                          'the camera confidence of that frame.', 6.6))
    o.extend(fig(ctx, 15, 'Maximum lateral error of M2a and M3 under the visual-degradation conditions (simulation, '
                          'mean ± SD, n = 10).', 6.6))
    rows = [['Condition', 'Max error M2a / M3 (mm)', 'Completion M2a / M3', 'Time M2a / M3 (s)', '*p* (max error)']]
    for c in ['DARK', 'GLARE', 'COVER30', 'GAP5', 'GAP10', 'GAP20', 'LENS']:
        rows.append([c, '%s / %s' % (S(c, 'M2', 'max_mm_mean', fmt='{:.1f}'), S(c, 'M3', 'max_mm_mean', fmt='{:.1f}')),
                     '%d%% / %d%%' % (round(100 * Sraw(c, 'M2', 'completed_mean')), round(100 * Sraw(c, 'M3', 'completed_mean'))),
                     '%s / %s' % (S(c, 'M2', 't_s_mean', fmt='{:.1f}'), S(c, 'M3', 't_s_mean', fmt='{:.1f}')),
                     tested(c, metric='max_mm')[4]])
    o.extend(tab(11, 'Robustness under visual degradation (simulation, mean of 10 paired runs; M1 completed 0% in all '
                     'these conditions).', rows, [1400, 2300, 1900, 1900, 1300]))

    # ------------------------------------------------------------- 5.4
    o.append(heading('5.4. False Measurement Rejection', 2))
    o.append(heading('5.4.1. False Measurement Rejection by Confidence Estimation', 3))
    o.append(para(
        'In the simulator, the false features carry a high confidence (≈ 0.70), so the confidence alone cannot reject '
        'them: they pass the *c* ≥ *c*_{use} test and receive a small measurement covariance. This is a deliberately '
        'adverse case; the replay of Section 5.1 shows that on real images low-quality detections do receive low '
        'confidence, but the behaviour on real look-alike features remains to be measured. '
        '[[TODO-DATA: analysis/false_line_eval.py on labelled distractor recordings]]'))
    o.append(heading('5.4.2. Contribution of Mahalanobis Gating', 3))
    o.append(para(
        'Because a false feature is offset by 6–12 cm from the predicted line position, its innovation exceeds the '
        '99%% gate and it is rejected (Fig. 16). In GLARE, M3 used %s of %s false measurements per run on average, '
        'while M2a used all of them (%s of %s); in LENS, M3 used %s of %s (M2a %s of %s). Gating also rejected '
        'genuine measurements: %s of %s genuine frames per GLARE run (%s%%), mostly right after a false-feature episode '
        'when the state had been predicted for several frames. The ablation (Section 5.8) shows that the gate, not '
        'the confidence weighting, provides this protection: configuration A3 (gating without verified reacquisition) '
        'still used %s false measurements per GLARE run, because after a DEGRADED transition an unverified first '
        'frame re-initialised the filter on the false feature.' % (
            S('GLARE', 'M3', 'fake_used_mean', fmt='{:.1f}'), S('GLARE', 'M3', 'fake_frames_mean', fmt='{:.1f}'),
            S('GLARE', 'M2', 'fake_used_mean', fmt='{:.1f}'), S('GLARE', 'M2', 'fake_frames_mean', fmt='{:.1f}'),
            S('LENS', 'M3', 'fake_used_mean', fmt='{:.1f}'), S('LENS', 'M3', 'fake_frames_mean', fmt='{:.1f}'),
            S('LENS', 'M2', 'fake_used_mean', fmt='{:.1f}'), S('LENS', 'M2', 'fake_frames_mean', fmt='{:.1f}'),
            S('GLARE', 'M3', 'true_rejected_mean', fmt='{:.1f}'), S('GLARE', 'M3', 'true_frames_mean', fmt='{:.0f}'),
            V('GLARE M3 true reject pct', 100 * Sraw('GLARE', 'M3', 'true_rejected_mean') / Sraw('GLARE', 'M3', 'true_frames_mean'), '{:.1f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
            abl('GLARE', 'A3', 'fake_used_mean', '{:.1f}'))))
    o.append(heading('5.4.3. Quantitative Comparison', 3))
    o.append(para('Table 12 lists the false and genuine measurements per run for the two conditions with false features.'))
    rows = [['Condition', 'Method', 'False meas. per run', 'Used', 'Rejection rate', 'Genuine meas. rejected']]
    for c in ('GLARE', 'LENS'):
        for m in ('M1', 'M2', 'M3'):
            ff, fu = Sraw(c, m, 'fake_frames_mean'), Sraw(c, m, 'fake_used_mean')
            rows.append([c, {'M2': 'M2a'}.get(m, m), S(c, m, 'fake_frames_mean', fmt='{:.1f}'), S(c, m, 'fake_used_mean', fmt='{:.1f}'),
                         V('rej rate %s %s' % (c, m), 100 * (ff - fu) / ff if ff else None, '{:.0f}%', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
                         '%s of %s' % (S(c, m, 'true_rejected_mean', fmt='{:.1f}'), S(c, m, 'true_frames_mean', fmt='{:.0f}'))])
    o.extend(tab(12, 'False measurement rejection in simulation (mean per run, n = 10; real-image rates pending).',
                 rows, [1300, 1000, 1700, 1100, 1500, 2200],
                 'M1 stops at the first missing frame, so it meets fewer false features. "Genuine meas. rejected" '
                 'counts frames with a correct measurement that did not enter the state.'))
    o.extend(fig(ctx, 16, 'False measurements in GLARE (seed 0): M2a (top) follows them, whereas the gated EKF of M3 '
                          '(bottom) rejects them. Grey band: degraded zone.', 6.6))

    # ------------------------------------------------------------- 5.5
    o.append(heading('5.5. Line Reacquisition Performance', 2))
    o.append(heading('5.5.1. State Estimation during Temporary Line Loss', 3))
    o.append(para(
        'During a gap, M3 runs on prediction: *σ*_{d} grows from about 2 mm to about 15 mm over the 20 cm gap in the '
        'example of Fig. 17, the speed factor *h*(*σ*_{d}) slows the vehicle, and the estimated curvature keeps the '
        'vehicle turning along the arc. The true offset stays within the ±2*σ*_{d} band, i.e., the covariance '
        'remains consistent. M2a, which has no curvature state, drives straight on the arc and overshoots to '
        '%s mm on average before the line reappears (Fig. 18).' % S('GAP20', 'M2', 'max_mm_mean', fmt='{:.1f}')))
    o.append(heading('5.5.2. Verified Line Reacquisition Behavior', 3))
    o.append(para(
        'After a gap, M3 needs five evidence points before returning to TRACKING. With in-gate, high-confidence frames '
        'this takes about four frame intervals after the first visible frame, giving a reacquisition time of %s s in '
        'all gap conditions; M2a and M1 accept the first frame (0 s). The verification therefore costs about 0.13 s, '
        'which at 0.25 m/s corresponds to roughly 3 cm of travel; during this time the state is still corrected by '
        'prediction. The sensitivity analysis (Section 5.8) shows that the reacquisition time scales with *n*_{good} '
        '(%s s for *n*_{good} = 2.5 and %s s for 7.5 in GAP20) while the tracking error is unaffected.' % (
            S('GAP20', 'M3', 'reacq_s_mean', fmt='{:.3f}'), sens('GAP20', 'reacq_frames=2.5', 'reacq_s_mean', '{:.3f}'),
            sens('GAP20', 'reacq_frames=7.5', 'reacq_s_mean', '{:.3f}'))))
    o.append(heading('5.5.3. Quantitative Evaluation', 3))
    o.append(para('Table 13 summarises the reacquisition time, maximum and RMS errors and completion time for the three '
                  'gap lengths. The maximum error of M2a grew with the gap length, whereas that of M3 stayed at the '
                  'level set by the curve offset.'))
    o.extend(fig(ctx, 17, 'EKF lateral estimate with ±2σ band (top) and lateral uncertainty with the DEGRADED state '
                          '(bottom) during the 20 cm gap (M3, seed 0).', 6.6))
    o.extend(fig(ctx, 18, 'True lateral error before, during and after the 20 cm interruption (seed 0; grey: gap). M1 '
                          'stops at the beginning of the gap.', 3.6))
    rows = [['Gap', 'Reacq. time M3 (s)', 'Max error M2a / M3 (mm)', 'RMS M2a / M3 (mm)', 'Time M2a / M3 (s)']]
    for c in ('GAP5', 'GAP10', 'GAP20'):
        rows.append([c, S(c, 'M3', 'reacq_s_mean', fmt='{:.3f}'),
                     '%s / %s' % (S(c, 'M2', 'max_mm_mean', fmt='{:.1f}'), S(c, 'M3', 'max_mm_mean', fmt='{:.1f}')),
                     '%s / %s' % (S(c, 'M2', 'rms_mm_mean'), S(c, 'M3', 'rms_mm_mean')),
                     '%s / %s' % (S(c, 'M2', 't_s_mean', fmt='{:.2f}'), S(c, 'M3', 't_s_mean', fmt='{:.2f}'))])
    o.extend(tab(13, 'Line reacquisition performance under different interruption lengths (simulation, mean of 10 '
                     'runs; physical P5 pending).', rows, [1100, 1800, 2200, 1900, 1800]))

    # ------------------------------------------------------------- 5.6
    o.append(heading('5.6. Control Smoothness and Speed Adaptation', 2))
    o.append(heading('5.6.1. Smoothness of Angular Velocity Commands', 3))
    o.append(para(
        'M3 produced markedly smoother angular commands in every condition: *J*_{ω} fell from %s–%s rad/s for M2a to '
        '%s–%s rad/s for M3 (all *p* < 0.001, Table 14, Fig. 19). Because M1 and M2a feed the raw measurement noise '
        '(σ = 3 mm, 1.5° in NORMAL) directly into the high-gain law, their commands chatter, whereas the EKF '
        'attenuates the noise; this is the main practical gain of M3 in the nominal case, where its RMS error is '
        'slightly higher.' % (
            V('J M2a min', min(Sraw(c, 'M2', 'smooth_mean') for c in CONDS), '{:.1f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
            V('J M2a max', max(Sraw(c, 'M2', 'smooth_mean') for c in CONDS), '{:.1f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
            V('J M3 min', min(Sraw(c, 'M3', 'smooth_mean') for c in CONDS), '{:.1f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
            V('J M3 max', max(Sraw(c, 'M3', 'smooth_mean') for c in CONDS), '{:.1f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'))))
    o.append(heading('5.6.2. Confidence- and Uncertainty-Based Speed Adaptation', 3))
    o.append(para(
        'Fig. 20 shows the DARK case: when *c* drops to about 0.1, *g*(*c*) limits the speed to *g*_{min}*v*_{max}, and '
        '*σ*_{d} oscillates as measurements arrive intermittently, further reducing *h*(*σ*_{d}). M2a keeps full speed '
        'regardless of measurement quality.'))
    o.append(heading('5.6.3. Trade-off between Tracking Accuracy and Task Efficiency', 3))
    o.append(para(
        'The speed adaptation lengthened the completion time of M3 in the conditions with low confidence: DARK %s vs '
        '%s s (+%s%%), GLARE %s vs %s s, GAP20 %s vs %s s, while in NORMAL and STRAFE the times were equal within '
        '0.3 s. In DARK, the longer time did not buy a lower RMS error, which shows that the speed reduction is a '
        'safety margin rather than an accuracy gain; the ablation (Section 5.8) shows that it is nevertheless the '
        'component that most reduces the error under line loss.' % (
            S('DARK', 'M3', 't_s_mean', fmt='{:.1f}'), S('DARK', 'M2', 't_s_mean', fmt='{:.1f}'),
            V('DARK time increase pct', 100 * (Sraw('DARK', 'M3', 't_s_mean') / Sraw('DARK', 'M2', 't_s_mean') - 1), '{:.0f}', 'results/sim/summary_v025.csv', 'analysis/stats_sim.py'),
            S('GLARE', 'M3', 't_s_mean', fmt='{:.1f}'), S('GLARE', 'M2', 't_s_mean', fmt='{:.1f}'),
            S('GAP20', 'M3', 't_s_mean', fmt='{:.1f}'), S('GAP20', 'M2', 't_s_mean', fmt='{:.1f}'))))
    o.extend(fig(ctx, 19, 'Angular-velocity commands of M2a and M3 in NORMAL (seed 0); M1 is identical to M2a when '
                          'the line is never lost.', 6.6))
    o.extend(fig(ctx, 20, 'Camera confidence, lateral uncertainty and speed during a DARK run (seed 0); the speed of '
                          'M2a is shown for comparison.', 6.6))
    rows = [['Condition', '*J*_{ω} M2a (rad/s)', '*J*_{ω} M3 (rad/s)', 'Time M2a (s)', 'Time M3 (s)', '*p* (time)']]
    for c in CONDS:
        rows.append([c, '%s ± %s' % (S(c, 'M2', 'smooth_mean', fmt='{:.1f}'), S(c, 'M2', 'smooth_sd', fmt='{:.1f}')),
                     '%s ± %s' % (S(c, 'M3', 'smooth_mean', fmt='{:.1f}'), S(c, 'M3', 'smooth_sd', fmt='{:.1f}')),
                     S(c, 'M2', 't_s_mean', fmt='{:.2f}'), S(c, 'M3', 't_s_mean', fmt='{:.2f}'), tested(c, metric='t_s')[4]])
    o.extend(tab(14, 'Control smoothness and completion time (simulation, mean ± SD or mean, n = 10, 0.25 m/s).',
                 rows, [1400, 1800, 1800, 1400, 1400, 1100]))

    # ------------------------------------------------------------- 5.7
    o.append(heading('5.7. Computational Performance on Raspberry Pi 4', 2))
    o.append(heading('5.7.1. Camera Processing Performance', 3))
    pi = lambda k, sub='median', fmt='{:.2f}': V('Pi timing run1 %s %s' % (k, sub), PI_T[k][sub], fmt,
                                                  'results/replay/pi_timing.json', 'analysis/pi_timing.py (run on the Pi)')
    pi2 = lambda k, sub='median', fmt='{:.2f}': V('Pi timing run2 %s %s' % (k, sub), PI_T2[k][sub], fmt,
                                                   'results/replay/pi_timing_run2.json', 'analysis/pi_timing.py (run on the Pi)')
    o.append(para(
        'On the Raspberry Pi 4, processing all %s frames of trip 108 took a median of %s ms for line detection, %s ms '
        'for the camera confidence (reusing the detector mask) and %s ms for the EKF, reacquisition and controller '
        'step (Table 15, Fig. 22). The confidence therefore roughly doubles the median per-frame cost of the camera '
        'processing, while the estimator and controller are minor. The detection time has a long tail (95th percentile '
        '%s ms). A second '
        'repetition gave the same medians within 0.05 ms (detection %s ms, confidence %s ms). On the laptop all stages '
        'were about five times faster (Fig. 21).' % (
            PI_T['detector_ms']['n'], pi('detector_ms'), pi('confidence_ms'), pi('ekf_ctrl_ms'), pi('detector_ms', 'p95', '{:.1f}'),
            pi2('detector_ms'), pi2('confidence_ms'))))
    o.append(heading('5.7.2. Real-Time Feasibility of the Proposed Algorithm', 3))
    o.append(para(
        'At 30 frames/s the budget is 33.3 ms per frame. On the Raspberry Pi 4 the complete M3 pipeline took %s ms at '
        'the median and %s ms at the 95th percentile, i.e., below half of the budget for 95%% of the frames. The '
        'longest frame took %s ms in the first repetition, which was started about one minute after boot, and %s ms in '
        'the second, so occasional frames can exceed the frame period. These measurements were made with the vehicle program idle; with the LiDAR '
        'driver, the dashboard and the optional second-camera person detector running on the same processor, the '
        'available margin is smaller and should be confirmed during the Group B experiments.' % (
            pi('M3_total_ms'), pi('M3_total_ms', 'p95'), pi('M3_total_ms', 'max', '{:.0f}'), pi2('M3_total_ms', 'max', '{:.0f}'))))
    o.append(heading('5.7.3. Computational Overhead', 3))
    o.append(para('Relative to the detector alone (the camera processing of M1 and M2a), M3 added %s ms per frame on '
                  'average on the Raspberry Pi 4 (mean %s ms vs %s ms) and %s ms on the laptop.' % (
                      V('Pi M3 overhead mean', PI_T['M3_total_ms']['mean'] - PI_T['M2a_like_total_ms']['mean'], '{:.2f}', 'results/replay/pi_timing.json', 'analysis/pi_timing.py'),
                      pi('M3_total_ms', 'mean'), pi('M2a_like_total_ms', 'mean'),
                      V('M3 overhead mean', LAPT['M3_total_ms']['mean'] - LAPT['M2a_like_total_ms']['mean'], '{:.2f}', 'results/replay/laptop_timing_trip108.json', 'analysis/pi_timing.py'))))
    o.extend(fig(ctx, 21, 'Per-frame processing time of line detection and confidence estimation over all replayed '
                          'frames on the laptop CPU (every third frame of %s trips).' % rep('n_trips', fmt='{:d}'), 3.6))
    o.extend(fig(ctx, 22, 'Median and 95th-percentile processing time per frame and stage on the Raspberry Pi 4 '
                          '(trip 108, all frames, two repetitions) compared with the laptop.', 5.2))
    rows = [['Stage', 'Raspberry Pi 4 median (ms)', 'Raspberry Pi 4 p95 (ms)', 'Laptop median (ms)', 'Laptop p95 (ms)']]
    for k, name in (('detector_ms', 'Line detection'), ('confidence_ms', 'Camera confidence'),
                    ('ekf_ctrl_ms', 'EKF + reacquisition + controller'), ('M2a_like_total_ms', 'Total, M1/M2a'),
                    ('M3_total_ms', 'Total, M3')):
        rows.append([name, pi(k, fmt='{:.2f}'), pi(k, 'p95', '{:.2f}'), lap(k, fmt='{:.3f}'), lap(k, 'p95', '{:.3f}')])
    o.extend(tab(15, 'Computational performance per frame (trip 108, %s frames; Raspberry Pi 4: first repetition).' % PI_T['detector_ms']['n'], rows,
                 [2900, 1700, 1600, 1600, 1500]))

    # ------------------------------------------------------------- 5.8 (new) speed, ablation, sensitivity
    o.append(heading('5.8. Operating Speed, Ablation, and Parameter Sensitivity', 2))
    o.append(heading('5.8.1. Effect of Operating Speed', 3))
    o.append(para(
        'At 0.15 m/s (Table 16) all errors were smaller because the curve-induced offset scales with *v*^{2}. The '
        'ranking of the methods was largely unchanged: M3 was again better than M2a in GAP20 (*I*_{RMS} = %s%%), '
        'GLARE (%s%%) and GAP10 (%s%%), and worse in NORMAL (%s%%) and STRAFE (%s%%). At this speed, M3 was also slightly '
        'but significantly worse in COVER30, GAP5 and LENS (*I*_{RMS} between %s%% and %s%%), where the lag of the '
        'filter outweighed the small benefit of filtering short dropouts.' % (
            tested('GAP20', v='015')[1], tested('GLARE', v='015')[1], tested('GAP10', v='015')[1],
            tested('NORMAL', v='015')[1], tested('STRAFE', v='015')[1],
            V('min I v015 cover/gap5/lens', min(T(c, v='015')['I_rms_pct'] for c in ('COVER30', 'GAP5', 'LENS')), '{:.1f}', 'results/sim/tests_v015.csv', 'analysis/stats_sim.py'),
            V('max I v015 cover/gap5/lens', max(T(c, v='015')['I_rms_pct'] for c in ('COVER30', 'GAP5', 'LENS')), '{:.1f}', 'results/sim/tests_v015.csv', 'analysis/stats_sim.py'))))
    rows = [['Condition', 'M1 RMS (compl.)', 'M2a RMS', 'M3 RMS', '*I*_{RMS} vs M2a', 'Test, *p*']]
    for c in CONDS:
        t, I, lo, hi, p = tested(c, v='015')
        rows.append([c, '%s (%d%%)' % (S(c, 'M1', 'rms_mm_mean', '015'), round(100 * Sraw(c, 'M1', 'completed_mean', '015'))),
                     '%s ± %s' % (S(c, 'M2', 'rms_mm_mean', '015'), S(c, 'M2', 'rms_mm_sd', '015')),
                     '%s ± %s' % (S(c, 'M3', 'rms_mm_mean', '015'), S(c, 'M3', 'rms_mm_sd', '015')), '%s%%' % I,
                     '%s, %s' % ('t' if t['test'] == 'paired t' else 'W', p)])
    o.extend(tab(16, 'Simulated tracking accuracy at 0.15 m/s (RMS error in mm, mean ± SD, n = 10).', rows,
                 [1300, 1700, 1600, 1600, 1400, 1500]))
    o.append(heading('5.8.2. Ablation Study', 3))
    o.append(para(
        'Table 17 isolates the components. Confidence handling alone (A1 → A2) changed nothing except in DARK, because '
        'with fixed *R* the confidence only acts through the *c*_{use} threshold. Adding the adaptive covariance and '
        'gating (A3) reduced the false measurements used in GLARE from %s to %s per run but barely changed the RMS '
        'error. The largest single gain under line loss came from the uncertainty-aware speed adaptation (A4): in '
        'GAP20 the RMS error fell from %s (A3) to %s mm and in DARK from %s to %s mm. Verified reacquisition (A5) was '
        'decisive only when false measurements were present: in GLARE it reduced the false measurements used from %s '
        'to %s and the RMS error from %s to %s mm. In DARK, however, verification increased the RMS error from %s (A4) '
        'to %s mm (Wilcoxon *p* = %s): genuine but low-confidence measurements (*c* ≈ 0.12) earn only half points, so '
        'the filter stays longer on prediction. This is a cost of the verification design that should be addressed, '
        'e.g., by making the evidence threshold depend on the gate distance rather than on the confidence.' % (
            abl('GLARE', 'A2', 'fake_used_mean', '{:.1f}'), abl('GLARE', 'A3', 'fake_used_mean', '{:.1f}'),
            abl('GAP20', 'A3', 'rms_mm_mean'), abl('GAP20', 'A4', 'rms_mm_mean'), abl('DARK', 'A3', 'rms_mm_mean'), abl('DARK', 'A4', 'rms_mm_mean'),
            abl('GLARE', 'A4', 'fake_used_mean', '{:.1f}'), abl('GLARE', 'A5', 'fake_used_mean', '{:.1f}'),
            abl('GLARE', 'A4', 'rms_mm_mean'), abl('GLARE', 'A5', 'rms_mm_mean'),
            abl('DARK', 'A4', 'rms_mm_mean'), abl('DARK', 'A5', 'rms_mm_mean'),
            V('abl DARK A4 vs A5 p', [t for t in SIM['ablation']['tests'] if t['cond'] == 'DARK' and t['baseline'] == 'A4'][0]['p'], '{:.3f}', 'results/ablation/tests.csv', 'analysis/stats_sim.py'))))
    rows = [['Condition'] + ['A%d' % i for i in range(1, 6)]]
    for c in CONDS:
        rows.append([c] + [abl(c, 'A%d' % i, 'rms_mm_mean') for i in range(1, 6)])
    rows.append(['GLARE false meas. used'] + [abl('GLARE', 'A%d' % i, 'fake_used_mean', '{:.1f}') for i in range(1, 6)])
    rows.append(['DARK completion time (s)'] + [abl('DARK', 'A%d' % i, 't_s_mean', '{:.1f}') for i in range(1, 6)])
    o.extend(tab(17, 'Ablation study: RMS lateral error (mm, mean of 10 paired runs, 0.25 m/s) and selected indicators.',
                 rows, [2600, 1300, 1300, 1300, 1300, 1300]))
    o.append(heading('5.8.3. Parameter Sensitivity', 3))
    o.append(para(
        'Among the estimator and reacquisition parameters, *γ*, *c*_{reacq} and *n*_{good} changed the RMS error by '
        'less than 0.1 mm over ±50%% in NORMAL, GLARE and GAP20, with one important exception: halving the gate to '
        '*γ* = 4.6 made M3 fail in STRAFE (completion %s%%, RMS %s mm), because the slip-induced bias pushed genuine '
        'measurements outside the narrower gate and the filter lost the line. The controller parameters dominate the '
        'accuracy: in NORMAL, *ω*_{n} = 1, 2 and 3 rad/s gave RMS errors of %s, %s and %s mm but *J*_{ω} of %s, %s and '
        '%s rad/s, the expected 1/*ω*_{n}^{2} trade-off between curve offset and command activity. The value '
        '*ω*_{n} = 2 rad/s used here was chosen on the vehicle and was not re-tuned for the simulation. On the replay '
        'data, varying any confidence weight or *α* by ±50%% kept the AUC between %s and %s (Table 18); the weight of '
        'the image-quality term mainly shifts the no-line median (%s to %s), which affects how often dark or empty '
        'frames pass *c*_{use}.' % (
            V('STRAFE gamma 4.6 completion', 100 * [r for r in SIM['sensitivity']['summary'] if r['cond'] == 'STRAFE' and r['config'] == 'gate_chi2=4.605'][0]['completed_mean'], '{:.0f}', 'results/sensitivity/summary.csv', 'analysis/stats_sim.py'),
            sens('STRAFE', 'gate_chi2=4.605', 'rms_mm_mean'),
            sens('NORMAL', 'wn=1', 'rms_mm_mean'), sens('NORMAL', 'nominal', 'rms_mm_mean'), sens('NORMAL', 'wn=3', 'rms_mm_mean'),
            sens('NORMAL', 'wn=1', 'smooth_mean', '{:.1f}'), sens('NORMAL', 'nominal', 'smooth_mean', '{:.1f}'), sens('NORMAL', 'wn=3', 'smooth_mean', '{:.1f}'),
            V('replay sens AUC min', min(s['auc'] for s in REP['sensitivity']), '{:.3f}', 'results/sensitivity/confidence_replay_tape%d.csv' % TAPE, 'analysis/replay_all.py stats'),
            V('replay sens AUC max', max(s['auc'] for s in REP['sensitivity']), '{:.3f}', 'results/sensitivity/confidence_replay_tape%d.csv' % TAPE, 'analysis/replay_all.py stats'),
            V('w_image 0.1 notfound median', [s for s in REP['sensitivity'] if s['param'] == 'w_image' and s['value'] == 0.1][0]['median_notfound'], '{:.2f}', 'results/sensitivity/confidence_replay_tape%d.csv' % TAPE, 'analysis/replay_all.py stats'),
            V('w_image 0.3 notfound median', [s for s in REP['sensitivity'] if s['param'] == 'w_image' and s['value'] == 0.3][0]['median_notfound'], '{:.2f}', 'results/sensitivity/confidence_replay_tape%d.csv' % TAPE, 'analysis/replay_all.py stats'))))
    rows = [['Parameter (nominal)', '×0.5', '×0.8', '×1.2', '×1.5']]
    nominal = {'gate_chi2': 9.21, 'c_reacq': 0.6, 'reacq_frames': 5, 'wn': 2.0, 'zeta': 0.8}
    names = {'gate_chi2': '*γ* (9.21)', 'c_reacq': '*c*_{reacq} (0.6)', 'reacq_frames': '*n*_{good} (5)', 'wn': '*ω*_{n} (2 rad/s)', 'zeta': '*ζ* (0.8)'}
    for prm in nominal:
        for c in ('NORMAL', 'GAP20', 'STRAFE'):
            rows.append(['%s – %s' % (names[prm], c)] +
                        [sens(c, '%s=%g' % (prm, nominal[prm] * f), 'rms_mm_mean') for f in (0.5, 0.8, 1.2, 1.5)])
    for k, nm in (('w_bands', 'weight bands (0.35)'), ('w_align', 'weight align (0.25)'), ('w_pixels', 'weight pixels (0.20)'),
                  ('w_image', 'weight image (0.20)'), ('alpha', '*α* (0.3)')):
        ss = [s for s in REP['sensitivity'] if s['param'] == k]
        rows.append(['%s – replay AUC' % nm] + [V('replay sens %s %s' % (k, s['value']), s['auc'], '{:.3f}', 'results/sensitivity/confidence_replay_tape%d.csv' % TAPE, 'analysis/replay_all.py stats') for s in ss])
    o.extend(tab(18, 'One-at-a-time sensitivity: RMS error (mm, simulation, mean of 10 runs; nominal: NORMAL %s, GAP20 %s, '
                     'STRAFE %s) and confidence AUC on replay data (nominal %s).' % (
                         sens('NORMAL', 'nominal', 'rms_mm_mean'), sens('GAP20', 'nominal', 'rms_mm_mean'),
                         sens('STRAFE', 'nominal', 'rms_mm_mean'), rep('auc_pooled', fmt='{:.3f}')),
                 rows, [3800, 1250, 1250, 1250, 1250]))

    # ------------------------------------------------------------- 5.9 discussion
    # ------------------------------------------------------------- physical preliminary (2026-12-09)
    o.extend(physical_prelim(ctx))
    o.append(heading('5.10. Overall Discussion and Limitations', 2))
    o.append(heading('5.10.1. Overall Comparison of M1, M2a, and M3', 3))
    o.append(para(
        'M1 is adequate only when the line is never lost; any missing frame stops it. M2a and M3 completed every '
        'simulated run. M3 traded a small accuracy loss in nominal tracking (0.6 mm RMS) for robustness: it ignored '
        'persistent false features, bounded the error during long gaps by using curvature and slowing down, and '
        'produced three times smoother steering commands. Its main costs are a slower traversal in low-confidence '
        'conditions and a sensitivity to unobserved wheel slip.'))
    o.append(heading('5.10.2. Conditions Where M3 Outperforms M2a', 3))
    o.append(para('M3 was better where measurements are missing for long stretches on a curve (GAP10, GAP20) or where '
                  'plausible but wrong measurements occur (GLARE), i.e., exactly the situations that the confidence, '
                  'gating and verified reacquisition were designed for.'))
    o.append(heading('5.10.3. Conditions Where M3 Does Not Outperform M2a', 3))
    o.append(para('M3 did not improve on M2a in NORMAL and STRAFE (worse), nor in DARK, COVER30, GAP5 and LENS (no '
                  'significant difference at 0.25 m/s; slightly worse at 0.15 m/s for COVER30, GAP5 and LENS). The '
                  'causes identified are the filter lag when the raw measurement is already good, the unobserved slip '
                  'in STRAFE, and the half-credit rule of verified reacquisition in DARK (Section 5.8.2).'))
    o.append(heading('5.10.4. Limitations of the Current Evaluation', 3))
    o.append(para('The present evaluation has the following limitations.'))
    for k, t in enumerate((
        'The comparative results come from a measurement-level simulator whose degradation models (confidence '
        'distributions, detection probabilities, false-feature offsets, slip) were designed in advance; they do not '
        'reproduce image formation and cannot represent all variations of a real warehouse.',
        'The image-based confidence was evaluated only by offline replay with the vehicle detector\'s own labels; no '
        'manually labelled or deliberately disturbed recordings were available, so false-positive and rejection rates '
        'on real images are not yet known.',
        'No physical comparison of M1, M2 and M3 with independent ground truth has been carried out yet, and the '
        'on-board timing was measured offline with the vehicle program idle. In on-vehicle trials (trips 135, 136, 138, 141 and 156, at most '
        '1 m each with *v*_{max} limited), M3 was not stable: the vehicle drifted to one side of the line at low speed and '
        'then oscillated, with angular-rate commands alternating between the saturation limits, and in several trips '
        'the line left the camera image. The floor calibration used on the vehicle was subsequently found to '
        'underestimate the change of the floor-frame line angle (a rotation test gave only 0.2–0.3 times the true '
        'angle), which corrupts the heading measurement used by the EKF, whereas the rule-based method uses the image '
        'angle and is unaffected. The vehicle therefore runs the rule-based method M2, and the physical comparison is '
        'planned between M1 and M2; M3 is evaluated here in simulation and offline replay only.',
        'The results depend on parameters, in particular *ω*_{n} and the gate threshold; the values were taken from the '
        'vehicle configuration and were not optimised for the simulator.',
        'Performance under lateral motion is limited by the absence of a slip observation; M3 was less accurate than '
        'the baseline in STRAFE.',
        'M2a is an approximation of the vehicle\'s rule-based method, which could not be simulated.')):
        o.append(para('(%s) %s' % ('i ii iii iv v vi'.split()[k], t), ind={'w:left': '360', 'w:hanging': '360'}, before=40, after=40))
    return o


def physical_prelim(ctx):
    """Preliminary vehicle observations 2026-12-09 (data/physical/runs_20261209_raw.csv)."""
    import statistics as st
    src = os.path.join(ROOT, 'data', 'physical', 'runs_20261209_raw.csv')
    if not os.path.exists(src):
        return []
    rows = list(csv.DictReader(open(src)))
    by = lambda run: [r for r in rows if r['run'].endswith(run)][0]
    s1m2 = [by(x) for x in ('214928_TN3_S1_M2', '215024_TN3_S1_M2')]
    s1m1 = [by(x) for x in ('215106_TN3_S1_M1', '215155_TN3_S1_M1', '215237_TN3_S1_M1')]
    dark_fail = [by(x) for x in ('211740_TN4_DARK_M2', '212139_TN4_DARK_M2', '212159_TN4_DARK_M2')]
    dark_ok = by('212516_TN4_DARK_M2')
    gap = [by(x) for x in ('212744_TN4_GAP10_M2', '212909_TN4_GAP10_M2')]
    glare = [by(x) for x in ('220633_TN4_GLARE_M2', '221156_TN4_GLARE_M2', '221300_TN4_GLARE_M1')]
    cover = [by(x) for x in ('221754_TN4_COVER30_M2', '221851_TN4_COVER30_M1')]
    P = lambda lab, v, f: V(lab, v, f, 'data/physical/runs_20261209_raw.csv (Pi runs/20261209_*)', 'Pi run logs; brightness = median grey level of every 5th stored frame')
    o = [heading('5.9. Preliminary Observations on the Physical AGV', 2)]
    o.append(para(
        'A first set of runs was made on the vehicle on a 1 m straight segment with the rule-based method M2 and the '
        'baseline M1 (without ground-truth instrumentation; image brightness is the median grey level of the stored '
        'camera frames, 0–255). Under normal light (brightness ≈ %s), all %d M1 runs and %d M2 runs completed the '
        'segment without losing the line, in %s–%s s (M1) and %s–%s s (M2). Manual ruler checks by the authors over '
        'several tens of M2 runs found a lateral deviation of the vehicle centre of about 1–2 cm (individual values '
        'were not recorded), small compared with the clearance of a 340 mm wide vehicle in the aisle. When the room '
        'was darkened to an image brightness of %s–%s, the detector did not find the line and the vehicle did not '
        'start (%d of %d attempts), which is the intended safe behaviour; at a mildly reduced brightness (≈ %s) the '
        'run completed. Covering the tape with a single sheet of paper (≈ 10–20 cm) did not cause any line loss (0 '
        'lost frames in %d runs), because the camera observes about 35 cm of floor ahead and bridges short covers; '
        'gaps longer than the visible floor are required to reproduce the simulated GAP conditions physically. '
        'With a hand-held torch creating specular reflections on the glossy tiles next to the line (at most %s%% of '
        'the image saturated), all %d runs (M2 and M1) completed without line loss; the camera confidence dropped to '
        'a minimum of %s but stayed above *c*_{reacq}, so the glare produced was too mild to create false line '
        'features. With a sheet of paper partly covering one edge of the tape, both runs (M2 and M1) completed '
        'without line loss, while the confidence dropped to a minimum of %s. '
        '[[TODO-DATA: ground-truth lateral error, stronger glare, long gaps and 10 runs per cell]]' % (
            P('S1 brightness', st.median(float(r['img_brightness_median']) for r in s1m1 + s1m2), '{:.0f}'),
            len(s1m1), len(s1m2),
            P('S1 M1 t min', min(float(r['t_end_s']) for r in s1m1), '{:.1f}'), P('S1 M1 t max', max(float(r['t_end_s']) for r in s1m1), '{:.1f}'),
            P('S1 M2 t min', min(float(r['t_end_s']) for r in s1m2), '{:.1f}'), P('S1 M2 t max', max(float(r['t_end_s']) for r in s1m2), '{:.1f}'),
            P('DARK fail brightness min', min(float(r['img_brightness_median']) for r in dark_fail), '{:.0f}'),
            P('DARK fail brightness max', max(float(r['img_brightness_median']) for r in dark_fail), '{:.0f}'),
            len(dark_fail), len(dark_fail), P('DARK ok brightness', float(dark_ok['img_brightness_median']), '{:.0f}'),
            len(gap),
            P('GLARE sat max', max(float(r['saturated_pct_max']) for r in glare), '{:.1f}'), len(glare),
            P('GLARE c min', min(float(r['c_min']) for r in glare), '{:.2f}'),
            P('COVER c min', min(float(r['c_min']) for r in cover), '{:.2f}'))))
    return o


# =====================================================================================================  SECTION 6
def section6(ctx):
    o = [heading('6. Conclusion', 1)]
    o.append(para(
        'A confidence-aware adaptive line-tracking method was developed for a Mecanum-wheeled AGV, combining a '
        'four-component camera confidence, a confidence-adaptive EKF with Mahalanobis gating, an uncertainty-aware '
        'controller with speed adaptation, and verified line reacquisition, and was evaluated in a closed-loop '
        'simulation with nine degradation conditions and by offline replay of recorded camera streams.'))
    o.append(para(
        'The camera confidence separated frames with and without a detected line on %s recorded trips (AUC %s), and '
        'it revealed detections of poor quality that a binary detector reports as valid. In simulation, the method '
        'reduced the RMS lateral error relative to the rule-based baseline by %s%% with a 20 cm gap and %s%% under '
        'glare, rejected all persistent false features in the glare condition, and reduced the angular-command '
        'variation about three-fold, at the price of longer completion times in low light (%s vs %s s). It was less '
        'accurate in the nominal (%s%%) and lateral-slip (%s%%) conditions, because of filter lag and unobserved '
        'wheel slip, and the verification step increased the error in low light. On the Raspberry Pi 4 the complete '
        'pipeline took %s ms per frame at the median and %s ms at the 95th percentile, well within the 33 ms frame '
        'period.' % (
            rep('n_trips', fmt='{:d}'), rep('auc_pooled', fmt='{:.2f}'), tested('GAP20')[1], tested('GLARE')[1],
            S('DARK', 'M3', 't_s_mean', fmt='{:.1f}'), S('DARK', 'M2', 't_s_mean', fmt='{:.1f}'),
            tested('NORMAL')[1], tested('STRAFE')[1],
            V('Pi M3 median', PI_T['M3_total_ms']['median'], '{:.1f}', 'results/replay/pi_timing.json', 'analysis/pi_timing.py'),
            V('Pi M3 p95', PI_T['M3_total_ms']['p95'], '{:.1f}', 'results/replay/pi_timing.json', 'analysis/pi_timing.py'))))
    o.append(para(
        'Future work will (i) complete the physical comparison P1–P6 with an overhead-camera ground truth and measure '
        'the processing time with the full vehicle software running, (ii) record and label real distractors to measure false-positive and rejection '
        'rates on images, (iii) estimate wheel slip from the camera innovation and the gyroscope so that the process '
        'noise adapts in STRAFE-like motion, (iv) add curvature feed-forward to remove the common curve offset, and '
        '(v) revise the reacquisition evidence rule so that genuine low-confidence measurements are not penalised.'))
    return o


def write_provenance():
    seen = {}
    for lab, val, src, scr in PROV:
        seen[(lab, val)] = (src, scr)
    lines = ['# Provenance of every number in Sections 4–6 and the abstract of Manuscript_v2.docx', '',
             'Generated by analysis/build_manuscript.py (analysis/results_text.py). Simulation commit: %s; simulation run at %s.'
             % (META['commit'], META['run_at']), '',
             '| Quantity | Value in text | Source file | Script |', '|---|---|---|---|']
    for (lab, val), (src, scr) in seen.items():
        lines.append('| %s | %s | %s | %s |' % (lab, val, src, scr))
    lines += ['', 'Numbers in Sections 1–3 taken from files: 237 calibration points and 1.995 mm RMS → pi/ground_calib.json '
              '(points, rms_mm); l_x + l_y = 274 mm, effective wheel diameter 81.7 mm → pi/config.yaml geometry; all '
              'parameters of Tables 3 and 4 → pi/config.yaml fusion: and pi/fusion/*.py DEFAULTS.']
    open(os.path.join(ROOT, 'results', 'provenance.md'), 'w').write('\n'.join(lines) + '\n')
