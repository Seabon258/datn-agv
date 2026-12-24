#!/usr/bin/env python3
"""MO PHONG chay line_follow.py KHONG CAN XE: camera gia (ve line tu ground_calib), LiDAR gia (raycast), STM32 gia
(dong hoc mecanum + giu huong). Dung de bat loi logic truoc khi cho xe that chay.

    python3 sim_world.py <thu_muc_chay> <kich_ban> [--max-s 120]
    kich ban: straight_bottle | curve_bottle | gap | corner_bottle | ...
              tjunc_pickup  (nga 3: thang = khu chu U PICKUP, trai = ZONE_A; co ma ArUco gia)
              tjunc_j1only  (chi ID 35 sat nga 3, khong ID 36: di ra doc J1 NGUOC chieu -> routes_reverse)
              tjunc_obst    (vat tren line sau J1: ne, dang ne gap ma bao truoc PICKUP -> huy ne, ve line, vao tram)
              tjunc_dark2   (mat line ngay sau ma bao truoc ID 11, truoc khi thay ID 1: di thang giu huong vao tram)
              tjunc_box     (line het duoi ma ID 1, thung carton chan truoc: xe phai DUNG CHO, khong ne / truot ngang)
              tjunc_lost    (nhu tjunc_frame, ma ID 1 chi thay khi con xa -> mat dau: van vao tram theo odometry)
              tjunc_dark    (nhu tjunc_frame + camera MAT LINE ngay truoc tram, nhu chuyen 81 that)
              tjunc_frame   (nhu tren nhung PICKUP la KHUNG DAT HANG: 4 chan, long 70 x 35 cm - xe chui vao, xoay, nang)
                            vd: python3 sim_world.py /tmp/s tjunc_pickup --cargo 1 --max-s 200
              tjunc_manual  (xe dung o khu thu cong, co NGUOI canh xe; --cargo-ok-after S: S giay sau "bam" Da dat hang xong,
                            nguoi lui ra 3 s sau do)  vd: ... tjunc_manual --wait-cargo --cargo 1 --cargo-ok-after 3
Thu muc chay: ban sao thu muc pi (DB, video, logs rieng).
"""
import math
import os
import sys
import threading
import time
import types

import numpy as np

STRAFE_SLIP = None                                            # --strafe-slip: he so truot ngang (None = 3 %)

HERE = os.path.dirname(os.path.abspath(__file__))


# Sa ban nga 3 (giong bai test): goc -> J1 (ID35) -> nga 3 (1500,0) -> thang: ID36, ID11, ID1 (khu chu U) | trai: ID15, ID5 (ZONE_A)
# Ma dan BEN PHAI line theo chieu xe chay toi, cach tam line 90 mm (6 cm toi mep + nua ma).
TJ = 1500                                    # tam nga 3 (x)
TJ_MARKERS = [(0, 0, 90), (35, TJ - 500, -90), (36, TJ + 400, 90), (11, TJ + 600, -90), (1, TJ + 900, -90),
              (15, TJ + 90, 900), (5, TJ + 90, 1200)]
TJ_LINES = [[(-700, 0), (TJ + 1250, 0)], [(TJ, 0), (TJ, 1500)]]   # doan goc keo dai sau HOME (ID 0 o x = 0)
TJ_WALLS = [(TJ + 600, 450, TJ + 1725, 450), (TJ + 600, -450, TJ + 1725, -450), (TJ + 1725, -450, TJ + 1725, 450),   # khu chu U
            (-800, -1500, 6000, -1500), (-800, 2200, 6000, 2200)]


def scenario(name):
    """(line polyline mm ODOM, vat can [(x, y, r)], tuong [(x0,y0,x1,y1)])  hoac them [(id, x, y)] ma ArUco;
    line co the la LIST nhieu polyline (nga 3)."""
    walls = [(-800, 2000, 6000, 2000), (-800, -1500, 6000, -1500), (6000, -1500, 6000, 2000)]
    if name == 'tjunc_pickup':               # mui xe dung o PICKUP cach thanh sau chu U ~40 cm, chu U rong 90 cm
        return TJ_LINES, [], TJ_WALLS, TJ_MARKERS
    if name in ('tjunc_frame', 'tjunc_dark', 'tjunc_dark2', 'tjunc_lost'):  # KHUNG DAT HANG that: 4 chan sat V (r 15), long khung A 70 x B 35 cm, tam khung = cho tam xe
        cx = TJ + 900                        # tam khung = TAM MA ID 1 (khung sua lai 2026-12-01: tam xe trung tam ma, stop_offset 350)
        legs = [(cx + dx, dy, 15) for dx in (-190, 190) for dy in (-365, 365)]
        mk_ = [(i, x, 0 if i == 1 else y) for i, x, y in TJ_MARKERS]      # nhu that: to ma ID 1 dan DE LEN line (che line)
        return TJ_LINES, legs, [(cx + 600, -1500, cx + 600, 1500), (-800, -1500, 6000, -1500), (-800, 2200, 6000, 2200)], mk_
    if name == 'tjunc_j1only':               # nhu sa ban that 2026-11-30: CHI co ID 35 (sat nga 3), KHONG co ID 36; di ra doc 35 NGUOC
        mk_ = [(35, TJ + 100, -90)] + [m for m in TJ_MARKERS if m[0] not in (35, 36)]
        return TJ_LINES, [], TJ_WALLS, mk_
    if name == 'tjunc_obst':                 # nhu chuyen 105: vat nho tren line ngay sau J1 -> xe NE, dang ne thi thay ID 11 (vao tram)
        ln, legs, walls, mk_ = scenario('tjunc_frame')
        return ln, legs + [(TJ + 480, 30, 30)], walls, mk_
    if name == 'tjunc_box':                  # nhu chuyen 83 that: line HET ngay duoi to ma ID 1, thung carton truoc-trai cach ma ~40 cm
        mk_ = [(i, x, 0 if i == 1 else y) for i, x, y in TJ_MARKERS]
        lines = [[(-200, 0), (TJ + 900, 0)], [(TJ, 0), (TJ, 1500)]]
        return lines, [(TJ + 900 + 560, 60, 150)], TJ_WALLS[3:], mk_
    if name == 'tjunc_nopre_a':              # 14/12: KHONG co ma bao truoc ZONE_A (ID 15) -> cho hang thap phai nang lai khi thay ma tram
        return TJ_LINES, [], TJ_WALLS, [m for m in TJ_MARKERS if m[0] != 15]
    if name == 'tjunc_manual':               # xuat phat = khu thu cong, co nguoi dung canh hong trai xe (bi xoa sau khi "bam" xac nhan)
        return TJ_LINES, [(0, 380, 150)], TJ_WALLS, TJ_MARKERS
    if name == 'straight_bottle':
        return [(-200, 0), (3500, 0)], [(1700, 0, 40)], walls
    if name == 'curve_bottle':
        pts = [(-200, 0)] + [(x, 0) for x in range(0, 1600, 100)] + \
              [(1600 + 1200 * math.sin(a), 1200 - 1200 * math.cos(a)) for a in np.linspace(0, 0.9, 20)]
        return pts, [(1100, 0, 40)], walls
    if name == 'sudden':
        return [(-200, 0), (3200, 0)], [], walls
    if name in ('gap', 'glare'):
        return [(-200, 0), (3000, 0)], [], walls
    if name == 'trip62':                    # chai, line re trai ngay sau, THUNG nam tren duong doan thang
        return [(-200, 0), (1900, 0), (1900, 1300)], [(1100, 0, 40), (2450, 0, 160)], walls
    if name == 'bend_wall':                  # line re trai 45 do NGAY truoc tuong (giong lan can chuyen 76)
        return [(-200, 0), (1500, 0), (2100, 600)], [], [(1950, -2000, 1950, 100), (-800, -1500, 6000, -1500), (-800, 2500, 6000, 2500)]
    if name == 'end_wall':                   # line chay thang toi gan TUONG chan ngang (het line cach tuong 35 cm)
        return [(-200, 0), (1800, 0)], [], [(2450, -2000, 2450, 2000), (-800, -1500, 6000, -1500), (-800, 1500, 6000, 1500)]
    if name == 'vturn':                      # GOC NHON (chu Λ): line gap nguoc lai ~145 do
        return [(-200, 0), (1300, 0), (300, 700)], [], walls
    if name == 'corner_wall':                # goc re trai, TUONG chi cach tam goc 45 cm phia truoc (giong phong that)
        return [(-200, 0), (1400, 0), (1400, 1300)], [], [(1850, -1500, 1850, 2000), (-800, -1500, 6000, -1500), (-800, 2000, 6000, 2000)]
    if name == 'corner':
        return [(-200, 0), (1400, 0), (1400, 1300)], [], walls
    if name == 'corner_bottle':
        return [(-200, 0), (1400, 0), (1400, 1300)], [(1250, 0, 40)], walls
    raise SystemExit('kich ban?')


class World:
    def __init__(self, cfg, name):
        self.cfg = cfg
        self.name = name
        sc_ = scenario(name)
        line, self.obst, self.walls = sc_[:3]
        self.markers = sc_[3] if len(sc_) > 3 else []
        self.lines = line if isinstance(line[0][0], (list, tuple)) else [line]
        self.line = self.lines[0]
        self.gap = (1200, 1600) if name == 'gap' else None
        self.glare = (900, 1300) if name == 'glare' else None      # xe o doan nay: anh loa, KHONG thay line
        if name == 'tjunc_dark':             # gam khung toi + to ma ID 1 de len line: tam xe o doan nay -> camera MAT LINE
            self.glare = (TJ + 450, TJ + 1150)
            self.glare_dir = 1                # chi khi xe HUONG VAO khung (quay ra thi sang, thay line)
        if name == 'tjunc_dark2':            # nhu chuyen 107: MAT LINE ngay sau ma bao truoc, TRUOC khi thay ma tram ID 1
            self.glare = (TJ + 200, TJ + 1150)
            self.glare_dir = 1
        self.pose = [0.0, 0.0, 0.0]
        self.enc = [0, 0, 0, 0]
        self.cmd, self.cmd_t, self.hold, self.hold_th = (0, 0, 0), 0.0, False, None
        g = cfg['geometry']
        self.k = math.pi * g['wheel_diam_mm'] / g['enc_cpr']
        self.lxly = g.get('lxly_mm', 274)
        self.lock = threading.Lock()
        self.trace = []
        self.lift_glitch = False
        self.lift_stall = False

    def step(self, dt):
        if getattr(self, 'name', '') == 'sudden' and not self.obst and self.pose[0] > 1000:
            self.obst.append((self.pose[0] + 320 + 200 + 40, 0.0, 40))     # vat roi xuong cach mui 20 cm
        with self.lock:
            vx, vy, wz = self.cmd if time.monotonic() - self.cmd_t < 0.25 else (0, 0, 0)
            if self.hold and wz == 0 and (vx or vy):
                if self.hold_th is None:
                    self.hold_th = self.pose[2]
                wz = -2.0 * (self.pose[2] - self.hold_th) * self.lxly / self.k
            else:
                self.hold_th = None
            slip = 1.0 + ((STRAFE_SLIP or 0.03) if vy else 0.0)   # ngang truot (mecanum): mac dinh 3 %; --strafe-slip 0.3 = di ngang thieu ~23 %
            fl, rl, rr, fr = vx - vy - wz, vx + vy - wz, vx - vy + wz, vx + vy + wz
            for i, w in enumerate((rr, rl, fr, fl)):
                self.enc[i] += int(round(w * dt))
            th = self.pose[2]
            f, l = vx * self.k * dt, vy * self.k * dt / slip
            self.pose[0] += f * math.cos(th) - l * math.sin(th)
            self.pose[1] += f * math.sin(th) + l * math.cos(th)
            self.pose[2] += wz * self.k / self.lxly * dt
            self.trace.append(tuple(self.pose))

    # ---------- camera ----------
    def render(self, gcal, w=640, h=480):
        from line_vision import ground_dist_mm, ground_scale
        img = np.empty((h, w, 3), np.uint8)
        img[:] = (90, 140, 180)
        rng = np.random.default_rng(int(time.monotonic() * 1000) % 100000)
        img = np.clip(img.astype(np.int16) + rng.integers(-6, 7, img.shape), 0, 255).astype(np.uint8)
        ys = np.arange(int(h * 0.30), h)
        yn = ys / h
        dist = ground_dist_mm(gcal, yn)
        sc = ground_scale(gcal, yn)
        with self.lock:
            px, py, th = self.pose
        if self.glare and self.glare[0] <= px <= self.glare[1] and \
                (getattr(self, 'glare_dir', 0) == 0 or math.cos(th) * self.glare_dir > 0):
            return img
        c, s = math.cos(th), math.sin(th)
        cols = np.arange(w)
        for k, y in enumerate(ys):
            fwd = dist[k]
            left = -(cols - w / 2) * sc[k]
            X = px + fwd * c - left * s
            Y = py + fwd * s + left * c
            on = self._on_line(X, Y)
            img[y, on] = (130, 60, 20)
            for mid, mx, my in self.markers:                  # to giay ma ArUco (trang, 10 x 14 cm) - dan DE LEN line thi che line
                img[y, (np.abs(X - mx) < 70) & (np.abs(Y - my) < 50)] = (235, 235, 235)
            for ox, oy, r in self.obst:                       # vat (chan) tren san: mau xam trang
                inb = (X - ox) ** 2 + (Y - oy) ** 2 <= r * r
                img[y, inb] = (230, 230, 230)
        return img

    def _on_line(self, X, Y, half=24):
        best = np.full(X.shape, 1e9)
        segs = [sg for ln in self.lines for sg in zip(ln, ln[1:])]
        for (ax, ay), (bx, by) in segs:
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            u = np.clip(((X - ax) * dx + (Y - ay) * dy) / L2, 0, 1)
            d = np.hypot(X - (ax + u * dx), Y - (ay + u * dy))
            if self.gap:
                d = np.where((ax + u * dx >= self.gap[0]) & (ax + u * dx <= self.gap[1]) & (abs(dy) < 1), 1e9, d)
            best = np.minimum(best, d)
        return best <= half

    def see_markers(self, gcal, w=640):
        """Ma ArUco gia: ma (nam tren san) nam trong khung nhin camera -> {'id','cx','cy','size'} nhu MarkerDetector.detect."""
        from line_vision import ground_dist_mm, ground_scale
        ys = np.linspace(0.30, 1.0, 141)
        dist = ground_dist_mm(gcal, ys)                       # giam dan theo y
        with self.lock:
            px, py, th = self.pose
        c, s = math.cos(th), math.sin(th)
        out = []
        for mid, mx, my in self.markers:
            dx, dy = mx - px, my - py
            fwd, left = dx * c + dy * s, -dx * s + dy * c
            if not (dist[-1] <= fwd <= dist[0]):
                continue
            if self.name == 'tjunc_lost' and mid == 1 and fwd < 540:
                continue                                      # nhu chuyen 97: ma tram chi thay luc con XA, lai gan thi mat dau
            k = int(np.argmin(np.abs(dist - fwd)))
            col = w / 2 - left / float(ground_scale(gcal, ys[k]))
            if 10 <= col <= w - 10:
                # ma dan "xuoi" theo chieu DI VAO (nhanh ZONE_A: huong +y, con lai +x); xe di nguoc -> ma xoay ~180 do trong anh
                fwd = math.pi / 2 if (abs(mx - TJ) < 150 and my > 300) else 0.0
                rot = math.degrees((fwd - th + math.pi) % (2 * math.pi) - math.pi)
                out.append({'id': mid, 'cx': col / w, 'cy': float(ys[k]), 'size': 0.05, 'rot': rot})
        return out

    # ---------- lidar ----------
    def scan(self):
        oc = self.cfg['obstacle']
        with self.lock:
            px, py, th = self.pose
        lx = px + oc['mount_x_mm'] * math.cos(th)
        ly = py + oc['mount_x_mm'] * math.sin(th)
        out = []
        for a in np.arange(0, 360, 0.8):
            thc = math.radians(oc['angle_sign'] * (a - oc['yaw_offset_deg']))      # goc khung XE
            if 115 < (math.degrees(thc) % 360) < 245:
                continue                                        # sau lung LiDAR bi than xe che
            ang = th + thc
            dx, dy = math.cos(ang), math.sin(ang)
            best = 8000.0
            for ox, oy, r in self.obst:
                fx, fy = lx - ox, ly - oy
                b = fx * dx + fy * dy
                cc = fx * fx + fy * fy - r * r
                disc = b * b - cc
                if disc >= 0:
                    t = -b - math.sqrt(disc)
                    if 0 < t < best:
                        best = t
            for x0, y0, x1, y1 in self.walls:
                ex, ey = x1 - x0, y1 - y0
                den = dx * ey - dy * ex
                if abs(den) < 1e-9:
                    continue
                t = ((x0 - lx) * ey - (y0 - ly) * ex) / den
                u = ((x0 - lx) * dy - (y0 - ly) * dx) / den
                if t > 0 and 0 <= u <= 1 and t < best:
                    best = t
            if best < 7900:
                out.append((float(a), float(best)))
        return out


def install(world, gcal):
    import cv2
    W = world

    class FakeCap:
        def __init__(self, *a, **k):
            self.t = time.monotonic()

        def set(self, *a):
            return True

        def isOpened(self):
            return True

        def read(self):
            dt = 1 / 25.0 - (time.monotonic() - self.t)
            if dt > 0:
                time.sleep(dt)
            self.t = time.monotonic()
            return True, W.render(gcal)

        def release(self):
            pass
    cv2.VideoCapture = FakeCap
    if W.markers:                                             # ArUco gia theo vi tri xe (anh gia khong ve ma)
        import markers as mk_mod
        mk_mod.MarkerDetector.detect = lambda self, frame: W.see_markers(gcal)

    class FakeLink:
        def __init__(self, *a, **k):
            self.on_telem = None
            self.telem = None
            self._run = True
            self.lpos, self.ltgt, self.lsps, self.lt0 = 0.0, 0.0, 800.0, 0.0      # lift gia (giong firmware: STOP dung ca lift)
            self._mk()
            threading.Thread(target=self._loop, daemon=True).start()

        def _mk(self):
            th = math.degrees(W.pose[2])
            th = (th + 180) % 360 - 180
            busy = abs(self.ltgt - self.lpos) >= 1
            if busy and W.lift_glitch and 1.8 < time.monotonic() - self.lt0 < 1.85:
                busy = False                                  # 1 mau telemetry bao "het ban" SAI giua chung (nhu chuyen 89)
            self.telem = {'enc': list(W.enc), 'heading_deg': round(th, 2), 'batt_v': 12.0, 'lift_pos': int(round(self.lpos)), 'speed': [0] * 4,
                          'imu_ok': True, 'lift_busy': busy, 'lift_homed': True, 'limit_top': False, 'limit_bot': True,
                          'timeout': False, 'flags': 0, 'ms': int(time.monotonic() * 1000)}
            self.telem_time = time.monotonic()

        def _loop(self):
            last = time.monotonic()
            while self._run:
                time.sleep(0.02)
                now = time.monotonic()
                W.step(now - last)
                if W.lift_stall and abs(self.ltgt - self.lpos) >= 1 and now - self.lt0 > 2.0:
                    self.ltgt = self.lpos                     # lift DUNG HAN giua chung (ket / qua tai / STOP lot vao)
                d = self.ltgt - self.lpos
                self.lpos += max(-self.lsps * (now - last), min(self.lsps * (now - last), d))
                last = now
                self._mk()
                if self.on_telem:
                    self.on_telem(self.telem)

        def drive(self, vx, vy, wz, hold=True):
            with W.lock:
                W.cmd, W.cmd_t, W.hold = (vx, vy, wz), time.monotonic(), hold

        def stop(self):
            with W.lock:
                W.cmd = (0, 0, 0)
            self.ltgt = self.lpos                              # firmware STOP = dung ca stepper lift

        def lift_move(self, steps, sps):
            self.ltgt, self.lsps, self.lt0 = self.lpos + steps, float(sps), time.monotonic()

        def close(self):
            self._run = False

        def __getattr__(self, n):
            return lambda *a, **k: None
    sm = types.ModuleType('stm32_link')
    sm.Stm32Link = FakeLink
    sys.modules['stm32_link'] = sm

    class FakeLidar:
        def __init__(self, *a, **k):
            self.scan, self.scan_t = [], 0.0
            self._run = True

        def start(self):
            threading.Thread(target=self._loop, daemon=True).start()
            return self

        def _loop(self):
            while self._run:
                sc = W.scan()
                self.scan, self.scan_t = sc, time.monotonic()
                time.sleep(0.16)

        def wait_ready(self, *a, **k):
            time.sleep(0.3)
            return True

        def age(self):
            return time.monotonic() - self.scan_t if self.scan_t else 9.0

        def close(self):
            self._run = False
    lm = types.ModuleType('lidar')
    lm.Lidar = FakeLidar
    sys.modules['lidar'] = lm


if __name__ == '__main__':
    import json
    import shutil
    import yaml
    run_dir, name = sys.argv[1], sys.argv[2]
    extra = sys.argv[3:]
    real_lift = '--real-lift' in extra                        # chay lift gia (khong --no-lift)
    world_glitch = '--lift-glitch' in extra
    world_stall = '--lift-stall' in extra
    extra = [e for e in extra if e not in ('--real-lift', '--lift-glitch', '--lift-stall')]
    cargo_ok_after = None
    if '--cargo-ok-after' in extra:
        i = extra.index('--cargo-ok-after')
        cargo_ok_after = float(extra[i + 1])
        extra = extra[:i] + extra[i + 2:]
    # --pickup-as-counter: tram PICKUP thanh khu THU CONG (action WAIT_CARGO) -> thu --via-manual tren the gioi tjunc
    # --operator-every S: moi S giay "nguoi" bam ca 'Da dat hang xong' lan 'Da lay hang' (xe bo qua khi khong cho)
    if '--strafe-slip' in extra:                              # 14/12 chuyen 207-209: odometry ngang > thuc te -> ne sat vat
        i = extra.index('--strafe-slip')
        STRAFE_SLIP = float(extra[i + 1])
        del extra[i:i + 2]
    as_counter = '--pickup-as-counter' in extra
    extra = [e for e in extra if e != '--pickup-as-counter']
    operator_every = None
    if '--operator-every' in extra:
        i = extra.index('--operator-every')
        operator_every = float(extra[i + 1])
        extra = extra[:i] + extra[i + 2:]
    keep_maps = None
    if os.path.exists(os.path.join(run_dir, 'maps')):
        keep_maps = os.path.join(os.path.dirname(run_dir.rstrip('/')), '_maps_tmp')
        shutil.rmtree(keep_maps, ignore_errors=True)
        shutil.copytree(os.path.join(run_dir, 'maps'), keep_maps)
    if os.path.exists(run_dir):
        shutil.rmtree(run_dir)
    shutil.copytree(HERE, run_dir, ignore=shutil.ignore_patterns('videos', 'logs', '*.db', '__pycache__', 'calib_dbg', '*.avi'))
    os.makedirs(os.path.join(run_dir, 'videos', 'raw'), exist_ok=True)
    if keep_maps:
        shutil.copytree(keep_maps, os.path.join(run_dir, 'maps'), dirs_exist_ok=True)
    sys.path.insert(0, run_dir)
    os.chdir(run_dir)
    cfg = yaml.safe_load(open('config.yaml'))
    cfg['database'] = os.path.join(run_dir, 'sim.db')
    cfg['camera']['index'] = 0
    yaml.safe_dump(cfg, open('config.yaml', 'w'), allow_unicode=True, sort_keys=False)
    if as_counter:
        sm = yaml.safe_load(open('station_map.yaml'))
        for st in sm['stations']:
            if st['name'] == 'PICKUP':
                st['action'] = 'WAIT_CARGO'
        yaml.safe_dump(sm, open('station_map.yaml', 'w'), allow_unicode=True, sort_keys=False)
    gcal = json.load(open('ground_calib.json'))
    world = World(cfg, name)
    world.lift_glitch = world_glitch
    world.lift_stall = world_stall
    install(world, gcal)
    import line_follow
    sys.argv = ['line_follow.py'] + ([] if real_lift else ['--no-lift']) + (extra or ['--max-s', '120'])
    if cargo_ok_after is not None:
        def _operator():
            from db import AgvDB
            time.sleep(cargo_ok_after)
            AgvDB(cfg['database']).push_command('cargo_ok')        # nguoi bam "Da dat hang xong"
            print('SIM: nguoi van hanh bam DA DAT HANG XONG (nguoi van dung canh xe)', flush=True)
            time.sleep(3.0)
            world.obst[:] = [o for o in world.obst if math.hypot(o[0], o[1]) > 600]
            print('SIM: nguoi lui ra khoi xe', flush=True)
        threading.Thread(target=_operator, daemon=True).start()
    if operator_every is not None:
        def _operator2():
            from db import AgvDB
            while True:
                time.sleep(operator_every)
                AgvDB(cfg['database']).push_command('cargo_ok')
                AgvDB(cfg['database']).push_command('cargo_taken')
        threading.Thread(target=_operator2, daemon=True).start()
    try:
        line_follow.main()
    finally:
        import cv2
        tr = world.trace
        mx = max(abs(p[1]) for p in tr) if tr else 0
        print('SIM: cuoi x %.0f y %.0f th %.1f do | lech ngang max %.0f mm' % (world.pose[0], world.pose[1], math.degrees(world.pose[2]), mx))
        # va cham that (vi tri THAT cua xe, khong phai odom)
        g = cfg['geometry']
        half, front, rear = g['car_width_mm'] / 2, cfg['obstacle']['front_extent_mm'], g.get('car_rear_mm', 225)
        hit = 0
        for px, py, th in tr[::5]:
            for ox, oy, r in world.obst:
                dx, dy = ox - px, oy - py
                x = dx * math.cos(th) + dy * math.sin(th)
                y = -dx * math.sin(th) + dy * math.cos(th)
                if -rear - r <= x <= front + r and abs(y) <= half + r:
                    hit += 1
        print('SIM: so lan cham vat: %d' % hit)
        np.save(os.path.join(run_dir, 'trace.npy'), np.array(tr))
