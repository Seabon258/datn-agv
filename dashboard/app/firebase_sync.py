"""Dong bo ban TOM TAT len Firebase Realtime Database (lop AIoT giam sat tu xa).

Khong nam tren duong du lieu chinh: queue co gioi han + retry backoff; Firebase loi / mat mang / chua co key
-> backend van chay binh thuong, chi tang bo dem 'dropped' / 'errors'. Duong dan:
  /agv/<robot_id>/status  (ghi de, toi da 1 Hz)     /agv/<robot_id>/health (0.2 Hz)
  /orders/<order_id>      /events/<yyyymmdd>/<push>  (chi WARNING tro len + su kien don hang)
  /commands/<robot_id>/<push>  (lenh tu xa: backend doc, kiem tra, chuyen vao hang lenh noi bo)
"""
import queue
import threading
import time

from .config import settings


class FirebaseSync:
    def __init__(self):
        self.enabled = False
        self.state = 'TAT (FIREBASE_ENABLED=false)'
        self.q = queue.Queue(maxsize=settings.firebase_queue_max)
        self.sent = self.dropped = self.errors = 0
        self.last_ok = None
        self.last_error = ''
        self._db = None
        self._stop = threading.Event()
        self._th = None
        self._last_status = 0.0
        self._last_health = 0.0
        self.on_remote_command = None        # callback(robot_id, dict) -> dua vao hang lenh noi bo

    def start(self):
        if not settings.firebase_enabled:
            return
        if not settings.firebase_key_path.exists() or not settings.firebase_db_url:
            self.state = 'LOI CAU HINH: thieu %s' % ('file key' if not settings.firebase_key_path.exists() else 'FIREBASE_DB_URL')
            return
        try:
            import firebase_admin
            from firebase_admin import credentials, db as fdb
            app = firebase_admin.initialize_app(credentials.Certificate(str(settings.firebase_key_path)),
                                                {'databaseURL': settings.firebase_db_url}, name='agv-dashboard')
            self._db = lambda path: fdb.reference(path, app=app)
            self.enabled = True
            self.state = 'DANG KET NOI'
        except Exception as ex:
            self.state = 'LOI KHOI TAO: %s' % ex
            return
        self._th = threading.Thread(target=self._run, name='firebase-sync', daemon=True)
        self._th.start()
        threading.Thread(target=self._poll_commands, name='firebase-cmd', daemon=True).start()

    def stop(self):
        self._stop.set()

    def _enqueue(self, op, path, value):
        if not self.enabled:
            return
        try:
            self.q.put_nowait((op, path, value))
        except queue.Full:
            self.dropped += 1

    # ---------- nguon du lieu (goi tu ingest) ----------
    def on_status(self, rid, data, ts):
        now = time.time()
        if now - self._last_status >= 1.0:
            self._last_status = now
            keep = ('state', 'mission', 'order_id', 'station', 'target_station', 'loaded', 'cargo_type', 'estop',
                    'obstacle_min_m', 'lift_state', 'battery_v', 'x_m', 'y_m')
            self._enqueue('set', 'agv/%s/status' % rid, dict({k: data.get(k) for k in keep if k in data}, ts=ts))
        if now - self._last_health >= 5.0:
            self._last_health = now
            keep = ('cpu_temp', 'cpu_pct', 'ram_pct', 'fps_line', 'fps_cargo', 'stm32_link', 'stm32_faults')
            self._enqueue('set', 'agv/%s/health' % rid, dict({k: data.get(k) for k in keep if k in data}, ts=ts))

    def on_event(self, rid, e):
        if e['severity'] in ('WARNING', 'ERROR', 'CRITICAL') or e['type'].startswith('MISSION_'):
            day = time.strftime('%Y%m%d', time.localtime(e['ts']))
            self._enqueue('push', 'events/%s' % day, e)

    def on_order(self, od):
        self._enqueue('update', 'orders/%s' % od['order_id'], od)

    # ---------- vong gui ----------
    def _run(self):
        backoff = 1.0
        while not self._stop.is_set():
            try:
                op, path, value = self.q.get(timeout=1.0)
            except queue.Empty:
                continue
            while not self._stop.is_set():
                try:
                    ref = self._db(path)
                    {'set': ref.set, 'push': ref.push, 'update': ref.update}[op](value)
                    self.sent += 1
                    self.last_ok = time.time()
                    self.state = 'DANG DONG BO'
                    backoff = 1.0
                    break
                except Exception as ex:
                    self.errors += 1
                    self.last_error = str(ex)[:200]
                    self.state = 'LOI (thu lai sau %.0f s)' % backoff
                    time.sleep(backoff)
                    backoff = min(60.0, backoff * 2)

    def _poll_commands(self):
        """Lenh tu xa ghi vao /commands/<robot_id>: doc, chuyen vao hang lenh noi bo (xe van tu kiem tra), roi xoa."""
        path = 'commands/%s' % settings.robot_id
        while not self._stop.is_set():
            time.sleep(2.0)
            try:
                items = self._db(path).get() or {}
                for key, cmd in items.items():
                    if self.on_remote_command and isinstance(cmd, dict):
                        self.on_remote_command(settings.robot_id, cmd)
                    self._db('%s/%s' % (path, key)).delete()
            except Exception as ex:
                self.last_error = str(ex)[:200]

    def info(self):
        return {'enabled': self.enabled, 'state': self.state, 'queue': self.q.qsize(), 'queue_max': self.q.maxsize,
                'sent': self.sent, 'dropped': self.dropped, 'errors': self.errors, 'last_ok': self.last_ok,
                'last_error': self.last_error, 'db_url': settings.firebase_db_url or None}


fb = FirebaseSync()
