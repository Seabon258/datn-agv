"""So lieu danh gia (C10) tinh tu du lieu that. Chua co du lieu -> tra None (giao dien hien "chua do"), KHONG bia so.
Muc tieu tung chi so: targets.yaml (chu du an dien; de trong -> "chua dat muc tieu")."""
import math
import time
from pathlib import Path

import yaml

from . import db
from .config import BASE_DIR


def _stats(vals):
    v = [x for x in vals if x is not None]
    if not v:
        return None
    m = sum(v) / len(v)
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / len(v)) if len(v) > 1 else 0.0
    return {'n': len(v), 'mean': round(m, 3), 'std': round(sd, 3), 'min': round(min(v), 3), 'max': round(max(v), 3)}


def targets():
    p = BASE_DIR / 'targets.yaml'
    return yaml.safe_load(open(p)) if p.exists() else {}


def summary(since=None, until=None):
    since = since or 0.0
    until = until or time.time() + 1
    P = {'a': since, 'b': until}
    out = {'since': since, 'until': until}

    # sai so dung (nhap tay)
    rows = db.raw_rows('SELECT station, error_mm FROM stopmeasurement WHERE ts BETWEEN :a AND :b', P)
    st = _stats([abs(r['error_mm']) for r in rows])
    by_station = {}
    for r in rows:
        by_station.setdefault(r['station'], []).append(abs(r['error_mm']))
    out['stop_error_mm'] = dict(st, by_station={k: _stats(v) for k, v in by_station.items()}) if st else None

    # do tre dung khi gap vat (xe gui extra.latency_ms trong su kien OBSTACLE_STOP)
    ev = db.raw_rows("SELECT data_json FROM event WHERE type='OBSTACLE_STOP' AND ts BETWEEN :a AND :b", P)
    lat = []
    for r in ev:
        try:
            lat.append(float(__import__('json').loads(r['data_json']).get('latency_ms')))
        except (TypeError, ValueError):
            pass
    out['obstacle_stop_latency_ms'] = _stats(lat)

    # sai so bam line (chi luc dang bam line)
    tel = db.raw_rows("SELECT lateral_error_cm, fps_line, fps_cargo, cpu_temp FROM telemetry WHERE ts BETWEEN :a AND :b", P)
    le = [abs(r['lateral_error_cm']) for r in tel if r['lateral_error_cm'] is not None]
    s = _stats(le)
    if s:
        s['pct_under_3cm'] = round(100.0 * sum(1 for x in le if x < 3.0) / len(le), 1)
    out['line_error_cm'] = s
    out['fps_line'] = _stats([r['fps_line'] for r in tel])
    out['fps_cargo'] = _stats([r['fps_cargo'] for r in tel])
    out['cpu_temp_c'] = _stats([r['cpu_temp'] for r in tel])

    # doc QR
    q = db.raw_rows("SELECT type, COUNT(*) n FROM event WHERE type IN ('QR_DECODED','QR_FAILED') AND ts BETWEEN :a AND :b GROUP BY type", P)
    qd = {r['type']: r['n'] for r in q}
    tot = qd.get('QR_DECODED', 0) + qd.get('QR_FAILED', 0)
    out['qr_success_pct'] = {'n': tot, 'pct': round(100.0 * qd.get('QR_DECODED', 0) / tot, 1)} if tot else None

    # do tre web -> xe (tu luc tao lenh toi luc xe bao nhan)
    c = db.raw_rows("SELECT ts, ack_ts FROM command WHERE ack_ts IS NOT NULL AND status IN ('ACCEPTED','REJECTED','DONE') AND ts BETWEEN :a AND :b", P)
    out['command_latency_ms'] = _stats([(r['ack_ts'] - r['ts']) * 1000.0 for r in c])

    # don hang
    o = db.raw_rows('SELECT status, duration_s FROM "order" WHERE created_ts BETWEEN :a AND :b', P)
    done = [r for r in o if r['status'] == 'DONE']
    out['orders'] = {'total': len(o), 'done': len(done), 'failed': sum(1 for r in o if r['status'] == 'FAILED'),
                     'success_pct': round(100.0 * len(done) / len(o), 1) if o else None,
                     'duration_s': _stats([r['duration_s'] for r in done])} if o else None

    # nang ha
    lf = db.raw_rows('SELECT ok, duration_s FROM liftlog WHERE ts BETWEEN :a AND :b', P)
    out['lift'] = {'n': len(lf), 'ok': sum(1 for r in lf if r['ok']), 'duration_s': _stats([r['duration_s'] for r in lf])} if lf else None

    # su kien theo muc do
    sv = db.raw_rows('SELECT severity, COUNT(*) n FROM event WHERE ts BETWEEN :a AND :b GROUP BY severity', P)
    out['events_by_severity'] = {r['severity']: r['n'] for r in sv}
    return out


def _val(summary, key):
    """Lay gia tri so de so voi muc tieu: 'line_error_cm.mean' -> summary['line_error_cm']['mean']."""
    cur = summary
    for part in key.split('.'):
        if not isinstance(cur, dict) or cur.get(part) is None:
            return None
        cur = cur[part]
    return cur


def evaluation(summary_dict=None):
    """Bang C1..C10: muc tieu (targets.yaml) so voi so do that."""
    s = summary_dict or summary()
    rows = []
    for item in (targets().get('criteria') or []):
        v = _val(s, item['metric']) if item.get('metric') else None
        tgt, cmp_ = item.get('target'), item.get('compare', '<=')
        if v is None:
            verdict = 'chua do'
        elif tgt is None:
            verdict = 'chua dat muc tieu'
        else:
            ok = v <= tgt if cmp_ == '<=' else v >= tgt
            verdict = 'DAT' if ok else 'CHUA DAT'
        rows.append({'code': item.get('code'), 'name': item.get('name'), 'metric': item.get('metric'), 'unit': item.get('unit', ''),
                     'target': tgt, 'compare': cmp_, 'value': v, 'verdict': verdict, 'note': item.get('note', '')})
    return rows


__all__ = ['summary', 'evaluation', 'targets', 'Path']
