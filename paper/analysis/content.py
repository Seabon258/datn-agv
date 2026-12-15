"""Text content of Manuscript v2 that is new or rewritten (used by build_manuscript.py).

Markup: **bold**, *italic*, _{sub}, ^{sup}, [[TODO-...]] (yellow), {cite:doi;doi}, {eq:label}.
Numbers in Sections 5-6 are NOT typed here: they are read from results/*.json via results_text.py.
"""
import os
import re

from docxlib import E, M, caption, eqpara, heading, image_para, para, q, table, text_of

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ------------------------------------------------------------------ Introduction (citations re-keyed to DOIs)
INTRO_P1 = (
    'Automated guided vehicles (AGVs) {cite:10.3390/su18010538;10.1016/j.trpro.2023.11.168;10.1016/j.procir.2025.08.198;'
    '10.1016/j.ejor.2021.01.019} have become an important component of intralogistics systems, supporting repetitive '
    'material transportation in warehouses, manufacturing facilities, and distribution centers. Their deployment can '
    'improve operational efficiency, reduce manual handling, and provide more consistent material flow. However, the '
    'implementation of reliable AGV systems remains challenging, particularly in small and medium-sized facilities where '
    'infrastructure cost, installation complexity, and flexibility are important considerations '
    '{cite:10.1016/j.ejor.2004.09.020;10.32604/cmes.2022.021451;10.1016/j.ejor.2021.01.019;10.1016/j.procs.2018.10.222}. '
    'Vision-based line following offers a practical solution for such environments because it relies on relatively '
    'inexpensive cameras and simple floor markings rather than dedicated magnetic or laser-based guidance '
    'infrastructure. Nevertheless, the reliability of visual navigation depends strongly on image quality and '
    'environmental conditions. Changes in illumination, floor reflections, partial occlusion, and discontinuities in '
    'the guide line can introduce inaccurate measurements or temporarily interrupt visual tracking.')

INTRO_P2 = (
    'Existing approaches to AGV guidance can broadly be classified into conventional sensor-based tracking '
    '{cite:10.3390/app15052494;10.7736/JKSPE.020.098}, vision-based line detection '
    '{cite:10.5772/58218;10.1016/j.rcim.2019.101856;10.1088/1742-6596/2476/1/012069}, '
    'and localization methods based on multi-sensor fusion {cite:10.3390/biomimetics10070478;10.3390/agronomy12081740;'
    '10.1109/CSIS-IAC70275.2026.11585010}. Conventional infrared and reflective sensors provide a simple and low-cost '
    'solution, but their performance can deteriorate when surface reflectivity, ambient illumination, or environmental '
    'interference changes. Camera-based approaches provide richer spatial information and greater flexibility in '
    'extracting line geometry {cite:10.1088/1361-6501/acd1a4}. For example, de Oliveira et al. {cite:10.3390/s19194111} '
    'investigated the use of a USB camera for AGV control, demonstrating the feasibility of estimating lateral and '
    'angular deviations from visual information. More recently, Nguyen et al. {cite:10.65731/ama/2026-0049} combined '
    'automatic gamma correction, Otsu thresholding, and fuzzy logic control to improve line extraction and tracking '
    'under varying illumination. Although image enhancement and adaptive control can improve visual tracking, these '
    'approaches primarily address the quality of image processing and the resulting control response. They do not, by '
    'themselves, provide a unified mechanism for quantifying measurement reliability and adapting the contribution of '
    'visual observations to state estimation when false or unreliable line detections occur.')

INTRO_P3 = (
    'Multi-sensor fusion provides another direction for improving navigation robustness. Extended Kalman filters '
    '(EKFs) {cite:10.1007/978-3-319-08338-4_25;10.3390/engproc2025115003} are widely used to combine wheel odometry, inertial measurements, '
    'and external observations within a common state-estimation framework. Recent studies have extended this approach '
    'to account for changing sensor quality. Xu and de Croon {cite:10.1016/j.robot.2024.104866} proposed CUAHN-VIO, in '
    'which a visual front-end estimates both homography transformations and their associated uncertainty, allowing '
    'the EKF to incorporate uncertainty-aware visual updates. Li and Du {cite:10.1080/01691864.2025.2497414} developed '
    'a lightweight LiDAR–visual–inertial estimator using an iterated error-state Kalman filter, demonstrating its '
    'ability to maintain operation when visual or LiDAR measurements deteriorate. Huang et al. '
    '{cite:10.3390/s26051653} introduced an adaptive multi-sensor localization method that detects degraded '
    'measurements and adjusts sensor fusion according to real-time quality assessments. Similarly, Zhang et al. '
    '{cite:10.3390/machines14090975} employed adaptive Kalman filtering and measurement-validity assessment to '
    'maintain stable visual target following under occlusion and intermittent detection failures. These studies '
    'demonstrate the growing importance of uncertainty-aware estimation and adaptive sensor fusion in mobile robotics. '
    'However, their objectives and system configurations differ from low-cost, camera-based line-following AGVs. In '
    'particular, visual odometry, LiDAR-based localization, and target-following systems do not directly address the '
    'geometric constraints of line tracking or the need to verify a newly detected guide line before resuming '
    'closed-loop motion.')

try:
    from results_text import CONTRIB4
except ImportError:
    CONTRIB4 = None

ROADMAP = (
    'The remainder of this paper is organized as follows. Section 2 describes the AGV platform, the floor-calibrated '
    'camera measurement, the Mecanum kinematic model, and the line-relative problem formulation. Section 3 presents '
    'the proposed confidence-aware adaptive tracking method. Section 4 describes the experimental setup and evaluation '
    'methodology. Section 5 reports and discusses the results, including comparative and ablation studies. Finally, '
    'Section 6 concludes the paper and outlines directions for further research.')

TAPE_SENTENCE = (
    'where *W*_{tape} = 46 mm is the measured width of the tape and *s*(*v*) is the floor-calibration scale (2). '
    'A band is valid when its longest detected '
    'segment has a width between 0.4 and 2.5 times the expected width. Excessively wide segments receive half credit. '
    'Thus,')

EKF_INTRO = (
    'The EKF estimates the line-relative state *x*_{k} defined in ({eq:state}) by fusing camera measurements with '
    'Mecanum odometry and gyroscope data. The state is propagated with the nonlinear prediction model ({eq:pred}), in '
    'which *v*_{x} and *v*_{y} are the encoder-derived body velocities and *ω* is the gyroscope rate; the corresponding '
    'Jacobian *F*_{k} is given in ({eq:jac}).')

EKF_MEAS = (
    'The camera supplies the calibrated measurement *z*_{k} = [*d*_{cam}, *ψ*_{cam}]^{T} of ({eq:calMeas}), which is '
    'related to the state through the linear measurement model ({eq:meas}).')

EPS_SENTENCE = ('where *ε* = *c*_{min}^{2} with *c*_{min} = 0.05 prevents numerical instability (the confidence is '
                'floored at 0.05 before squaring), and')

PSIREF_SENTENCE = (
    'With *k*_{d} = *ω*_{n}^{2}/*v*, the closed-loop error dynamics follow *s*^{2} + 2*ζω*_{n}*s* + *ω*_{n}^{2} = 0 '
    'at every speed. Because *k*_{d} becomes large at low speed, a large initial offset would command a steep approach '
    'angle that moves the line out of the narrow camera field of view. The law ({eq:law}) is therefore implemented in '
    'the equivalent form ({eq:psiref}), in which the commanded approach angle *ψ*_{ref} is limited to '
    '*ψ*_{ref,max} = 10°. For |*ψ*_{ref}| < *ψ*_{ref,max}, ({eq:psiref}) is identical to ({eq:law}). The integral gain '
    'was set to *k*_{i} = 0 and *v*_{floor} = 0.05 m/s in all experiments.')

CTRL_PARAMS = (
    'Here, *v*_{max} = 0.25 m/s, *g*_{min} = 0.3, *c*_{lo} = 0.2, *c*_{hi} = 0.7, *σ*_{ok} = 1 cm, and '
    '*σ*_{stop} = 5 cm. The parameters *ρ* = 0.4 and *ψ*_{full} = 30° determine the speed reduction due to heading '
    'error. The longitudinal acceleration is limited to 0.4 m/s^{2}. As shown in Fig. 7, these mechanisms reduce the '
    'vehicle speed when visual confidence decreases or state uncertainty increases, and stop the vehicle when the '
    'lateral uncertainty exceeds *σ*_{stop}.')

DATA_AVAIL = (
    '**Data and code availability** The vehicle software, the closed-loop simulator, and the estimation code are '
    'available at https://github.com/Seabon258/datn-agv. [[TODO: push the paper/analysis scripts and results used for '
    'this manuscript and cite the exact commit or a DOI archive (e.g., Zenodo)]]')


# ------------------------------------------------------------------ abstract (stage 7)
def abstract(ctx):
    try:
        import results_text
        return results_text.abstract(ctx)
    except ImportError:
        return [para('**Abstract** [[TODO: abstract (Stage 7)]]')]


# ------------------------------------------------------------------ figures (stage 6)
FIG_WIDTH = {1: 6.3, 2: 4.6, 3: 6.3, 4: 6.3, 5: 6.3, 6: 6.0, 7: 6.0, 8: 5.2}


def figure(ctx, n):
    path = os.path.join(ROOT, 'figures', 'fig%02d.png' % n)
    if os.path.exists(path):
        return [image_para(ctx['media'], path, FIG_WIDTH.get(n, 6.3))]
    return [para('[[TODO-FIG %d: figure not yet generated]]' % n, jc='center')]


# ------------------------------------------------------------------ tables 3 and 4 (rebuilt)
def table3(ctx, old):
    rows = [['Parameter', 'Value'],
            ['Number of horizontal bands *N*', '6'],
            ['Tape-width parameter *W*_{tape}', '46 mm'],
            ['Valid-band width range', '0.4–2.5 *w*_{exp}'],
            ['Alignment residual scale', '8 mm'],
            ['Pixel-ratio limits *q*_{lo}, *q*_{hi}', '0.2, 4'],
            ['Brightness trapezoid *g*_{b}', '[25, 60, 200, 245]'],
            ['Confidence weights (bands, align, pixels, image)', '0.35, 0.25, 0.20, 0.20'],
            ['EMA coefficient *α*', '0.3']]
    return table(rows, [5200, 3600])


def table4(ctx, old):
    rows = [['Parameter', 'Value'],
            ['State vector', '[*d*, *ψ*, *κ*]^{T}'],
            ['Process noise *q*_{d}, *q*_{ψ}', '(5 mm)^{2}/s, (1°)^{2}/s'],
            ['Curvature process-noise coefficient *q*_{κ}', '1.5 m^{−2} per m travelled'],
            ['Strafe noise scaling factor *k*_{strafe}', '3'],
            ['Nominal lateral / heading measurement SD', '5 mm / 2°'],
            ['Confidence floor *c*_{min}', '0.05'],
            ['Mahalanobis threshold *γ*', '9.21'],
            ['Usable / reacquisition confidence *c*_{use}, *c*_{reacq}', '0.1, 0.6'],
            ['Reacquisition evidence *n*_{good}', '5'],
            ['Maximum reference speed *v*_{max}', '0.25 m/s'],
            ['Minimum confidence speed factor *g*_{min}', '0.3'],
            ['Confidence limits *c*_{lo}, *c*_{hi}', '0.2, 0.7'],
            ['Lateral uncertainty limits *σ*_{ok}, *σ*_{stop}', '0.01, 0.05 m'],
            ['Heading slow-down *ρ*, *ψ*_{full}', '0.4, 30°'],
            ['Natural frequency *ω*_{n}', '2 rad/s'],
            ['Damping ratio *ζ*', '0.8'],
            ['Approach-angle limit *ψ*_{ref,max}', '10°'],
            ['Angular rate / acceleration limits', '0.6 rad/s, 3 rad/s^{2}']]
    return table(rows, [5600, 3200])


# ------------------------------------------------------------------ Section 4
def section4(ctx):
    try:
        import results_text
        if hasattr(results_text, 'section4'):
            return results_text.section4(ctx)
    except ImportError:
        pass
    return section4_v1(ctx)


def section4_v1(ctx):
    """v1 Section 4 with only stage-1 fixes (heading levels, captions, equation numbers)."""
    from build_manuscript import as_caption, as_heading, eq_from
    O = ctx['O']
    out = []
    eqs = {313: 'erms', 316: 'emax', 321: 'jw', 361: 'ermsP', 363: 'emaxP', 379: 'irms'}
    for i in range(284, 397):
        p = O[i]
        if p.tag == q('w:tbl'):
            out.append(p)
            continue
        t = text_of(p).strip()
        if i in (362, 364) or (not t and p.find('.//' + q('m:oMath')) is None):
            continue
        if i == 316:
            for mt in p.iter(q('m:t')):
                if mt.text == 'k(k)':
                    mt.text = 'y'
                    ssub = mt.getparent().getparent().getparent()
                    from docxlib import M as MM
                    ssub.addnext(MM.r('(k)'))
        if i in eqs:
            out.append(eq_from(p, eqs[i]))
        elif re.match(r'^\d+\.(\d+\.)*\s', t) or re.match(r'^\d+\.\d+(\.\d+)?\.', t):
            out.append(as_heading(p))
        elif re.match(r'^Table \d+\.', t):
            out.append(caption(t, keep_next=True))
        else:
            if i == 294 or 'approximately 34 mm' in t:
                pass
            out.append(p)
    # factual fix: tape width (Table 5, 4.3.1)
    for el in out:
        for tt in el.iter(q('w:t')):
            if tt.text and 'approximately 34 mm wide' in tt.text:
                tt.text = tt.text.replace('approximately 34 mm wide', '46 mm wide')
    return out


# ------------------------------------------------------------------ Sections 5 and 6
def section5(ctx):
    try:
        import results_text
        if hasattr(results_text, 'section5'):
            return results_text.section5(ctx)
    except ImportError:
        pass
    from build_manuscript import as_heading
    O = ctx['O']
    out = [as_heading(O[397], 1)]
    for i in range(413, 487):
        p = O[i]
        t = text_of(p).strip()
        if re.match(r'^\d+\.\d+(\.\d+)?\.', t):
            out.append(as_heading(p))
        elif re.match(r'^(Fig\.|Table) \d+\.', t):
            out.append(caption(t))
    out.append(para('[[TODO-DATA: Section 5 is written in Stage 7 from results/*.csv]]'))
    for i in range(487, 493):
        out.append(O[i])
    return out


def section6(ctx):
    try:
        import results_text
        if hasattr(results_text, 'section6'):
            return results_text.section6(ctx)
    except ImportError:
        pass
    from build_manuscript import as_heading
    O = ctx['O']
    return [as_heading(O[493], 1)] + [O[i] for i in range(494, 500)]
