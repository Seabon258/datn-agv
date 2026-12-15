#!/usr/bin/env python3
"""Mo phong VONG KIN don gian de so sanh M1 / M2a / M3 khi cam bien suy giam (P3, chay offline, KHONG phai so lieu xe).

    python3 -m fusion.sim_fusion                       # bang tong hop moi dieu kien x phuong phap x 10 seed
    python3 -m fusion.sim_fusion --cond GAP20 --seeds 20 --speed 0.15 --csv out.csv

Mo hinh:
  * Tuyen: thang 1 m -> cung trai R 0.8 m 60 do -> thang 1 m -> cung phai R 0.8 m 60 do -> thang 1 m (~4.7 m).
    (goc 90 do do che do TURN cua line_follow xu ly, khong thuoc bam line -> khong mo phong o day)
  * Xe: dong hoc phang (x, y, theta), lenh (v, wz) qua do tre 1 chu ky; banh truot: van toc that = lenh * (1 + e_v),
    gyro lech bias b_g; odometry bao lenh (khong biet truot) + nhieu.
  * Camera 30 Hz: do [d, psi] that + nhieu; do tin cay c va xac suat thay line theo DIEU KIEN cua doan duong;
    doan suy giam co the sinh vet GIA (phep do sai, c cao) - kiem tra tai bat nham.
  * Vung suy giam: tu s = deg_start toi deg_start + deg_len (m) tren tuyen.
Chi so (moi lan chay): rms / max sai so ngang THAT (mm), % thoi gian |d| < 30 mm, hoan thanh tuyen?, so lan dung LOST,
thoi gian hoan thanh, do muot sum|dwz|, so phep do GIA duoc dung, thoi gian tai bat (tu het vung suy giam).
"""
import argparse
import csv
import math
import sys
import time

import numpy as np

from .methods import make_method

# dieu kien: c (trung binh, do lech), p_found, nhieu do (m, rad), p_fake (xac suat khung co vet gia), vy_slip (m/s)
CONDITIONS = {
    'NORMAL':  dict(c=(0.90, 0.05), p_found=1.0, sd=(0.003, 0.026), p_fake=0.0, vy_slip=0.0),
    'DARK':    dict(c=(0.12, 0.05), p_found=0.3, sd=(0.020, 0.15), p_fake=0.0, vy_slip=0.0),
    'GLARE':   dict(c=(0.35, 0.10), p_found=0.8, sd=(0.006, 0.05), p_fake=0.25, vy_slip=0.0),
    'COVER30': dict(c=(0.50, 0.08), p_found=0.75, sd=(0.006, 0.05), p_fake=0.0, vy_slip=0.0),
    'GAP5':    dict(gap=0.05),
    'GAP10':   dict(gap=0.10),
    'GAP20':   dict(gap=0.20),
    'LENS':    dict(c=(0.50, 0.08), p_found=0.9, sd=(0.010, 0.08), p_fake=0.05, vy_slip=0.0),
    'STRAFE':  dict(c=(0.90, 0.05), p_found=1.0, sd=(0.003, 0.026), p_fake=0.0, vy_slip=0.03),
}
GAP_C = (0.12, 0.04)
FAKE_OFFSET = (0.06, 0.12)     # vet gia (bong / vet ban) lech ngang 6-12 cm, c cao
FAKE_C = (0.70, 0.05)
FAKE_FRAMES = (5, 20)          # vet gia KEO DAI 5-20 khung (bong / vet ban nam yen tren san), lech co dinh


def build_route(ds=0.005):
    """-> mang (N, 4): x, y, heading, s."""
    pts = [(0.0, 0.0, 0.0)]

    def straight(L):
        x, y, h = pts[-1]
        for i in range(1, int(L / ds) + 1):
            pts.append((x + math.cos(h) * i * ds, y + math.sin(h) * i * ds, h))

    def arc(R, ang):
        x, y, h = pts[-1]
        sgn = 1 if ang > 0 else -1
        cx, cy = x - sgn * R * math.sin(h), y + sgn * R * math.cos(h)
        n = int(abs(ang) * R / ds)
        for i in range(1, n + 1):
            hh = h + sgn * i * ds / R
            pts.append((cx + sgn * R * math.sin(hh), cy - sgn * R * math.cos(hh), hh))
    straight(1.0)
    arc(0.8, math.radians(60))
    straight(1.0)
    arc(0.8, -math.radians(60))
    straight(1.0)
    a = np.array(pts)
    s = np.r_[0, np.cumsum(np.hypot(np.diff(a[:, 0]), np.diff(a[:, 1])))]
    return np.c_[a, s]


class Truth:
    def __init__(self, route):
        self.r = route
        self.i = 0

    def rel(self, x, y, th):
        """-> (d trai+, psi, s) cua xe so voi line (tim diem gan nhat quanh chi so truoc)."""
        lo, hi = max(0, self.i - 40), min(len(self.r), self.i + 200)
        seg = self.r[lo:hi]
        k = int(np.argmin((seg[:, 0] - x) ** 2 + (seg[:, 1] - y) ** 2)) + lo
        self.i = k
        lx, ly, lh, s = self.r[k]
        d = -math.sin(lh) * (x - lx) + math.cos(lh) * (y - ly)
        psi = (th - lh + math.pi) % (2 * math.pi) - math.pi
        return d, psi, s


def run_once(method, cond='NORMAL', seed=0, v_max=0.25, deg_start=1.6, deg_len=None, fcfg=None, t_max=60.0,
             trace=False):
    rng = np.random.default_rng(seed)
    cfg = dict(fcfg or {})
    cfg['v_max'] = v_max
    m = make_method(method, cfg)
    route = build_route()
    truth = Truth(route)
    s_end = route[-1, 3] - 0.05
    cd = CONDITIONS[cond]
    gap = cd.get('gap')
    if deg_len is None:
        deg_len = gap if gap else 0.6
    nominal = CONDITIONS['NORMAL']
    # xe bat dau lech 1 cm, 2 do
    x, y, th = 0.0, 0.01, math.radians(2)
    e_v = rng.normal(0, 0.03)                 # sai so ti le banh (truot / ban kinh banh)
    b_g = rng.normal(0, math.radians(0.5))    # bias gyro rad/s
    dt = 1 / 30.0
    v_cmd = wz_cmd = 0.0
    t = 0.0
    errs, wzs, rows = [], [], []
    n_fake_used, n_lost, t_lost = 0, 0, 0.0
    n_fake, n_true, n_true_rej, step_s = 0, 0, 0, []
    deg_end_t, first_ok_after = None, None
    was_lost = False
    fake_left, fake_off = 0, 0.0
    while t < t_max:
        d, psi, s = truth.rel(x, y, th)
        in_deg = deg_start <= s < deg_start + deg_len
        if not in_deg and s >= deg_start + deg_len and deg_end_t is None:
            deg_end_t = t
        p = cd if in_deg and not gap else nominal
        # ----- camera -----
        fake = False
        if in_deg and gap:
            c = float(np.clip(rng.normal(*GAP_C), 0, 1))
            z = None
        else:
            c = float(np.clip(rng.normal(*p['c']), 0, 1))
            z = None
            if in_deg and fake_left == 0 and rng.random() < p['p_fake'] / np.mean(FAKE_FRAMES):
                fake_left = int(rng.integers(*FAKE_FRAMES))
                fake_off = rng.uniform(*FAKE_OFFSET) * rng.choice([-1, 1])
            if fake_left > 0:
                fake_left -= 1
                z = [d + fake_off + rng.normal(0, 0.003), psi + rng.normal(0, 0.03)]
                c = float(np.clip(rng.normal(*FAKE_C), 0, 1))
                fake = True
            elif rng.random() < p['p_found'] and abs(d) < 0.15:
                z = [d + rng.normal(0, p['sd'][0]), psi + rng.normal(0, p['sd'][1])]
        # ----- odometry (lenh da gui, nhieu nho) -----
        odo = (v_cmd + rng.normal(0, 0.003), rng.normal(0, 0.002), wz_cmd + b_g + rng.normal(0, 0.01))
        t0 = time.perf_counter()
        v_new, wz_new, info = m.step(t, dt, odo, z, c)
        step_s.append(time.perf_counter() - t0)
        used = info.get('used') if method == 'M3' else (z is not None and not info.get('lost'))
        if fake:
            n_fake += 1
            n_fake_used += int(bool(used))
        elif z is not None:
            n_true += 1
            n_true_rej += int(not used)
        if info.get('lost') and not was_lost:
            n_lost += 1
        if info.get('lost'):
            t_lost += dt
        was_lost = bool(info.get('lost'))
        if deg_end_t is not None and first_ok_after is None and z is not None and not fake and \
                (method != 'M3' or info.get('state') == 'TRACKING'):
            first_ok_after = t - deg_end_t
        # ----- dong hoc that (lenh chu ky truoc, do tre 1 chu ky) -----
        vy_true = p.get('vy_slip', 0.0) if in_deg else 0.0
        vt = v_cmd * (1 + e_v)
        x += (vt * math.cos(th) - vy_true * math.sin(th)) * dt
        y += (vt * math.sin(th) + vy_true * math.cos(th)) * dt
        th += wz_cmd * dt
        if v_cmd > 0.01:
            errs.append(abs(d))
        wzs.append(wz_cmd)
        if trace:
            rows.append({'t': round(t, 3), 's': round(s, 3), 'd_true_mm': round(d * 1000, 2), 'psi_true_deg': round(math.degrees(psi), 2),
                         'z_d_mm': '' if z is None else round(z[0] * 1000, 2), 'c': round(c, 3), 'fake': int(fake),
                         'd_est_mm': '' if info.get('d') is None else round(info['d'] * 1000, 2),
                         'sd_mm': round(info.get('sigma_d', 0) * 1000, 2), 'v': round(info['v'], 3), 'wz': round(info['wz'], 3),
                         'lost': int(bool(info.get('lost'))), 'state': info.get('state', ''), 'in_deg': int(in_deg)})
        v_cmd, wz_cmd = v_new, wz_new
        t += dt
        if s >= s_end:
            break
        if method != 'M3' and info.get('lost'):
            break                                  # M1 / M2a: mat line = dung han (that bai)
        if abs(d) > 0.25:
            break                                  # ra khoi line qua xa -> coi nhu that bai
    e = np.array(errs) if errs else np.array([np.nan])
    res = {'method': method, 'cond': cond, 'seed': seed, 'v_max': v_max,
           'completed': int(truth.rel(x, y, th)[2] >= s_end and abs(d) <= 0.25),
           't_s': round(t, 2), 'rms_mm': round(float(np.sqrt(np.nanmean(e ** 2))) * 1000, 2),
           'max_mm': round(float(np.nanmax(e)) * 1000, 2), 'pct_lt30': round(100 * float(np.mean(e < 0.03)), 1),
           'n_lost': n_lost, 't_lost_s': round(t_lost, 2),
           'smooth': round(float(np.sum(np.abs(np.diff(wzs)))) if len(wzs) > 1 else 0.0, 3),
           'fake_used': n_fake_used, 'fake_frames': n_fake, 'fake_rejected': n_fake - n_fake_used,
           'true_frames': n_true, 'true_rejected': n_true_rej,
           'step_us': round(1e6 * float(np.mean(step_s)), 1) if step_s else '',
           'reacq_s': '' if first_ok_after is None else round(first_ok_after, 3)}
    return (res, rows) if trace else res


def summarize(results):
    """Nhom theo (cond, method) -> trung binh."""
    out = {}
    for r in results:
        out.setdefault((r['cond'], r['method']), []).append(r)
    rows = []
    for (cond, meth), L in sorted(out.items()):
        def mean(k):
            v = [float(x[k]) for x in L if x[k] not in ('', None)]
            return round(float(np.mean(v)), 2) if v else ''
        rows.append({'cond': cond, 'method': meth, 'n': len(L), 'completed_%': round(100 * np.mean([x['completed'] for x in L]), 0),
                     'rms_mm': mean('rms_mm'), 'max_mm': mean('max_mm'), 'pct_lt30': mean('pct_lt30'),
                     'n_lost': mean('n_lost'), 'fake_used': mean('fake_used'), 'reacq_s': mean('reacq_s'),
                     't_s': mean('t_s'), 'smooth': mean('smooth')})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cond', action='append', choices=sorted(CONDITIONS))
    ap.add_argument('--method', action='append', choices=['M1', 'M2', 'M3'])
    ap.add_argument('--seeds', type=int, default=10)
    ap.add_argument('--speed', type=float, default=0.25)
    ap.add_argument('--config', default=None, help='config.yaml (lay muc fusion:)')
    ap.add_argument('--csv', default=None, help='ghi tung lan chay ra CSV')
    a = ap.parse_args(argv)
    fcfg = {}
    if a.config:
        import yaml
        fcfg = (yaml.safe_load(open(a.config)) or {}).get('fusion', {}) or {}
    res = [run_once(mm, c, s, a.speed, fcfg=fcfg) for c in (a.cond or list(CONDITIONS))
           for mm in (a.method or ['M1', 'M2', 'M3']) for s in range(a.seeds)]
    if a.csv:
        with open(a.csv, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
            w.writeheader()
            w.writerows(res)
    rows = summarize(res)
    keys = list(rows[0].keys())
    print('MO PHONG (khong phai so lieu xe) - v_max %.2f m/s, %d seed' % (a.speed, a.seeds))
    print(' '.join('%-9s' % k for k in keys))
    for r in rows:
        print(' '.join('%-9s' % r[k] for k in keys))
    return rows


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
