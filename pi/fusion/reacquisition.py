"""Quan ly tin / khong tin camera va TAI BAT line co kiem chung (docs/feature_fusion_experiments.md §2.4).

Trang thai:
    TRACKING  : dang tin camera. Moi phep do co c >= c_use di vao Kalman voi R = R0 / c (c thap -> tin it, KHONG bo)
                va phai qua cong Mahalanobis.
    DEGRADED  : khong co phep do dung duoc trong degrade_frames khung lien tiep, hoac bi loai drop_rejects khung lien
                tiep -> KHONG dua phep do vao Kalman, xe di theo du doan odometry/IMU (sigma_d tang dan -> bo dieu khien
                tu cham lai, qua sigma_stop thi dung tai cho cho tai bat).
    (LOST la quyet dinh cua bo dieu khien khi sigma_d > sigma_stop; o day chi ghi su kien.)

Tai bat (DEGRADED -> TRACKING): diem n_good >= reacq_frames, voi moi khung lien tiep co phep do NAM TRONG CONG
(NIS(z) <= gate_chi2):  n_good += 1 neu c >= c_reacq,  += 0.5 neu c_use <= c < c_reacq;  phep do NGOAI cong -> n_good = 0;
khung khong co phep do: trung lap (khong cong, khong xoa - anh toi chi thay line o 1 phan khung).
    -> dat lai P[d, psi] = max(P, P_reacq) (khong qua tu tin ngay), cap nhat Kalman, ghi su kien + thoi gian tai bat.
Khoi tao lai (reinit): reinit_frames khung lien tiep co c >= c_reacq, cac phep do NHAT QUAN VOI NHAU (lech giua 2 khung
< reinit_jump_m) nhung NGOAI cong du doan (uoc luong da troi xa trong luc mu) -> Kalman reset ve phep do (giu kappa).
reinit_frames lon (1.5 s) -> vet gia nam yen ngan (bong, vet ban) khong du de keo xe theo.
Bo dieu khien gioi han toc do thay doi wz -> lenh khong nhay khi tai bat.
"""
import numpy as np

DEFAULTS = {
    'c_use': 0.10,
    'c_reacq': 0.6,
    'reacq_frames': 5,
    'degrade_frames': 5,
    'drop_rejects': 3,
    'reinit_frames': 45,
    'reinit_jump_m': 0.01,
    'P_reacq': [0.0001, 0.003],     # (1 cm)^2, (3 do)^2
}

TRACKING, DEGRADED = 'TRACKING', 'DEGRADED'


class Reacquisition:
    def __init__(self, kf, cfg=None):
        self.kf = kf
        self.p = dict(DEFAULTS)
        self.p.update(cfg or {})
        self.state = TRACKING
        self.n_good = 0             # so khung tot lien tiep TRONG cong (de tai bat)
        self.n_out = 0              # so khung tot lien tiep NGOAI cong nhung nhat quan (de reinit)
        self.n_rej = 0
        self.n_miss = 0
        self.prev_z = None
        self.t_degraded = None
        self.events = []            # (t, kind, detail)

    def _ev(self, t, kind, detail=''):
        self.events.append((t, kind, detail))

    def step(self, t, z, c):
        """z: phep do [d, psi] hoac None (khong thay line). c: do tin cay. -> dict (used, state)."""
        kf, p = self.kf, self.p
        if not kf.initialized:
            if z is not None and c >= p['c_reacq']:
                kf.update(z, c)
                self._ev(t, 'init')
                return {'used': True, 'state': self.state}
            return {'used': False, 'state': self.state}
        if self.state == TRACKING:
            ok = False
            if z is not None and c >= p['c_use']:
                ok = kf.update(z, c)
                self.n_rej = 0 if ok else self.n_rej + 1
            self.n_miss = 0 if ok else self.n_miss + 1
            if self.n_rej >= p['drop_rejects']:
                self._to_degraded(t, 'loai %d khung lien tiep' % self.n_rej)
            elif self.n_miss >= p['degrade_frames']:
                self._to_degraded(t, '%d khung khong co phep do dung duoc' % self.n_miss)
            return {'used': ok, 'state': self.state}
        # ----- DEGRADED -----
        if z is None or c < p['c_use']:
            return {'used': False, 'state': self.state}      # khung trong: TRUNG LAP (anh toi chi thay line 1 phan khung)
        z = np.asarray(z, float)
        consistent = self.prev_z is not None and abs(z[0] - self.prev_z[0]) < p['reinit_jump_m']
        self.prev_z = z
        if kf.nis(z, c) <= kf.p['gate_chi2']:
            self.n_good += 1.0 if c >= p['c_reacq'] else 0.5
            self.n_out = 0
        elif c >= p['c_reacq']:
            self.n_good = 0
            self.n_out = self.n_out + 1 if consistent else 1
        else:
            self.n_good = self.n_out = 0
        if self.n_good >= p['reacq_frames']:
            kf.P[:2, :2] = np.maximum(kf.P[:2, :2], np.diag(p['P_reacq']))
            kf.update(z, c, gate=False)
            self._to_tracking(t, 'reacquired')
            return {'used': True, 'state': self.state}
        if self.n_out >= p['reinit_frames']:
            kf.reset(z, p['P_reacq'], keep_kappa=True)
            self._to_tracking(t, 'reinit')
            return {'used': True, 'state': self.state}
        return {'used': False, 'state': self.state}

    def _to_degraded(self, t, why):
        self.state = DEGRADED
        self.t_degraded = t
        self.n_good = self.n_out = self.n_rej = self.n_miss = 0
        self.prev_z = None
        self._ev(t, 'degraded', why)

    def _to_tracking(self, t, kind):
        dt = t - self.t_degraded if self.t_degraded is not None else 0.0
        self.state = TRACKING
        self.n_good = self.n_out = self.n_rej = self.n_miss = 0
        self._ev(t, kind, '%.2f' % dt)
