"""Test P3 (fusion/): Kalman [d, psi, kappa], bo dieu khien thich nghi + trong tai an toan, tai bat line,
so sanh M1 / M2a / M3 tren mo phong vong kin co doan suy giam. Khong can xe."""
import math
import os
import sys

import numpy as np
import pytest
import yaml

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI)
from fusion.adaptive_controller import AdaptiveController      # noqa: E402
from fusion.line_kf import LineKF                               # noqa: E402
from fusion.methods import make_method                          # noqa: E402
from fusion.reacquisition import DEGRADED, TRACKING, Reacquisition   # noqa: E402
from fusion import sim_fusion as SF                             # noqa: E402

FCFG = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))['fusion']
DT = 1 / 30.0


# ---------------------------------------------------------------- Kalman
def test_meas_sign_convention():
    """line nam ben PHAI anh (g_offset > 0) <=> xe ben TRAI line (d > 0); goc anh + <=> psi +."""
    z = LineKF.meas_from_detector(20.0, 5.0)
    assert z[0] == pytest.approx(0.020 * math.cos(math.radians(5)))
    assert z[1] == pytest.approx(math.radians(5))


def test_predict_kinematics():
    kf = LineKF(FCFG)
    kf.reset([0.0, math.radians(10)])
    for _ in range(30):                                   # 1 s, 0.2 m/s, lech huong 10 do sang trai -> d tang
        kf.predict(0.2, 0.0, 0.0, DT)
    assert kf.x[0] == pytest.approx(0.2 * math.sin(math.radians(10)), rel=0.02)
    kf.reset([0.0, 0.0])
    for _ in range(30):
        kf.predict(0.0, 0.0, 0.3, DT)                     # xoay trai 0.3 rad/s
    assert kf.x[1] == pytest.approx(0.3, rel=0.01)
    kf.reset([0.0, 0.0])
    kf.predict(0.0, 0.1, 0.0, 1.0)                        # di ngang trai 10 cm
    assert kf.x[0] == pytest.approx(0.1)


def test_converges_to_truth():
    rng = np.random.default_rng(0)
    kf = LineKF(FCFG)
    kf.reset([0.05, 0.0])                                 # sai 5 cm luc dau
    for _ in range(60):
        kf.predict(0.2, 0, 0, DT)
        kf.update([0.01 + rng.normal(0, 0.003), rng.normal(0, 0.02)], 0.9)
    assert abs(kf.x[0] - 0.01) < 0.004 and abs(kf.x[1]) < 0.02
    assert kf.sigma_d < 0.005


def test_low_confidence_means_less_trust():
    """R = R0 / c^k: c thap -> R lon -> 1 phep do keo uoc luong it hon."""
    moves = []
    for c in (0.9, 0.5, 0.15):
        kf = LineKF(FCFG)
        kf.reset([0.0, 0.0], [1e-4, 1e-3])
        kf.update([0.01, 0.0], c)
        moves.append(kf.x[0])
    assert moves[0] > moves[1] > moves[2] > 0
    kf = LineKF(FCFG)
    assert np.all(np.diag(kf.R(0.2)) > np.diag(kf.R(0.8)))
    assert np.allclose(kf.R(0.0), kf.R(FCFG['c_min']))   # chan duoi c_min


def test_gating_rejects_outlier():
    kf = LineKF(FCFG)
    kf.reset([0.0, 0.0], [1e-5, 1e-4])
    x0 = kf.x.copy()
    assert kf.update([0.10, 0.0], 0.9) is False           # vet gia lech 10 cm, c cao
    assert kf.last['rejected'] and kf.last['nis'] > FCFG['gate_chi2']
    assert np.allclose(kf.x, x0)
    assert kf.update([0.002, 0.0], 0.9) is True


def test_prediction_only_grows_uncertainty():
    kf = LineKF(FCFG)
    kf.reset([0.0, 0.0], [1e-5, 1e-4])
    s0 = kf.sigma_d
    for _ in range(60):
        kf.predict(0.2, 0, 0, DT)
    assert kf.sigma_d > s0 * 2
    # xe dung yen: do cong khong bat dinh them (theo quang duong)
    kf2 = LineKF(FCFG)
    kf2.reset([0.0, 0.0])
    p0 = kf2.P[2, 2]
    for _ in range(60):
        kf2.predict(0.0, 0, 0, DT)
    assert kf2.P[2, 2] == pytest.approx(p0)


def test_strafe_inflates_process_noise():
    a, b = LineKF(FCFG), LineKF(FCFG)
    a.reset([0, 0], [1e-6, 1e-6, 1e-9])                  # do cong da biet chac -> chi con anh huong cua Q
    b.reset([0, 0], [1e-6, 1e-6, 1e-9])
    a.p['kf_Q'] = b.p['kf_Q'] = [2.5e-5, 3.0e-4, 0.0]
    for _ in range(30):                                   # cung toc do tien, b them di ngang -> Q[d, psi] x2
        a.predict(0.2, 0.0, 0, DT)
        b.predict(0.2, 0.2, 0, DT)
    assert b.P[0, 0] > a.P[0, 0] and b.P[1, 1] > a.P[1, 1] * 1.5


def test_learns_curvature_on_arc():
    """Bam cung R = 0.8 m (kappa = 1.25): Kalman hoc kappa tu chuoi psi -> mat camera van tiep tuc cong."""
    kf = LineKF(FCFG)
    kf.reset([0.0, 0.0])
    v, kappa = 0.2, 1.25
    for _ in range(150):                                  # xe re dung theo line: wz = kappa * v, d = psi = 0
        kf.predict(v, 0, kappa * v, DT)
        kf.update([0.0, 0.0], 0.9)
    assert kf.kappa == pytest.approx(kappa, rel=0.15)


def test_log_fields():
    kf = LineKF(FCFG)
    kf.reset([0.012, 0.05])
    lg = kf.log()
    assert lg['kf_d_mm'] == pytest.approx(12.0) and set(lg) >= {'kf_sd_mm', 'kf_nis', 'kf_rejected'}


# ---------------------------------------------------------------- dieu khien + an toan
def _settle(ctl, d, psi, sd, c, n=90):
    for _ in range(n):
        v, wz, i = ctl.track(d, psi, sd, c, DT)
    return v, wz, i


def test_speed_drops_with_confidence_and_uncertainty():
    vs_c = [_settle(AdaptiveController(FCFG), 0, 0, 0.0, c)[0] for c in (0.9, 0.5, 0.1)]
    assert vs_c[0] == pytest.approx(FCFG['v_max'], rel=0.01) and vs_c[0] > vs_c[1] > vs_c[2] > 0
    vs_s = [_settle(AdaptiveController(FCFG), 0, 0, sd, 0.9)[0] for sd in (0.005, 0.02, 0.04)]
    assert vs_s[0] > vs_s[1] > vs_s[2] > 0


def test_lost_when_too_uncertain():
    v, wz, i = _settle(AdaptiveController(FCFG), 0.01, 0.0, FCFG['sigma_stop_m'] + 0.001, 0.9)
    assert i['lost'] and v == 0 and wz == 0


def test_steering_direction_and_limits():
    ctl = AdaptiveController(FCFG)
    v, wz, _ = _settle(ctl, 0.03, 0.0, 0.0, 0.9)           # xe lech TRAI line -> re PHAI (wz < 0)
    assert wz < 0
    v, wz, _ = _settle(AdaptiveController(FCFG), 0.0, 0.2, 0.0, 0.9)   # xe quay trai so voi line -> re phai
    assert wz < 0
    _, wz, _ = _settle(AdaptiveController(FCFG), 1.0, 0.0, 0.0, 0.9)
    assert abs(wz) <= FCFG['wz_max'] + 1e-9
    ctl = AdaptiveController(FCFG)                       # gioi han toc do doi wz -> khong giat
    _, w1, _ = ctl.track(0.05, 0, 0, 0.9, DT)
    assert abs(w1) <= FCFG['wz_rate'] * DT + 1e-9


def test_safety_always_wins():
    ctl = AdaptiveController(FCFG)
    v, wz, _ = _settle(ctl, 0, 0, 0.0, 1.0)
    assert v > 0.2
    assert ctl.arbitrate(v, wz, 'STOP')[:2] == (0.0, 0.0)            # c = 1 van dung
    assert ctl.v == 0.0                                                # dung NGAY, khong ramp
    v, wz, _ = _settle(ctl, 0, 0, 0.0, 1.0)
    v2, _, why = ctl.arbitrate(v, wz, 'SLOW')
    assert v2 == pytest.approx(FCFG['v_slow']) and why == 'lidar_slow'
    assert ctl.arbitrate(0.05, 0, 'SLOW')[0] == 0.05                  # SLOW khong tang toc
    for kw in ({'odo_age': 1.0}, {'cam_age': 1.0}, {'lidar_age': 1.0}):
        v, wz, _ = _settle(ctl, 0, 0, 0.0, 1.0)
        assert ctl.arbitrate(v, wz, None, **kw)[:2] == (0.0, 0.0)


@pytest.mark.parametrize('meth', ['M1', 'M2', 'M3'])
def test_methods_obey_safety(meth):
    m = make_method(meth, FCFG)
    for i in range(60):
        v, wz, info = m.step(i * DT, DT, (0.2, 0, 0), [0.0, 0.0], 0.9)
    assert v > 0
    v, wz, info = m.step(2.0, DT, (0.2, 0, 0), [0.0, 0.0], 0.9, lidar='STOP')
    assert (v, wz) == (0.0, 0.0) and info['safety'] == 'lidar_stop'


# ---------------------------------------------------------------- tai bat
def _feed(re, kf, zs, cs, t0=0.0, v=0.2):
    out = []
    for k, (z, c) in enumerate(zip(zs, cs)):
        kf.predict(v, 0, 0, DT)
        out.append(re.step(t0 + k * DT, z, c))
    return out


def test_gap_then_reacquire():
    kf = LineKF(FCFG)
    re = Reacquisition(kf, FCFG)
    _feed(re, kf, [[0.0, 0.0]] * 30, [0.9] * 30)
    assert re.state == TRACKING
    _feed(re, kf, [None] * 20, [0.1] * 20, t0=1.0)               # mat line 20 khung (~13 cm)
    assert re.state == DEGRADED
    r = _feed(re, kf, [[0.002, 0.0]] * 10, [0.9] * 10, t0=2.0)
    assert re.state == TRACKING and any(x['used'] for x in r)
    kinds = [e[1] for e in re.events]
    assert 'degraded' in kinds and 'reacquired' in kinds


def test_short_fake_stripe_not_reacquired():
    """Vet gia (bong / vet ban) lech 8 cm, c cao, keo dai 20 khung: KHONG duoc tai bat / khoi tao lai theo no."""
    kf = LineKF(FCFG)
    re = Reacquisition(kf, FCFG)
    _feed(re, kf, [[0.0, 0.0]] * 30, [0.9] * 30)
    r = _feed(re, kf, [[0.08, 0.0]] * 20, [0.8] * 20, t0=1.0)
    assert not any(x['used'] for x in r)
    assert abs(kf.x[0]) < 0.01
    assert 'reinit' not in [e[1] for e in re.events]


def test_reinit_after_long_consistent_offset():
    """Uoc luong troi xa trong luc mu, line that lech 8 cm, nhat quan > 1.5 s -> khoi tao lai."""
    kf = LineKF(FCFG)
    re = Reacquisition(kf, FCFG)
    _feed(re, kf, [[0.0, 0.0]] * 30, [0.9] * 30)
    _feed(re, kf, [[0.08, 0.0]] * (FCFG['reinit_frames'] + 5), [0.9] * (FCFG['reinit_frames'] + 5), t0=1.0, v=0.0)
    assert re.state == TRACKING and 'reinit' in [e[1] for e in re.events]
    assert kf.x[0] == pytest.approx(0.08, abs=0.005)


def test_dark_frames_neutral_for_reacquire():
    """Anh toi: chi 1/3 khung thay line, c thap -> van tai bat duoc (khung trong khong xoa bo dem)."""
    kf = LineKF(FCFG)
    re = Reacquisition(kf, FCFG)
    _feed(re, kf, [[0.0, 0.0]] * 30, [0.9] * 30)
    _feed(re, kf, [None] * 10, [0.1] * 10, t0=1.0)
    zs = [[0.0, 0.0] if k % 3 == 0 else None for k in range(60)]
    _feed(re, kf, zs, [0.25] * 60, t0=2.0)
    assert re.state == TRACKING


# ---------------------------------------------------------------- so sanh M1 / M2a / M3 (mo phong)
def _run(meth, cond, seeds=4, v=0.2):
    return SF.summarize([SF.run_once(meth, cond, s, v, fcfg=FCFG) for s in range(seeds)])[0]


def test_route_geometry():
    r = SF.build_route()
    assert r[-1, 3] == pytest.approx(3 + 2 * 0.8 * math.radians(60), abs=0.02)


def test_normal_all_methods_complete_similarly():
    res = {m: _run(m, 'NORMAL') for m in ('M1', 'M2', 'M3')}
    assert all(r['completed_%'] == 100 for r in res.values())
    assert res['M3']['rms_mm'] < res['M1']['rms_mm'] * 1.3          # khong kem baseline khi dieu kien tot
    assert res['M3']['smooth'] < res['M1']['smooth']               # lenh muot hon


@pytest.mark.parametrize('cond', ['GAP20', 'DARK', 'GLARE'])
def test_degraded_m3_completes_where_m1_fails(cond):
    m1, m3 = _run('M1', cond), _run('M3', cond)
    assert m1['completed_%'] == 0 and m3['completed_%'] == 100
    assert m3['pct_lt30'] > 90


def test_m3_ignores_fake_stripes_m2_does_not():
    m2, m3 = _run('M2', 'GLARE', 6), _run('M3', 'GLARE', 6)
    assert m2['fake_used'] > 0 and m3['fake_used'] == 0
    assert m3['max_mm'] < m2['max_mm']
