#!/usr/bin/env python3
"""Gui du lieu xe -> dashboard (POST /api/ingest) KHONG BAO GIO chan vong dieu khien.

    rep = Reporter.from_config(cfg)            # cfg['dashboard'] trong config.yaml
    rep.report_status(state='FOLLOW', vx=0.2)  # dua vao queue, tra ve ngay (~micro giay)
    rep.report_event('OBSTACLE_STOP', 'vat 30 cm', 'WARNING', latency_ms=180)

- Thread rieng gom goi moi 0.2 s, gui HTTP timeout 0.2 s. Backend tat / mat mang -> bo goi, khong loi, khong cho.
- Queue co gioi han: day thi bo goi cu nhat cua loai status/telemetry (giu event/order/lift).
- Token noi bo doc tu bien moi truong AGV_INGEST_TOKEN hoac file (dashboard.token_file), KHONG de trong git.
"""
import collections
import json
import os
import threading
import time
import urllib.error
import urllib.request

KEEP = ('event', 'order', 'lift')               # loai quan trong: khong bo khi queue day (tru khi day han)


def sys_health():
    """CPU %, RAM %, nhiet do CPU (doc /proc, /sys - khong can psutil)."""
    out = {}
    try:
        out['cpu_temp'] = round(int(open('/sys/class/thermal/thermal_zone0/temp').read()) / 1000.0, 1)
    except (OSError, ValueError):
        pass
    try:
        mem = dict(l.split(':', 1) for l in open('/proc/meminfo'))
        tot = float(mem['MemTotal'].split()[0])
        avail = float(mem['MemAvailable'].split()[0])
        out['ram_pct'] = round(100.0 * (1 - avail / tot), 1)
    except (OSError, KeyError, ValueError):
        pass
    try:
        out['cpu_pct'] = round(100.0 * os.getloadavg()[0] / (os.cpu_count() or 1), 1)
    except OSError:
        pass
    return out


class Reporter:
    def __init__(self, url='http://127.0.0.1:8000', token='', robot_id='agv01', enabled=True, max_queue=1000,
                 timeout_s=0.2, period_s=0.2):
        self.url = url.rstrip('/') + '/api/ingest'
        self.base = url.rstrip('/')
        self.token, self.robot_id, self.enabled = token, robot_id, enabled
        self.timeout_s, self.period_s = timeout_s, period_s
        self.max_queue = max_queue
        self.q = collections.deque()
        self.lock = threading.Lock()
        self.sent = self.dropped = self.fail = 0
        self.backend_ok = None
        self._last_fail_t = 0.0
        self._stop = threading.Event()
        self._health_t, self._health = 0.0, {}
        self._th = None
        if enabled:
            self._th = threading.Thread(target=self._run, name='reporter', daemon=True)
            self._th.start()

    # ---------- dua vao queue (goi tu vong dieu khien) ----------
    def _put(self, typ, data):
        if not self.enabled:
            return
        pkt = {'type': typ, 'ts': time.time(), 'robot_id': self.robot_id, 'data': data}
        with self.lock:
            if len(self.q) >= self.max_queue:
                for i, p in enumerate(self.q):            # bo goi status/telemetry cu nhat
                    if p['type'] not in KEEP:
                        del self.q[i]
                        break
                else:
                    self.q.popleft()
                self.dropped += 1
            self.q.append(pkt)

    def report_status(self, **data):
        now = time.time()
        if now - self._health_t > 2.0:
            self._health_t, self._health = now, sys_health()
        d = dict(self._health)
        d.update({k: v for k, v in data.items() if v is not None})
        self._put('status', d)

    def report_telemetry(self, **data):
        now = time.time()
        if now - self._health_t > 2.0:                  # doc /sys toi da 2 s/lan: khong lam cham vong dieu khien
            self._health_t, self._health = now, sys_health()
        d = {'cpu_temp': self._health.get('cpu_temp')} if 'cpu_temp' not in data else {}
        d.update(data)
        self._put('telemetry', {k: v for k, v in d.items() if v is not None})

    def report_event(self, type, message='', severity='INFO', trip_id=None, order_id=None, **extra):
        self._put('event', {'type': type, 'message': message, 'severity': severity, 'trip_id': trip_id, 'order_id': order_id,
                            'extra': extra})

    def report_order(self, order_id, status, **kw):
        self._put('order', dict({'order_id': order_id, 'status': status}, **{k: v for k, v in kw.items() if v is not None}))

    def report_lift(self, action, **kw):
        self._put('lift', dict({'action': action}, **{k: v for k, v in kw.items() if v is not None}))

    # ---------- luong gui ----------
    def _post(self, url, body, method='POST'):
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                     headers={'Content-Type': 'application/json', 'X-Ingest-Token': self.token})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            return json.loads(r.read() or b'null')

    def _run(self):
        while not self._stop.is_set():
            time.sleep(self.period_s)
            with self.lock:
                batch = list(self.q)[:200]
            if not batch:
                continue
            if self.backend_ok is False and time.time() - self._last_fail_t < 2.0:
                continue                                    # backend vua loi: nghi 2 s, khong spam
            try:
                self._post(self.url, batch)
                with self.lock:
                    for _ in range(len(batch)):
                        if self.q:
                            self.q.popleft()
                self.sent += len(batch)
                self.backend_ok = True
            except (urllib.error.URLError, OSError, ValueError, TimeoutError):
                self.fail += 1
                self.backend_ok = False
                self._last_fail_t = time.time()
                with self.lock:                             # mat backend: bo status/telemetry cu, giu event/order/lift
                    keep = [p for p in self.q if p['type'] in KEEP][-300:]
                    self.dropped += len(self.q) - len(keep)
                    self.q = collections.deque(keep)

    def close(self, flush_s=0.5):
        t0 = time.time()
        while self.q and time.time() - t0 < flush_s and self.backend_ok:
            time.sleep(0.05)
        self._stop.set()


def _from_config(cfg):
    """Tao Reporter tu config.yaml (muc dashboard). Thieu muc / enabled false -> Reporter TAT (moi ham deu khong lam gi)."""
    dc = (cfg or {}).get('dashboard', {}) or {}
    token = os.getenv('AGV_INGEST_TOKEN', '')
    tf = os.path.expanduser(dc.get('token_file', '~/.agv_ingest_token'))
    if not token and os.path.exists(tf):
        token = open(tf).read().strip()
    return Reporter(url=dc.get('url', 'http://127.0.0.1:8000'), token=token, robot_id=dc.get('robot_id', 'agv01'),
                    enabled=bool(dc.get('enabled', False)) and bool(token), max_queue=dc.get('max_queue', 1000),
                    timeout_s=dc.get('timeout_s', 0.2))


Reporter.from_config = staticmethod(_from_config)


if __name__ == '__main__':
    import sys
    url = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8000'
    tok = sys.argv[2] if len(sys.argv) > 2 else os.getenv('AGV_INGEST_TOKEN', 'dev-ingest-token')
    r = Reporter(url, tok)
    t0 = time.time()
    for i in range(20):
        r.report_status(state='TEST', vx=0.0)
    r.report_event('INFO', 'reporter.py tu kiem tra')
    t1 = time.time()
    time.sleep(1.0)
    print('21 lenh report mat %.3f ms (khong chan) | gui %d, that bai %d, bo %d, backend %s' % ((t1 - t0) * 1000, r.sent, r.fail, r.dropped, r.backend_ok))


# ---------- anh xa nhat ky cu cua xe (db.event kind + chi tiet tieng Viet) -> su kien chuan dashboard ----------
def map_event(kind, detail):
    """Tra ve (TYPE, SEVERITY) hoac None (khong gui). 'OBSTACLE_STOP' tra ve rieng de xe tinh do tre dung."""
    d = (detail or '').lower()
    if kind == 'obstacle':
        if 'nhap lai line' in d or 'da qua vat' in d or 'vat can da di' in d or 'kiem tra lai' in d:
            return 'OBSTACLE_CLEAR', 'INFO'
        if 'vat moi' in d or d.startswith('dang ne: vat') or 'vat thang truoc' in d:
            return 'OBSTACLE_STOP', 'WARNING'
        if 'quy dao ne' in d or 'ne ve' in d or 'ne cheo' in d:
            return 'OBSTACLE_DETOUR', 'INFO'
        if 'khong ne' in d or 'chan ' in d or 'dung nhiem vu' in d:
            return 'WARNING', 'WARNING'
        if d.startswith('vat can o') or d.startswith('vat can cach') or d.startswith('dang ne: vat') or 'vat moi' in d:
            return 'OBSTACLE_STOP', 'WARNING'
        return 'INFO', 'INFO'
    if kind == 'line_lost':
        return 'LINE_LOST', 'WARNING'
    if kind == 'info':
        if d.startswith('mat line'):
            return 'LINE_LOST', 'WARNING'
        if 'thay lai line' in d or 'tim lai duoc line' in d or 'bam tiep' in d:
            return 'LINE_FOUND', 'INFO'
        return None                                        # thong tin nho: khong day len (giam tai)
    if kind == 'marker':
        return 'ARUCO_DETECTED', 'INFO'
    if kind == 'station':
        if 'dung tai tram' in d:
            return 'STATION_REACHED', 'INFO'
        if d.startswith('xong lift'):
            return 'LIFT_DONE', 'INFO'
        return 'INFO', 'INFO'
    return {'estop': ('ESTOP', 'CRITICAL'), 'error': ('ERROR', 'ERROR'), 'arrived': ('MISSION_COMPLETED', 'INFO'),
            'trip_start': ('MISSION_STARTED', 'INFO'), 'low_battery': ('LOW_BATTERY', 'WARNING'),
            'link_lost': ('STM32_LINK_LOST', 'CRITICAL'), 'mission': ('INFO', 'INFO')}.get(kind)
