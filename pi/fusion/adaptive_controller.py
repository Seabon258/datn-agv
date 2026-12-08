"""Bo dieu khien bam line thich nghi + trong tai an toan (docs/feature_fusion_experiments.md §2.3).

Dau vao: uoc luong Kalman (d, psi, sigma_d) thay cho do lech camera tho; do tin cay camera c.

Lai (phan hoi trang thai, he so theo toc do - gain scheduling):
    Mo hinh tuyen tinh hoa quanh line thang:  d_dot = v * psi,  psi_dot = wz
    Luat:  wz = -(k_d * d + k_psi * psi + k_i * integral(d) dt)
    Chon   k_d = wn^2 / max(v, v_floor),   k_psi = 2 * zeta * wn
    -> vong kin  s^2 + 2 zeta wn s + wn^2 = 0  (dap ung nhu nhau o moi toc do; mac dinh wn = 2 rad/s, zeta = 0.8)
    Viet lai: wz = -k_psi * (psi - psi_ref),  psi_ref = -(k_d * d + k_i * I) / k_psi   (goc tiep can line mong muon)
    Gioi han goc tiep can: |psi_ref| <= psi_ref_max (mac dinh 10 do). Lech nho: giong het luat tren; lech lon (vd luc xuat
    phat lech 4 cm, v nho -> k_d lon): xe chi cheo toi da 10 do so voi line -> line khong ra khoi vung nhin hep cua camera
    (chuyen 135: khong gioi han -> xoay 0.6 rad/s, cheo 20-40 do, mat line sau 1.5 s).
    Gioi han: |wz| <= wz_max, |dwz/dt| <= wz_rate (muot lenh, khong giat khi tai bat line).

Toc do thich nghi:
    v_ref = v_max * g(c) * h(sigma_d) * a(psi)
      g(c)     = g_min + (1 - g_min) * clip((c - c_lo) / (c_hi - c_lo), 0, 1)      tin camera it -> cham
      h(sigma) = clip((sigma_stop - sigma) / (sigma_stop - sigma_ok), 0, 1)        bat dinh ngang lon -> cham
      a(psi)   = 1 - (1 - slow_ratio) * clip(|psi| / psi_full, 0, 1)              lech huong nhieu -> cham
    sigma_d > sigma_stop -> LOST: v = 0, wz = 0.
    Tang / giam toc gioi han accel (m/s^2).

Trong tai an toan (KHONG tron vao trung binh; luon thang, ap dung SAU cung):
    LiDAR STOP                          -> v = 0, wz = 0
    LiDAR SLOW                          -> v = min(v, v_slow)
    du lieu cam bien cu (odometry / camera qua stale_s; LiDAR qua lidar_stale_s) -> v = 0, wz = 0
    Lenh dung cua trong tai bo qua gioi han giam toc (dung NGAY).
"""
import math

DEFAULTS = {
    'v_max': 0.25,            # m/s (= follow.speed 4000 xung/s)
    'v_slow': 0.10,           # m/s khi LiDAR bao SLOW
    'v_floor': 0.05,          # m/s: chan duoi khi tinh k_d (tranh chia 0 luc dung)
    'wn': 2.0,                # rad/s
    'zeta': 0.8,
    'k_i': 0.0,               # 1/(m s^2) - tich phan do lech (mac dinh tat)
    'i_max': 0.05,            # m*s
    'wz_max': 0.6,            # rad/s (~ max_wz 2600 xung/s)
    'psi_ref_max_deg': 10.0,  # goc tiep can line toi da (do); <= 0: khong gioi han (luat goc)
    'wz_rate': 3.0,           # rad/s^2
    'accel': 0.4,             # m/s^2 (~ accel_up 2500 xung/s^2 = 0.16 m/s^2 theo banh; de du cho mo phong)
    'g_min': 0.3,
    'c_lo': 0.2,
    'c_hi': 0.7,
    'sigma_ok_m': 0.01,
    'sigma_stop_m': 0.05,
    'slow_ratio': 0.4,
    'psi_full_deg': 30.0,
    'stale_s': 0.3,
    'lidar_stale_s': 0.5,
}


def _clip(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


class AdaptiveController:
    def __init__(self, cfg=None):
        self.p = dict(DEFAULTS)
        self.p.update(cfg or {})
        self.v = 0.0
        self.wz = 0.0
        self.i_d = 0.0

    def reset(self):
        self.v = self.wz = self.i_d = 0.0

    def speed_factors(self, c, sigma_d, psi):
        p = self.p
        g = p['g_min'] + (1 - p['g_min']) * _clip((c - p['c_lo']) / (p['c_hi'] - p['c_lo']), 0.0, 1.0)
        h = _clip((p['sigma_stop_m'] - sigma_d) / (p['sigma_stop_m'] - p['sigma_ok_m']), 0.0, 1.0)
        a = 1 - (1 - p['slow_ratio']) * _clip(abs(math.degrees(psi)) / p['psi_full_deg'], 0.0, 1.0)
        return g, h, a

    def track(self, d, psi, sigma_d, c, dt):
        """Lenh bam line (CHUA qua trong tai an toan) -> (v, wz, info)."""
        p = self.p
        if sigma_d > p['sigma_stop_m']:
            v_ref, wz_ref, lost = 0.0, 0.0, True
            self.i_d = 0.0
        else:
            lost = False
            g, h, a = self.speed_factors(c, sigma_d, psi)
            v_ref = p['v_max'] * g * h * a
            self.i_d = _clip(self.i_d + d * dt, -p['i_max'], p['i_max'])
            k_d = p['wn'] ** 2 / max(self.v, p['v_floor'])
            k_psi = 2 * p['zeta'] * p['wn']
            psi_ref = -(k_d * d + p['k_i'] * self.i_d) / k_psi
            if p['psi_ref_max_deg'] > 0:
                lim = math.radians(p['psi_ref_max_deg'])
                psi_ref = _clip(psi_ref, -lim, lim)
            wz_ref = _clip(-k_psi * (psi - psi_ref), -p['wz_max'], p['wz_max'])
        # gioi han tang/giam toc + toc do thay doi wz (muot)
        dv = p['accel'] * dt
        self.v = _clip(v_ref, self.v - dv, self.v + dv)
        dw = p['wz_rate'] * dt
        self.wz = _clip(wz_ref, self.wz - dw, self.wz + dw)
        return self.v, self.wz, {'lost': lost, 'v_ref': v_ref, 'wz_ref': wz_ref}

    def arbitrate(self, v, wz, lidar=None, lidar_age=0.0, odo_age=0.0, cam_age=0.0):
        """Trong tai an toan. lidar: None | 'SLOW' | 'STOP'. -> (v, wz, ly_do hoac None). Luon goi SAU track()."""
        p = self.p
        reason = None
        if lidar == 'STOP':
            reason = 'lidar_stop'
        elif lidar_age > p['lidar_stale_s']:
            reason = 'lidar_stale'
        elif odo_age > p['stale_s']:
            reason = 'odo_stale'
        elif cam_age > p['stale_s']:
            reason = 'cam_stale'
        if reason:
            self.v = self.wz = 0.0                  # dung NGAY, bo qua gioi han giam toc
            return 0.0, 0.0, reason
        if lidar == 'SLOW' and v > p['v_slow']:
            self.v = v = p['v_slow']
            reason = 'lidar_slow'
        return v, wz, reason
