#!/usr/bin/env python3
"""GIA LAP AGV: phat du lieu gia co kich ban vao /api/ingest va phan hoi lenh tu web.

    python3 tools/simulate_agv.py [--url http://127.0.0.1:8000] [--token dev-ingest-token] [--hz 5] [--auto]

Kich ban moi don: PENDING -> chay toi PICKUP (doc QR, nang hang) -> chay toi khu A-D (gap vat can, ne) -> ha hang
-> DONE -> ve HOME. Thinh thoang co 1 lan E-STOP. --auto: tu tao don lien tuc (khong can bam START tren web).
Lenh web: START {cargo_type} | STOP | PAUSE | RESUME | GO_HOME | LIFT_UP/DOWN/HOME (chi khi dung yen) | RESET_ERROR.
"""
import argparse
import math
import random
import threading
import time

import httpx

ZONES = {1: 'ZONE_A', 2: 'ZONE_B', 3: 'ZONE_C', 4: 'ZONE_D'}
POS = {'HOME': (0.0, 0.0), 'PICKUP': (1.2, 0.0), 'J1': (2.4, 0.0), 'ZONE_B': (4.0, 0.0), 'J2': (2.4, 1.0),
       'ZONE_A': (2.4, 2.4), 'ZONE_C': (1.2, 1.0), 'ZONE_D': (3.6, 1.0)}
PATHS = {'HOME': ['HOME'], 'PICKUP': ['HOME', 'PICKUP'], 'ZONE_B': ['PICKUP', 'J1', 'ZONE_B'],
         'ZONE_A': ['PICKUP', 'J1', 'J2', 'ZONE_A'], 'ZONE_C': ['PICKUP', 'J1', 'J2', 'ZONE_C'], 'ZONE_D': ['PICKUP', 'J1', 'J2', 'ZONE_D']}


class SimAGV:
    def __init__(self, url, token, hz, auto):
        self.c = httpx.Client(base_url=url, headers={'X-Ingest-Token': token}, timeout=2.0)
        self.hz, self.auto = hz, auto
        self.state, self.station, self.target = 'IDLE', 'HOME', None
        self.x, self.y, self.heading = 0.0, 0.0, 0.0
        self.loaded, self.cargo, self.order_id, self.trip = False, None, None, 0
        self.lift_pos, self.paused, self.estop, self.error = 0, False, False, False
        self.route, self.seg, self.seg_u = [], 0, 0.0
        self.lat_err = 0.0
        self.obstacle_m = None
        self.next_obstacle = None
        self.wait_until = 0.0
        self.plan = []
        self.batt = 12.6
        self.buf = []
        self.run_key = time.strftime('%Y%m%d-%H%M%S')
        self.lock = threading.Lock()

    # ---------- gui ----------
    def send(self, typ, data):
        self.buf.append({'type': typ, 'ts': time.time(), 'data': data})

    def flush(self):
        if not self.buf:
            return
        b, self.buf = self.buf, []
        try:
            self.c.post('/api/ingest', json=b)
        except httpx.HTTPError:
            pass                                    # backend tat: xe gia van chay (giong xe that)

    def event(self, typ, msg, sev='INFO', **extra):
        self.send('event', {'type': typ, 'severity': sev, 'message': msg, 'trip_id': self.trip or None,
                            'order_id': self.order_id, 'extra': extra})

    def order(self, status, step=None, detail='', **kw):
        if self.order_id:
            self.send('order', dict({'order_id': self.order_id, 'status': status, 'step': step or status, 'detail': detail,
                                     'cargo_type': self.cargo, 'zone': ZONES.get(self.cargo), 'trip_id': self.trip}, **kw))

    # ---------- nhiem vu ----------
    def start_mission(self, cargo, source='web'):
        self.trip += 1
        self.cargo = cargo
        self.order_id = 'D%s-%03d' % (time.strftime('%m%d'), self.trip)
        self.plan = ['PICKUP', ZONES[cargo], 'HOME']
        self.order('PENDING', detail='tao don tu %s' % source)
        self.event('MISSION_STARTED', 'Nhiem vu %s: loai %d -> %s' % (self.order_id, cargo, ZONES[cargo]))
        self.next_leg()

    def next_leg(self):
        if not self.plan:
            self.state, self.target = 'IDLE', None
            return
        self.target = self.plan.pop(0)
        nodes = PATHS[self.target] if self.target != 'HOME' else list(reversed(PATHS[self.station]))
        if nodes[0] != self.station:
            nodes = [self.station] + nodes
        self.route, self.seg, self.seg_u = nodes, 0, 0.0
        self.state = 'FOLLOW_LINE'
        self.next_obstacle = random.uniform(0.3, 0.7) if (self.target.startswith('ZONE') and random.random() < 0.7) else None
        if self.target == 'PICKUP':
            self.order('PICKING', detail='den diem lay hang')

    def arrive(self):
        self.station = self.target
        self.event('STATION_REACHED', 'Toi tram %s' % self.station)
        if self.station == 'PICKUP':
            self.state, self.wait_until = 'READ_QR', time.time() + 1.5
        elif self.station.startswith('ZONE'):
            self.state, self.wait_until = 'LIFT_DOWN', time.time() + 5.2
        else:
            self.state = 'IDLE'
            self.event('MISSION_COMPLETED', 'Ve HOME, xong nhiem vu %s' % self.order_id)
            self.order_id = None
            self.next_leg()

    def step(self, dt):
        now = time.time()
        if self.estop or self.paused or self.error:
            return 0.0, 0.0
        if self.state == 'READ_QR' and now >= self.wait_until:
            if random.random() < 0.9:
                self.event('QR_DECODED', 'QR: KIEN-%03d loai %d' % (self.trip, self.cargo))
                self.order('PICKING', step='QR_DECODED', qr_code='KIEN-%03d' % self.trip)
            else:
                self.event('QR_FAILED', 'Khong doc duoc QR, dung loai hang tu lenh', 'WARNING')
            self.state, self.wait_until = 'LIFT_UP', now + 5.2
            return 0.0, 0.0
        if self.state in ('LIFT_UP', 'LIFT_DOWN'):
            up = self.state == 'LIFT_UP'
            self.lift_pos = int(-4000 * min(1.0, 1 - (self.wait_until - now) / 5.2)) if up else int(-4000 * max(0.0, (self.wait_until - now) / 5.2))
            if now >= self.wait_until:
                self.lift_pos = -4000 if up else 0
                self.send('lift', {'action': self.state, 'steps': 4000, 'duration_s': 5.2, 'ok': True, 'pos_after': self.lift_pos,
                                   'trip_id': self.trip, 'note': 'tram %s' % self.station})
                self.event('LIFT_DONE', '%s xong tai %s' % (self.state, self.station))
                self.loaded = up
                self.order('DELIVERING' if up else 'DONE', step='PICKED' if up else 'DELIVERED')
                self.next_leg()
            return 0.0, 0.0
        if self.state == 'OBSTACLE_STOP':
            if now >= self.wait_until:
                self.state = 'DETOUR'
                self.event('OBSTACLE_DETOUR', 'Lap quy dao ne trai 35 cm', 'INFO')
                self.wait_until = now + 4.0
            return 0.0, 0.0
        if self.state == 'DETOUR':
            if now >= self.wait_until:
                self.state, self.obstacle_m = 'FOLLOW_LINE', None
                self.event('OBSTACLE_CLEAR', 'Da ne xong, nhap lai line')
            return 0.15, 0.05
        if self.state != 'FOLLOW_LINE':
            return 0.0, 0.0
        # bam line doc tuyen
        a, b = POS[self.route[self.seg]], POS[self.route[min(self.seg + 1, len(self.route) - 1)]]
        L = max(1e-6, math.hypot(b[0] - a[0], b[1] - a[1]))
        v = 0.22 if not self.loaded else 0.18
        if self.next_obstacle is not None and self.seg_u > self.next_obstacle and self.seg == len(self.route) - 2:
            self.next_obstacle = None
            self.obstacle_m = 0.30
            self.state, self.wait_until = 'OBSTACLE_STOP', now + 3.0
            self.event('OBSTACLE_STOP', 'Vat can cach mui 30 cm -> dung', 'WARNING', latency_ms=round(random.uniform(140, 260)))
            return 0.0, 0.0
        if len(self.route) < 2:
            self.arrive()
            return 0.0, 0.0
        self.seg_u += v * dt / L
        if self.seg_u >= 1.0:
            self.seg += 1
            self.seg_u = 0.0
            if self.seg >= len(self.route) - 1:
                self.x, self.y = b
                self.arrive()
                return 0.0, 0.0
        self.x = a[0] + (b[0] - a[0]) * self.seg_u
        self.y = a[1] + (b[1] - a[1]) * self.seg_u
        self.heading = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if random.random() < 0.002:
            self.event('LINE_LOST', 'Mat line 0.4 s (lóa)', 'WARNING')
            self.event('LINE_FOUND', 'Thay lai line')
        return v, 0.0

    # ---------- lenh tu web ----------
    def handle_command(self, cmd):
        name, p = cmd['command'], cmd.get('params') or {}
        moving = self.state not in ('IDLE',)
        ok, msg = True, 'da nhan'
        if name == 'START':
            if moving:
                ok, msg = False, 'Xe dang ban (%s)' % self.state
            elif self.error or self.estop:
                ok, msg = False, 'Xe dang loi / E-STOP, can RESET_ERROR'
            else:
                ct = int(p.get('cargo_type') or random.randint(1, 4))
                self.start_mission(ct)
                msg = 'Bat dau don loai %d -> %s' % (ct, ZONES[ct])
        elif name == 'STOP':
            self.paused, self.state, self.plan = False, 'IDLE', []
            if self.order_id:
                self.order('CANCELLED', detail='dung tu web')
                self.order_id = None
            msg = 'Da dung, huy nhiem vu'
        elif name == 'PAUSE':
            ok, msg = (True, 'Tam dung') if moving else (False, 'Xe dang dung san')
            self.paused = self.paused or ok
        elif name == 'RESUME':
            ok, msg = (True, 'Chay tiep') if self.paused else (False, 'Xe khong o trang thai tam dung')
            self.paused = False
        elif name == 'GO_HOME':
            if self.error or self.estop:
                ok, msg = False, 'Dang loi'
            else:
                self.plan = ['HOME']
                self.next_leg()
        elif name in ('LIFT_UP', 'LIFT_DOWN', 'LIFT_HOME'):
            if moving:
                ok, msg = False, 'Khong nang/ha khi xe dang chay (interlock)'
            else:
                self.lift_pos = -4000 if name == 'LIFT_UP' else 0
                self.send('lift', {'action': name, 'steps': 4000, 'duration_s': 5.2, 'ok': True, 'pos_after': self.lift_pos, 'note': 'lenh web'})
        elif name == 'RESET_ERROR':
            self.error = self.estop = False
            msg = 'Da xoa loi'
        self.event('COMMAND_ACCEPTED' if ok else 'COMMAND_REJECTED', '%s: %s' % (name, msg), 'INFO' if ok else 'WARNING')
        try:
            self.c.post('/api/commands/%d/result' % cmd['id'], json={'status': 'ACCEPTED' if ok else 'REJECTED', 'message': msg})
        except httpx.HTTPError:
            pass

    def poll_commands(self):
        while True:
            try:
                r = self.c.get('/api/commands/next')
                if r.status_code == 200 and r.json().get('command'):
                    with self.lock:
                        self.handle_command(r.json())
                    continue
            except httpx.HTTPError:
                pass
            time.sleep(0.3)

    # ---------- vong chinh ----------
    def run(self):
        threading.Thread(target=self.poll_commands, daemon=True).start()
        dt = 1.0 / self.hz
        last_estop = time.time()
        while True:
            t0 = time.time()
            with self.lock:
                if self.auto and self.state == 'IDLE' and not self.estop and not self.error:
                    self.start_mission(random.randint(1, 4), 'auto')
                if not self.estop and self.state == 'FOLLOW_LINE' and time.time() - last_estop > 180 and random.random() < 0.004:
                    last_estop, self.estop = time.time(), True
                    self.event('ESTOP', 'Nhan nut E-STOP (gia lap)', 'CRITICAL')
                if self.estop and time.time() - last_estop > 8:
                    self.estop = False
                    self.event('INFO', 'Nha E-STOP (gia lap), chay tiep')
                vx, vy = self.step(dt)
                self.lat_err = 0.85 * self.lat_err + random.gauss(0, 0.45) if vx > 0 else self.lat_err * 0.9
                self.batt = max(11.4, self.batt - 0.00002)
                cpu_t = 52 + 6 * math.sin(time.time() / 60) + random.gauss(0, 0.4)
                rpm = [vx / (math.pi * 0.0817) * 60 + random.gauss(0, 1.5) for _ in range(4)]
                st = {'state': ('PAUSED' if self.paused else 'ESTOP' if self.estop else self.state), 'mission': self.order_id and '%s -> %s' % (self.order_id, ZONES.get(self.cargo)),
                      'order_id': self.order_id, 'trip_id': self.trip or None, 'station': self.station, 'target_station': self.target,
                      'loaded': self.loaded, 'cargo_type': self.cargo, 'vx': round(vx, 3), 'vy': round(vy, 3), 'wz': 0.0,
                      'lateral_error_cm': round(self.lat_err, 2), 'line_found': self.state in ('FOLLOW_LINE',), 'line_confidence': 0.92,
                      'last_marker': None, 'obstacle_min_m': self.obstacle_m or round(random.uniform(0.9, 2.5), 2),
                      'obstacle_zone': 'STOP' if self.obstacle_m and self.obstacle_m < 0.31 else 'CLEAR',
                      'lift_state': 'BUSY' if self.state.startswith('LIFT') else ('UP' if self.lift_pos < -100 else 'DOWN'), 'lift_pos': self.lift_pos,
                      'estop': self.estop, 'stm32_link': True, 'stm32_mode': 'BODY', 'stm32_faults': [], 'battery_v': round(self.batt, 2),
                      'fps_line': round(random.uniform(22, 25), 1), 'fps_cargo': round(random.uniform(9, 11), 1), 'cpu_pct': round(random.uniform(35, 55), 1),
                      'ram_pct': 41.0, 'cpu_temp': round(cpu_t, 1), 'heading_deg': round(self.heading, 1), 'x_m': round(self.x, 3), 'y_m': round(self.y, 3),
                      'rpm': [round(r, 1) for r in rpm], 'run_key': self.run_key, 'version': 'sim'}
                self.send('status', st)
                self.send('telemetry', {'state': st['state'], 'trip_id': st['trip_id'], 'vx': st['vx'], 'vy': st['vy'], 'wz': 0.0,
                                        'lateral_error_cm': st['lateral_error_cm'] if vx > 0 else None, 'rpm': [round(r, 1) for r in rpm],
                                        'obstacle_min_m': st['obstacle_min_m'], 'cpu_temp': st['cpu_temp'], 'fps_line': st['fps_line'],
                                        'fps_cargo': st['fps_cargo'], 'battery_v': st['battery_v'], 'lift_pos': self.lift_pos, 'x_m': st['x_m'], 'y_m': st['y_m']})
                self.flush()
            time.sleep(max(0.0, dt - (time.time() - t0)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:8000')
    ap.add_argument('--token', default='dev-ingest-token')
    ap.add_argument('--hz', type=float, default=5.0)
    ap.add_argument('--auto', action='store_true', help='tu tao don lien tuc')
    a = ap.parse_args()
    print('Gia lap AGV -> %s (%.0f Hz)%s. Ctrl+C de dung.' % (a.url, a.hz, ' AUTO' if a.auto else ''), flush=True)
    try:
        SimAGV(a.url, a.token, a.hz, a.auto).run()
    except KeyboardInterrupt:
        pass
