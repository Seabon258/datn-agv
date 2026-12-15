"""Ba phuong phap bam line CUNG giao dien de so sanh cong bang (docs/feature_fusion_experiments.md §2.5).

    m = make_method('M3', fcfg)
    v, wz, info = m.step(t, dt, odo=(vx, vy, wz), z=[d, psi] | None, c=..., lidar=None|'SLOW'|'STOP', ages={...})

Cung bo dieu khien (AdaptiveController: cung he so, cung v_max), cung trong tai an toan; chi khac NGUON uoc luong:
    M1  Baseline : PID tren do lech camera THO; mat line -> dung (LOST). Khong dung c.
    M2a Luat (xap xi cho mo phong) : camera tho khi thay line (khong dung c, khong cong kiem chung);
                  mat line -> di theo DU DOAN odometry tu lan thay cuoi (bo nho duong) toi da m2_blind_m roi dung.
                  M2 THAT tren xe la may trang thai trong line_follow.py (MEMORY / LOOK / REJOIN ...) - chi so sanh
                  bang lan chay that; M2a chi dung trong mo phong / test.
    M3  Fusion thich nghi : camera_confidence c -> Kalman (R = R0/c, gating) -> Reacquisition -> v = f(c, sigma_d).
                  sigma_d > sigma_stop -> dung tai cho (LOST) nhung KHONG bo cuoc: tai bat duoc line thi chay tiep.
                  Mat camera ma con BO NHO DUONG phia truoc (line da thay, chieu theo odometry): z_mem vao Kalman voi c_mem.
Don vi SI: m, rad, m/s, rad/s.
"""
import numpy as np

from .adaptive_controller import AdaptiveController
from .line_kf import LineKF
from .reacquisition import TRACKING, Reacquisition


class _Base:
    name = '?'

    def __init__(self, cfg=None):
        self.cfg = dict(cfg or {})
        self.ctl = AdaptiveController(self.cfg)
        self.lost = False
        self.events = []

    def _finish(self, t, v, wz, lidar, ages, info):
        v, wz, why = self.ctl.arbitrate(v, wz, lidar, **(ages or {}))
        info['safety'] = why
        info['v'], info['wz'] = v, wz
        return v, wz, info


class M1(_Base):
    name = 'M1'

    def step(self, t, dt, odo, z, c, lidar=None, ages=None):
        if self.lost or z is None:
            if not self.lost:
                self.events.append((t, 'lost', 'M1 mat line'))
            self.lost = True
            self.ctl.v = self.ctl.wz = 0.0
            return self._finish(t, 0.0, 0.0, lidar, ages, {'lost': True, 'd': None, 'psi': None})
        v, wz, i = self.ctl.track(z[0], z[1], 0.0, 1.0, dt)
        return self._finish(t, v, wz, lidar, ages, {'lost': False, 'd': z[0], 'psi': z[1]})


class M2a(_Base):
    name = 'M2'

    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.kf = LineKF(self.cfg)            # chi dung phan DU DOAN (dead reckoning) khi mat line
        self.blind_m = float(self.cfg.get('m2_blind_m', 0.30))
        self.blind = 0.0

    def step(self, t, dt, odo, z, c, lidar=None, ages=None):
        self.kf.predict(*odo, dt)
        if self.lost:
            return self._finish(t, 0.0, 0.0, lidar, ages, {'lost': True, 'd': None, 'psi': None})
        if z is not None:
            self.kf.reset(z, [1e-6, 1e-6])    # tin tuyet doi anh moi nhat
            self.blind = 0.0
        elif not self.kf.initialized:
            return self._finish(t, 0.0, 0.0, lidar, ages, {'lost': False, 'd': None, 'psi': None})
        else:
            self.blind += abs(odo[0]) * dt
            if self.blind > self.blind_m:
                self.lost = True
                self.events.append((t, 'lost', 'M2 het bo nho %.2f m' % self.blind))
                self.ctl.v = self.ctl.wz = 0.0
                return self._finish(t, 0.0, 0.0, lidar, ages, {'lost': True, 'd': None, 'psi': None})
        d, psi = self.kf.x[:2]
        v, wz, i = self.ctl.track(d, psi, 0.0, 1.0, dt)
        return self._finish(t, v, wz, lidar, ages, {'lost': False, 'd': d, 'psi': psi, 'blind': z is None})


class M3(_Base):
    name = 'M3'

    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.kf = LineKF(self.cfg)
        self.re = Reacquisition(self.kf, self.cfg)
        self.events = self.re.events

    def step(self, t, dt, odo, z, c, lidar=None, ages=None, z_mem=None, c_mem=0.3):
        """z_mem: phep do tu BO NHO DUONG (line da thay truoc do, chieu theo odometry) - chi dung khi camera khong cho
        phep do dung duoc; vao Kalman voi do tin cay c_mem (qua cong), KHONG tinh la tai bat camera."""
        if not self.cfg.get('use_confidence', True):
            c = 1.0                       # ablation A1: bo qua do tin cay camera (mac dinh: dung)
        if self.kf.initialized:
            self.kf.predict(*odo, dt)
        r = self.re.step(t, z, c)
        mem_used = False
        if not r['used'] and z_mem is not None and self.kf.initialized:
            mem_used = self.kf.update(z_mem, c_mem)
        if not self.kf.initialized:
            return self._finish(t, 0.0, 0.0, lidar, ages, {'lost': False, 'd': None, 'psi': None, 'used': False})
        d, psi = self.kf.x[:2]
        # toc do theo do tin cay NGUON dang dung: camera (TRACKING) / bo nho (c_mem) / chi du doan (0 -> g_min)
        c_eff = c if (r['state'] == TRACKING and r['used']) else (c_mem if mem_used else (c if r['state'] == TRACKING else 0.0))
        v, wz, i = self.ctl.track(d, psi, self.kf.sigma_d, c_eff, dt)
        # LOST (sigma_d > sigma_stop): dung tai cho; KHONG chot - tai bat duoc (sigma_d nho lai) thi tu chay tiep
        if i['lost'] and not self.lost:
            self.events.append((t, 'lost', 'M3 sigma_d %.1f mm' % (self.kf.sigma_d * 1000)))
        elif self.lost and not i['lost']:
            self.events.append((t, 'resume', ''))
        self.lost = i['lost']
        info = {'lost': i['lost'], 'd': d, 'psi': psi, 'used': r['used'], 'mem_used': mem_used, 'state': r['state'],
                'sigma_d': self.kf.sigma_d}
        info.update(self.kf.log())
        return self._finish(t, v, wz, lidar, ages, info)


def make_method(name, cfg=None):
    return {'M1': M1, 'M2': M2a, 'M2a': M2a, 'M3': M3}[name](cfg)
