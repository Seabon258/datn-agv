"""Nhan du lieu tu xe: giu trang thai moi nhat trong RAM, ghi SQLite THEO LO o luong rieng (khong ghi trong request),
day realtime qua WebSocket (live.hub) va dua ban tom tat len Firebase (firebase_sync)."""
import json
import queue
import threading
import time

from sqlmodel import select

from . import db
from .config import settings
from .models import Event, LiftLog, Order, OrderStep, Robot, Run, Telemetry

SEV_RANK = {'INFO': 0, 'WARNING': 1, 'ERROR': 2, 'CRITICAL': 3}


class Store:
    def __init__(self):
        self.latest = {}                 # robot_id -> {'ts': float, 'recv': float, 'data': dict}
        self.q = queue.Queue(maxsize=20000)
        self.dropped = 0
        self.written = 0
        self._last_tel = {}              # robot_id -> ts mau telemetry gan nhat (gioi han telemetry_log_hz)
        self._last_persist = {}
        self._stop = threading.Event()
        self._th = None
        self.on_status = []              # callback(robot_id, data, ts)  (live hub, firebase)
        self.on_event = []               # callback(robot_id, event_dict)
        self.on_order = []               # callback(order_dict)

    # ---------- vong ghi lo ----------
    def start(self):
        if self._th is None:
            self._th = threading.Thread(target=self._writer, name='sqlite-writer', daemon=True)
            self._th.start()

    def stop(self):
        self._stop.set()
        if self._th:
            self._th.join(2.0)
        self.flush()

    def _put(self, obj):
        try:
            self.q.put_nowait(obj)
        except queue.Full:
            self.dropped += 1

    def flush(self):
        items = []
        while True:
            try:
                items.append(self.q.get_nowait())
            except queue.Empty:
                break
        if not items:
            return 0
        with db.session() as s:
            for it in items:
                if callable(it):
                    it(s)                # thao tac can doc-ghi (upsert don hang, robot)
                else:
                    s.add(it)
            s.commit()
        self.written += len(items)
        return len(items)

    def _writer(self):
        last_clean = time.time()
        while not self._stop.is_set():
            time.sleep(0.3)
            try:
                self.flush()
            except Exception as ex:           # loi DB khong duoc lam chet backend
                print('sqlite writer loi: %r' % ex, flush=True)
            if time.time() - last_clean > 3600:
                last_clean = time.time()
                try:
                    db.cleanup()
                except Exception:
                    pass

    # ---------- xu ly goi ----------
    def handle(self, pkt, recv_ts=None):
        now = recv_ts or time.time()
        rid = pkt.robot_id or settings.robot_id
        ts = pkt.ts or now
        d = pkt.parsed()
        getattr(self, '_h_' + pkt.type)(rid, ts, d, now)

    def _h_status(self, rid, ts, d, now):
        data = d.model_dump(exclude_none=True)
        prev = self.latest.get(rid, {}).get('data', {})
        self.latest[rid] = {'ts': ts, 'recv': now, 'data': data}
        for cb in self.on_status:
            cb(rid, data, ts)
        if now - self._last_persist.get(rid, 0) > 2.0:            # luu trang thai moi 2 s (khoi phuc khi restart)
            self._last_persist[rid] = now
            js = json.dumps(data)
            run_key, ver = data.get('run_key'), data.get('version', '')

            def up(s, rid=rid, js=js, ts=ts, run_key=run_key, ver=ver):
                r = s.get(Robot, rid) or Robot(robot_id=rid)
                r.last_seen, r.last_status_json = ts, js
                s.add(r)
                if run_key:
                    run = s.exec(select(Run).where(Run.robot_id == rid, Run.run_key == run_key)).first()
                    if run is None:
                        run = Run(robot_id=rid, run_key=run_key, start_ts=ts, last_ts=ts, version=ver)
                    run.last_ts = ts
                    s.add(run)
            self._put(up)
        _ = prev

    def _h_telemetry(self, rid, ts, d, now):
        if ts - self._last_tel.get(rid, 0) < 1.0 / max(0.1, settings.telemetry_log_hz) * 0.9:
            return                                                  # gioi han tan so luu
        self._last_tel[rid] = ts
        rpm = (d.rpm or []) + [None] * 4
        us = (d.ultrasonic_mm or []) + [None] * 3
        self._put(Telemetry(robot_id=rid, ts=ts, trip_id=d.trip_id, state=d.state, vx=d.vx, vy=d.vy, wz=d.wz,
                            lateral_error_cm=d.lateral_error_cm, rpm_fl=rpm[0], rpm_fr=rpm[1], rpm_rl=rpm[2], rpm_rr=rpm[3],
                            obstacle_min_m=d.obstacle_min_m, us1_mm=us[0], us2_mm=us[1], us3_mm=us[2], cpu_temp=d.cpu_temp,
                            fps_line=d.fps_line, fps_cargo=d.fps_cargo, battery_v=d.battery_v, lift_pos=d.lift_pos,
                            x_m=d.x_m, y_m=d.y_m))

    def _h_event(self, rid, ts, d, now):
        ev = Event(robot_id=rid, ts=ts, type=d.type, severity=d.severity, message=d.message, trip_id=d.trip_id,
                   order_id=d.order_id, data_json=json.dumps(d.extra))
        self._put(ev)
        e = {'robot_id': rid, 'ts': ts, 'type': d.type, 'severity': d.severity, 'message': d.message,
             'trip_id': d.trip_id, 'order_id': d.order_id, 'extra': d.extra}
        for cb in self.on_event:
            cb(rid, e)

    def _h_order(self, rid, ts, d, now):
        def up(s, rid=rid, ts=ts, d=d):
            o = s.get(Order, d.order_id)
            if o is None:
                o = Order(order_id=d.order_id, robot_id=rid, created_ts=ts)
            for k in ('qr_code', 'cargo_type', 'zone', 'trip_id', 'photo_path', 'note'):
                v = getattr(d, k)
                if v is not None:
                    setattr(o, k, v)
            o.status = d.status
            if d.status in ('DELIVERING',) and o.picked_ts is None:
                o.picked_ts = ts
            if d.status in ('DONE', 'FAILED', 'CANCELLED') and o.delivered_ts is None:
                o.delivered_ts = ts
                o.duration_s = round(ts - o.created_ts, 2)
            s.add(o)
            s.add(OrderStep(order_id=d.order_id, ts=ts, step=d.step or d.status, detail=d.detail))
        self._put(up)
        od = d.model_dump(exclude_none=True)
        od.update(robot_id=rid, ts=ts)
        for cb in self.on_order:
            cb(od)

    def _h_lift(self, rid, ts, d, now):
        self._put(LiftLog(robot_id=rid, ts=ts, action=d.action, steps=d.steps, duration_s=d.duration_s, ok=d.ok,
                          pos_after=d.pos_after, note=d.note, trip_id=d.trip_id))

    # ---------- doc ----------
    def status(self, rid=None):
        rid = rid or settings.robot_id
        cur = self.latest.get(rid)
        if cur is None:                                         # backend vua khoi dong: lay ban luu trong DB
            with db.session() as s:
                r = s.get(Robot, rid)
            if r and r.last_seen:
                cur = {'ts': r.last_seen, 'recv': r.last_seen, 'data': json.loads(r.last_status_json or '{}')}
        if cur is None:
            return {'robot_id': rid, 'online': False, 'age_s': None, 'data': {}}
        age = time.time() - cur['recv']
        return {'robot_id': rid, 'online': age <= settings.stale_s, 'age_s': round(age, 2), 'ts': cur['ts'], 'data': cur['data']}


store = Store()
