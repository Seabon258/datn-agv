"""Bo loc Kalman mo rong (EKF) uoc luong vi tri xe SO VOI LINE (docs/feature_fusion_experiments.md §2.2).

Quy uoc (don vi SI):
    x = [d, psi, kappa]
    d     : do lech ngang cua TAM XE so voi line (m), + = xe nam BEN TRAI line.
    psi   : goc huong xe so voi huong line (rad), + = xe quay sang TRAI (nguoc chieu kim dong ho) so voi line.
    kappa : do cong line tai cho xe (1/m), + = line cong TRAI. Khong do truc tiep: hoc tu chuoi psi do duoc
            (psi_dot = wz - kappa*vx) -> mat camera tren doan cong xe van tiep tuc cong theo.

Du doan (odometry banh mecanum + gyro, khung xe: vx toi, vy trai, wz nguoc chieu kim dong ho):
    d'     = d + (vx * sin(psi) + vy * cos(psi)) * dt
    psi'   = psi + (wz - kappa * vx) * dt
    kappa' = kappa                                   (buoc ngau nhien, phuong sai q_kappa)
    F      = [[1, (vx*cos(psi) - vy*sin(psi)) * dt, 0       ],
              [0, 1,                                -vx * dt],
              [0, 0,                                1       ]]
    Q      = diag(q_d * dt * s,  q_psi * dt * s,  q_kappa * |vx| * dt)
             s = 1 + (kf_Q_strafe_scale - 1) * |vy| / (|vx| + |vy|)   (di ngang: mecanum truot nhieu -> tin odometry it hon)
             q_kappa tinh theo QUANG DUONG (do cong thay doi theo vi tri tren line, xe dung yen thi khong doi)
    P'     = F P F^T + Q

Cap nhat tu camera (homography ground_calib da doi pixel -> mm tren san):
    z = [d_cam, psi_cam],  H = [[1, 0, 0], [0, 1, 0]]
    d_cam   = g_offset_mm / 1000 * cos(psi_cam)   (line nam ben PHAI anh <=> xe ben TRAI line)
    psi_cam = radians(g_angle_deg)
    R = diag(kf_R0) / max(c, c_min)^kf_R_exp         c = do tin cay camera (camera_confidence.py); kf_R_exp = 2
    y = z - H x,  S = H P H^T + R,  NIS = y^T S^-1 y
    Cong kiem chung (gating): NIS > gate_chi2 (chi^2 2 bac tu do; 9.21 = 99%) -> LOAI phep do
    K = P H^T S^-1,  x = x + K y,  P = (I - K H) P (I - K H)^T + K R K^T   (dang Joseph: P luon doi xung, xac dinh duong)
"""
import math

import numpy as np

DEFAULTS = {
    'kf_R0': [2.5e-5, 1.2e-3],      # phuong sai do camera khi c = 1: (5 mm)^2, (2 do)^2
    'kf_Q': [2.5e-5, 3.0e-4, 1.5],  # phuong sai qua trinh: (5 mm)^2/s, (1 do)^2/s, kappa (1.2 /m)^2 MOI MET
    'kf_Q_strafe_scale': 3.0,
    'kf_P0': [0.0025, 0.03, 0.5],   # khoi tao: (5 cm)^2, (10 do)^2, (0.7 /m)^2
    'kf_R_exp': 2.0,                # 2 (khong phai 1): mo phong P3 cho R0/c^2 khop nhieu camera luc toi hon (chuyen tren xe: kiem lai)
    'c_min': 0.05,
    'gate_chi2': 9.21,
}


class LineKF:
    def __init__(self, cfg=None):
        self.p = dict(DEFAULTS)
        self.p.update(cfg or {})
        self.x = np.zeros(3)
        self.P = np.diag(self.p['kf_P0']).astype(float)
        self.initialized = False
        self.last = {'nis': None, 'rejected': False, 'innov': None}

    # ---------- tien ich ----------
    @staticmethod
    def meas_from_detector(g_offset_mm, g_angle_deg):
        """Ket qua line_vision (g_offset_mm: line lech PHAI bao nhieu mm o tam xe, g_angle_deg) -> z = [d, psi]."""
        psi = math.radians(g_angle_deg)
        return np.array([g_offset_mm / 1000.0 * math.cos(psi), psi])

    @property
    def sigma_d(self):
        return math.sqrt(max(self.P[0, 0], 0.0))

    @property
    def sigma_psi(self):
        return math.sqrt(max(self.P[1, 1], 0.0))

    @property
    def kappa(self):
        return float(self.x[2])

    def reset(self, z=None, P=None, keep_kappa=False):
        """Khoi tao lai (bat dau chuyen / tai bat line sau khi uoc luong da troi xa). z = [d, psi]; P = [Pd, Ppsi(, Pk)]."""
        k = self.x[2] if keep_kappa else 0.0
        self.x = np.array([z[0], z[1], k], float) if z is not None else np.zeros(3)
        P = list(P if P is not None else self.p['kf_P0'][:2])
        if len(P) == 2:
            P.append(self.p['kf_P0'][2])
        self.P = np.diag(P).astype(float)
        self.initialized = z is not None

    # ---------- du doan ----------
    def predict(self, vx, vy, wz, dt):
        if dt <= 0:
            return
        d, psi, k = self.x
        s, c = math.sin(psi), math.cos(psi)
        self.x = np.array([d + (vx * s + vy * c) * dt,
                           _wrap(psi + (wz - k * vx) * dt), k])
        F = np.array([[1.0, (vx * c - vy * s) * dt, 0.0],
                      [0.0, 1.0, -vx * dt],
                      [0.0, 0.0, 1.0]])
        sc = 1.0 + (self.p['kf_Q_strafe_scale'] - 1.0) * abs(vy) / (abs(vx) + abs(vy) + 1e-9)
        q = self.p['kf_Q']
        Q = np.diag([q[0] * dt * sc, q[1] * dt * sc, q[2] * abs(vx) * dt])
        self.P = F @ self.P @ F.T + Q

    # ---------- cap nhat ----------
    def R(self, c):
        return np.diag(self.p['kf_R0']) / max(float(c), self.p['c_min']) ** self.p['kf_R_exp']

    def nis(self, z, c):
        """NIS cua phep do z (khong cap nhat). Dung de kiem tra 'phep do co nam trong cong' truoc khi tin."""
        y = np.asarray(z, float) - H @ self.x
        y[1] = _wrap(y[1])
        S = H @ self.P @ H.T + self.R(c)
        return float(y @ np.linalg.solve(S, y))

    def update(self, z, c, gate=True):
        """-> True neu nhan phep do. Chua khoi tao -> lay luon phep do lam trang thai."""
        z = np.asarray(z, float)
        if not self.initialized:
            self.x = np.array([z[0], z[1], 0.0])
            r = np.diag(self.R(c))
            self.P = np.diag([r[0], r[1], self.p['kf_P0'][2]])
            self.initialized = True
            self.last = {'nis': 0.0, 'rejected': False, 'innov': np.zeros(2)}
            return True
        y = z - H @ self.x
        y[1] = _wrap(y[1])
        R = self.R(c)
        S = H @ self.P @ H.T + R
        nis = float(y @ np.linalg.solve(S, y))
        if gate and nis > self.p['gate_chi2']:
            self.last = {'nis': nis, 'rejected': True, 'innov': y}
            return False
        K = self.P @ H.T @ np.linalg.inv(S)
        I_K = np.eye(3) - K @ H
        self.x = self.x + K @ y
        self.x[1] = _wrap(self.x[1])
        self.P = I_K @ self.P @ I_K.T + K @ R @ K.T
        self.last = {'nis': nis, 'rejected': False, 'innov': y}
        return True

    def log(self):
        """Cot log (eval/recorder.py FIELDS)."""
        return {'kf_d_mm': round(self.x[0] * 1000, 2), 'kf_psi_deg': round(math.degrees(self.x[1]), 3),
                'kf_sd_mm': round(self.sigma_d * 1000, 2), 'kf_spsi_deg': round(math.degrees(self.sigma_psi), 3),
                'kf_nis': '' if self.last['nis'] is None else round(self.last['nis'], 3),
                'kf_rejected': int(bool(self.last['rejected']))}


H = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi
