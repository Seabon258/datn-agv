"""Gan fusion vao xe (P4): doi don vi + lay van toc tu odometry + ghi log. Dung trong line_follow.py, che do FOLLOW.

    fus = OnboardFusion(cfg, 'M3', gcal, mm_per_count, lxly_mm)
    out = fus.step(t_frame, r, frame, pose_mm_rad, fresh, lidar_zone, lidar_age, odo_age)
    out['vx'], out['wz']      lenh xung/s (cung don vi link.drive); out['lost']; out['log'] cot cho eval/recorder

Doi don vi (geometry trong config.yaml):
    1 xung banh = mm_per_count mm (pi * 80 / 3960 = 0.0635 mm)
    vx [xung/s] = v [m/s] * 1000 / mm_per_count
    wz [xung/s] = wz [rad/s] * lxly_mm / mm_per_count        (nguoc cong thuc dashboard: rad/s = wz * mm_per_count / lxly)
Van toc than xe cho buoc du doan: hieu 2 tu the odometry (x, y mm, th rad - memory_nav.Odometry, noi suy dung thoi diem
chup anh) doi ve KHUNG XE cua tu the truoc: vx toi, vy trai, wz nguoc chieu kim dong ho.
fresh=True (vua vao FOLLOW tu che do khac: xoay, can ngang, ne...) -> khoi tao lai Kalman (quan he xe-line da doi).
"""
import math

from .camera_confidence import CameraConfidence
from .line_kf import LineKF
from .methods import make_method


class OnboardFusion:
    def __init__(self, cfg, method, gcal, mm_per_count, lxly_mm):
        self.fcfg = dict(cfg.get('fusion', {}) or {})
        self.method = method
        self.mpc = float(mm_per_count)
        self.lxly = float(lxly_mm)
        self.cc = CameraConfidence(self.fcfg, cfg['line'], gcal)
        self.m = make_method(method, self.fcfg) if method == 'M3' else None
        self.prev = None              # (t, x, y, th)
        self.last_c = None
        self.n_lost = 0
        self._ev_i = 0

    # ----- do tin cay: tinh MOI khung (ca M1/M2 de ghi log so sanh) -----
    def confidence(self, frame, mask=None):
        self.last_c = self.cc.update(frame, mask)
        return self.last_c

    def reset(self):
        if self.m is not None:
            self.m = make_method(self.method, self.fcfg)
        self.prev = None
        self._ev_i = 0

    def body_vel(self, t, pose):
        """Tu the odometry (x mm, y mm, th rad) -> (vx, vy m/s, wz rad/s) trong khung xe, dt."""
        if pose is None or pose[0] is None:
            return (0.0, 0.0, 0.0), 0.0
        if self.prev is None or t <= self.prev[0]:
            self.prev = (t,) + tuple(pose)
            return (0.0, 0.0, 0.0), 0.0
        t0, x0, y0, th0 = self.prev
        dt = t - t0
        dx, dy = (pose[0] - x0) / 1000.0, (pose[1] - y0) / 1000.0
        c, s = math.cos(th0), math.sin(th0)
        dth = (pose[2] - th0 + math.pi) % (2 * math.pi) - math.pi
        self.prev = (t,) + tuple(pose)
        return ((c * dx + s * dy) / dt, (-s * dx + c * dy) / dt, dth / dt), dt

    @staticmethod
    def meas(r):
        if not r.get('found') or r.get('g_offset_mm') is None or r.get('g_angle') is None:
            return None
        return LineKF.meas_from_detector(r['g_offset_mm'], r['g_angle'])

    @staticmethod
    def mem_meas(mem, pose, margin_mm=50.0):
        """Phep do tu bo nho duong (memory_nav.LineMemory): [d, psi] cua xe so voi duong DA NHO tai tu the odometry.
        None neu chua co bo nho / xe da qua het doan da biet (khong ngoai suy)."""
        if mem is None or pose is None or pose[0] is None or len(mem.nodes) < 2:
            return None
        pr = mem.project(pose[0], pose[1])
        if pr is None or not (0.0 < pr[1] < mem.length() - margin_mm):
            return None
        _, _, tx, ty = mem.point_at(pr[1])
        psi = (pose[2] - math.atan2(ty, tx) + math.pi) % (2 * math.pi) - math.pi
        return [pr[2] / 1000.0, psi]

    def step(self, t, r, frame, pose, fresh=False, lidar_zone=None, lidar_age=0.0, odo_age=0.0, mask=None, z_mem=None):
        """M3: tra lenh. Goi MOI khung o che do FOLLOW."""
        if fresh:
            self.reset()
        c = self.last_c if self.last_c is not None else self.confidence(frame, mask)   # confidence() da goi o dau khung
        odo, dt = self.body_vel(t, pose)
        z = self.meas(r)
        if dt <= 0:
            dt = 1 / 30.0
        zone = lidar_zone if lidar_zone in ('STOP', 'SLOW') else None
        v, wz, info = self.m.step(t, dt, odo, z, c['c'], zone, {'lidar_age': lidar_age, 'odo_age': odo_age},
                                  z_mem=z_mem, c_mem=self.fcfg.get('c_mem', 0.3))
        if not self.m.kf.initialized:
            info['lost'] = True                    # chua khoi tao duoc (chua thay line tot) = chua dung duoc -> tinh nhu LOST
        if info.get('lost'):
            self.n_lost += 1
        else:
            self.n_lost = 0
        log = {k: round(float(c[k]), 4) for k in ('c', 'c_raw', 'c_bands', 'c_align', 'c_pixels', 'c_image')}
        log.update(self.m.kf.log())
        new_ev = self.m.events[self._ev_i:]
        self._ev_i = len(self.m.events)
        return {'vx': v * 1000.0 / self.mpc, 'wz': wz * self.lxly / self.mpc, 'lost': bool(info.get('lost')),
                'state': info.get('state'), 'safety': info.get('safety'), 'used': info.get('used'),
                'mem_used': info.get('mem_used', False),
                'events': new_ev, 'log': log, 'c': c['c']}

    def conf_log(self):
        """Cot log do tin cay (M1/M2, hoac khung ngoai FOLLOW) - sau confidence()."""
        c = self.last_c
        if c is None:
            return {}
        return {k: round(float(c[k]), 4) for k in ('c', 'c_raw', 'c_bands', 'c_align', 'c_pixels', 'c_image')}
