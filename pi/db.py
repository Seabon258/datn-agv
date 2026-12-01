#!/usr/bin/env python3
"""Co so du lieu SQLite cho AGV: hang hoa, chuyen chay, su co, pin, trang thai hien tai.

    db = AgvDB('agv.db')
    trip = db.start_trip(item_code='A01', src='Tram 1', dst='Kho A')
    db.event('line_lost', 'mat line 0.6 s tai doan 3', trip)
    db.end_trip(trip, 'ok')
    db.set_status(state='FOLLOW_LINE', battery_v=12.3, ...)

Moi tien trinh (line_follow.py, web.py) mo ket noi rieng; SQLite WAL cho phep doc/ghi dong thoi.
"""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    code        TEXT PRIMARY KEY,          -- noi dung ma QR, vd A01
    name        TEXT NOT NULL,
    warehouse   TEXT NOT NULL,             -- kho dich
    note        TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS trips (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    start_ts    REAL NOT NULL,
    end_ts      REAL,
    item_code   TEXT,
    src         TEXT,
    dst         TEXT,
    result      TEXT DEFAULT 'running',    -- running | ok | failed | aborted
    distance_m  REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    kind        TEXT NOT NULL,             -- line_lost | obstacle | low_battery | estop | link_lost | info ...
    detail      TEXT DEFAULT '',
    trip_id     INTEGER
);
CREATE TABLE IF NOT EXISTS battery_log (
    ts          REAL NOT NULL,
    volt        REAL NOT NULL,
    percent     REAL
);
CREATE TABLE IF NOT EXISTS status (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    ts          REAL,
    data        TEXT                       -- JSON trang thai hien tai cho dashboard
);
CREATE TABLE IF NOT EXISTS commands (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    cmd         TEXT NOT NULL,             -- estop | start | resume ... (dashboard -> robot)
    done        INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS telemetry (       -- mau trang thai ~2 lan/s trong moi chuyen (bieu do chi tiet chuyen)
    trip_id     INTEGER NOT NULL,
    ts          REAL NOT NULL,
    state       TEXT,
    vx          REAL, vy REAL, wz REAL,         -- lenh van toc (xung/s)
    line_err    REAL,                           -- lech line -1..1 (NULL = mat line)
    front_mm    REAL,                           -- vat gan nhat phia truoc (mm, NULL = khong co)
    zone        TEXT,                           -- CLEAR | SLOW | STOP
    battery_v   REAL, heading REAL, fps REAL, lift_pos INTEGER,
    x_mm        REAL, y_mm REAL                 -- odometry (bo nho duong)
);
CREATE TABLE IF NOT EXISTS lift_log (        -- moi lan nang / ha
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    action      TEXT NOT NULL,                  -- LIFT_UP | LIFT_DOWN | TEST_UP | TEST_DOWN
    steps       INTEGER, sps INTEGER, duration_s REAL,
    ok          INTEGER DEFAULT 1,
    pos_after   INTEGER,
    note        TEXT DEFAULT '',
    trip_id     INTEGER
);
CREATE INDEX IF NOT EXISTS tel_trip ON telemetry(trip_id, ts);
CREATE INDEX IF NOT EXISTS ev_trip ON events(trip_id);
CREATE INDEX IF NOT EXISTS ev_ts ON events(ts);
CREATE INDEX IF NOT EXISTS bat_ts ON battery_log(ts);
"""

# Acquy chi 12V khi nghi: dien ap -> % (AGV_HARDWARE.md muc 6)
SOC_TABLE = [(11.30, 0), (11.51, 10), (11.66, 20), (11.81, 30), (11.96, 40), (12.10, 50),
             (12.24, 60), (12.37, 70), (12.50, 80), (12.62, 90), (12.73, 100)]


def battery_percent(v):
    if v <= SOC_TABLE[0][0]:
        return 0.0
    for (v0, p0), (v1, p1) in zip(SOC_TABLE, SOC_TABLE[1:]):
        if v <= v1:
            return p0 + (p1 - p0) * (v - v0) / (v1 - v0)
    return 100.0


class AgvDB:
    def __init__(self, path='agv.db'):
        self.con = sqlite3.connect(path, timeout=5, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute('PRAGMA journal_mode=WAL')
        self.con.executescript(SCHEMA)
        # them cot cho bang trips cu (DB da co du lieu): chi so tung chuyen
        have = {r[1] for r in self.con.execute('PRAGMA table_info(trips)')}
        for col, typ in (('state', 'TEXT'), ('duration_s', 'REAL'), ('max_speed', 'REAL'), ('avg_speed', 'REAL'),
                         ('n_obstacle', 'INTEGER'), ('n_detour', 'INTEGER'), ('n_line_lost', 'INTEGER'),
                         ('video', 'TEXT'), ('mem_png', 'TEXT'), ('loaded', 'INTEGER')):
            if col not in have:
                self.con.execute('ALTER TABLE trips ADD COLUMN %s %s' % (col, typ))
        self.con.commit()

    # ----- hang hoa -----
    def upsert_item(self, code, name, warehouse, note=''):
        self.con.execute('INSERT INTO items(code,name,warehouse,note) VALUES(?,?,?,?) '
                         'ON CONFLICT(code) DO UPDATE SET name=excluded.name, warehouse=excluded.warehouse, '
                         'note=excluded.note', (code, name, warehouse, note))
        self.con.commit()

    def delete_item(self, code):
        self.con.execute('DELETE FROM items WHERE code=?', (code,))
        self.con.commit()

    def item(self, code):
        r = self.con.execute('SELECT * FROM items WHERE code=?', (code,)).fetchone()
        return dict(r) if r else None

    def items(self):
        return [dict(r) for r in self.con.execute('SELECT * FROM items ORDER BY code')]

    # ----- chuyen chay -----
    def start_trip(self, item_code=None, src=None, dst=None):
        cur = self.con.execute('INSERT INTO trips(start_ts,item_code,src,dst) VALUES(?,?,?,?)',
                               (time.time(), item_code, src, dst))
        self.con.commit()
        self.event('trip_start', '%s: %s -> %s' % (item_code or '-', src or '?', dst or '?'), cur.lastrowid)
        return cur.lastrowid

    def end_trip(self, trip_id, result='ok', distance_m=None):
        self.con.execute('UPDATE trips SET end_ts=?, result=?, distance_m=COALESCE(?, distance_m) WHERE id=?',
                         (time.time(), result, distance_m, trip_id))
        self.con.commit()
        self.event('trip_end', result, trip_id)

    def trips(self, limit=50):
        return [dict(r) for r in self.con.execute('SELECT * FROM trips ORDER BY id DESC LIMIT ?', (limit,))]

    def finish_trip_meta(self, trip_id, **meta):
        """Ghi chi so cuoi chuyen (state, duration_s, max_speed, avg_speed, video, mem_png, loaded); dem su kien tu bang events."""
        c = self.con
        cnt = lambda q: c.execute('SELECT COUNT(*) FROM events WHERE trip_id=? AND ' + q, (trip_id,)).fetchone()[0]
        meta.setdefault('n_obstacle', cnt("kind='obstacle' AND detail LIKE 'VAT CAN%'"))
        meta.setdefault('n_detour', cnt("kind='obstacle' AND (detail LIKE 'QUY DAO NE%' OR detail LIKE '%NE ve%')"))
        meta.setdefault('n_line_lost', cnt("kind='line_lost' OR (kind='info' AND detail LIKE 'mat line%')"))
        cols = [k for k in meta if k in ('state', 'duration_s', 'max_speed', 'avg_speed', 'n_obstacle', 'n_detour',
                                          'n_line_lost', 'video', 'mem_png', 'loaded')]
        if cols:
            c.execute('UPDATE trips SET %s WHERE id=?' % ', '.join('%s=?' % k for k in cols), [meta[k] for k in cols] + [trip_id])
            c.commit()

    def trip(self, trip_id):
        r = self.con.execute('SELECT * FROM trips WHERE id=?', (trip_id,)).fetchone()
        return dict(r) if r else None

    # ----- telemetry (bieu do chi tiet chuyen) -----
    def log_telem(self, trip_id, **v):
        cols = ('state', 'vx', 'vy', 'wz', 'line_err', 'front_mm', 'zone', 'battery_v', 'heading', 'fps', 'lift_pos', 'x_mm', 'y_mm')
        self.con.execute('INSERT INTO telemetry(trip_id,ts,%s) VALUES(?,?,%s)' % (','.join(cols), ','.join('?' * len(cols))),
                         [trip_id, time.time()] + [v.get(k) for k in cols])
        self.con.commit()

    def telemetry(self, trip_id):
        return [dict(r) for r in self.con.execute('SELECT * FROM telemetry WHERE trip_id=? ORDER BY ts', (trip_id,))]

    def trip_events(self, trip_id):
        return [dict(r) for r in self.con.execute('SELECT * FROM events WHERE trip_id=? ORDER BY ts', (trip_id,))]

    # ----- nang ha -----
    def log_lift(self, action, steps=None, sps=None, duration_s=None, ok=True, pos_after=None, note='', trip_id=None):
        self.con.execute('INSERT INTO lift_log(ts,action,steps,sps,duration_s,ok,pos_after,note,trip_id) VALUES(?,?,?,?,?,?,?,?,?)',
                         (time.time(), action, steps, sps, duration_s, 1 if ok else 0, pos_after, note, trip_id))
        self.con.commit()

    def lift_log(self, limit=200):
        return [dict(r) for r in self.con.execute('SELECT * FROM lift_log ORDER BY id DESC LIMIT ?', (limit,))]

    # ----- thong ke -----
    def stats(self, days=30):
        c = self.con
        since = time.time() - days * 86400
        rows = [dict(r) for r in c.execute('SELECT * FROM trips WHERE start_ts>? ORDER BY id', (since,))]
        done = [r for r in rows if r['result'] != 'running']
        ok = [r for r in done if r['result'] == 'ok']
        by_state = {}
        for r in done:
            k = r.get('state') or r['result']
            by_state[k] = by_state.get(k, 0) + 1
        per_day = {}
        for r in rows:
            d = time.strftime('%Y-%m-%d', time.localtime(r['start_ts']))
            e = per_day.setdefault(d, {'day': d, 'trips': 0, 'ok': 0, 'distance_m': 0.0})
            e['trips'] += 1
            e['ok'] += r['result'] == 'ok'
            e['distance_m'] += r['distance_m'] or 0.0
        ev = lambda q: c.execute('SELECT COUNT(*) FROM events WHERE ts>? AND ' + q, (since,)).fetchone()[0]
        n_plan = ev("kind='obstacle' AND (detail LIKE 'QUY DAO NE%' OR detail LIKE '%NE ve%')")
        n_rejoin = ev("kind='obstacle' AND (detail LIKE 'NHAP LAI LINE%' OR detail LIKE 'da qua vat%')")
        n_lift = c.execute('SELECT COUNT(*), COALESCE(SUM(ok),0) FROM lift_log WHERE ts>?', (since,)).fetchone()
        speeds = [r['max_speed'] for r in done if r.get('max_speed')]
        return {
            'days': days, 'trips': len(rows), 'done': len(done), 'ok': len(ok),
            'success_rate': round(100.0 * len(ok) / len(done), 1) if done else None,
            'distance_m': round(sum(r['distance_m'] or 0 for r in rows), 2),
            'run_time_s': round(sum(r['duration_s'] or ((r['end_ts'] or r['start_ts']) - r['start_ts']) for r in done), 1),
            'max_speed': max(speeds) if speeds else None,
            'obstacles': ev("kind='obstacle' AND detail LIKE 'VAT CAN%'"),
            'detours_planned': n_plan, 'detours_rejoined': n_rejoin,
            'line_lost': ev("kind='line_lost'"), 'estops': ev("kind='estop'"),
            'lift_moves': n_lift[0], 'lift_ok': n_lift[1],
            'by_state': sorted(({'state': k, 'n': v} for k, v in by_state.items()), key=lambda x: -x['n']),
            'per_day': sorted(per_day.values(), key=lambda x: x['day']),
        }

    # ----- su co / nhat ky -----
    def event(self, kind, detail='', trip_id=None):
        self.con.execute('INSERT INTO events(ts,kind,detail,trip_id) VALUES(?,?,?,?)',
                         (time.time(), kind, detail, trip_id))
        self.con.commit()

    def events(self, limit=100, kind=None):
        if kind:
            q = self.con.execute('SELECT * FROM events WHERE kind=? ORDER BY id DESC LIMIT ?', (kind, limit))
        else:
            q = self.con.execute('SELECT * FROM events ORDER BY id DESC LIMIT ?', (limit,))
        return [dict(r) for r in q]

    # ----- pin -----
    def log_battery(self, volt):
        self.con.execute('INSERT INTO battery_log(ts,volt,percent) VALUES(?,?,?)',
                         (time.time(), volt, battery_percent(volt)))
        self.con.commit()

    def battery(self, hours=24):
        q = self.con.execute('SELECT ts,volt,percent FROM battery_log WHERE ts>? ORDER BY ts',
                             (time.time() - hours * 3600,))
        return [dict(r) for r in q]

    # ----- trang thai hien tai (robot ghi, dashboard doc) -----
    def set_status(self, **data):
        self.con.execute('INSERT INTO status(id,ts,data) VALUES(1,?,?) '
                         'ON CONFLICT(id) DO UPDATE SET ts=excluded.ts, data=excluded.data',
                         (time.time(), json.dumps(data)))
        self.con.commit()

    def status(self):
        r = self.con.execute('SELECT ts,data FROM status WHERE id=1').fetchone()
        if not r:
            return {'ts': None}
        d = json.loads(r['data'])
        d['ts'] = r['ts']
        d['age_s'] = time.time() - r['ts']
        return d

    # ----- lenh tu dashboard -----
    def push_command(self, cmd):
        self.con.execute('INSERT INTO commands(ts,cmd) VALUES(?,?)', (time.time(), cmd))
        self.con.commit()

    def pop_commands(self):
        rows = [dict(r) for r in self.con.execute('SELECT * FROM commands WHERE done=0 ORDER BY id')]
        if rows:
            self.con.execute('UPDATE commands SET done=1 WHERE id<=?', (rows[-1]['id'],))
            self.con.commit()
        return [r['cmd'] for r in rows]

    def summary(self):
        c = self.con
        day = time.time() - 86400
        return {
            'trips_total': c.execute('SELECT COUNT(*) FROM trips').fetchone()[0],
            'trips_ok': c.execute("SELECT COUNT(*) FROM trips WHERE result='ok'").fetchone()[0],
            'trips_24h': c.execute('SELECT COUNT(*) FROM trips WHERE start_ts>?', (day,)).fetchone()[0],
            'incidents_24h': c.execute("SELECT COUNT(*) FROM events WHERE ts>? AND kind NOT IN "
                                       "('trip_start','trip_end','info')", (day,)).fetchone()[0],
            'distance_m': c.execute('SELECT COALESCE(SUM(distance_m),0) FROM trips').fetchone()[0],
        }
