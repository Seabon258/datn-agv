#!/usr/bin/env python3
"""Dashboard theo doi AGV (Flask). Chay tren Pi:  python3 web.py   roi mo http://<ip-pi>:8080

Trang chinh: trang thai xe (cap nhat 1 s), anh camera, pin, chuyen chay, su co, quan ly hang hoa, nut DUNG KHAN.
API JSON: /api/status /api/summary /api/trips /api/events /api/battery /api/items (GET/POST/DELETE) /api/estop
          /api/route (bang ma, loai hang -> khu) /api/mission (GET trang thai, POST giao nhiem vu)
          /api/stats?days=30 (thong ke) /api/trip/<id> (chi tiet: su kien + telemetry) /api/lift (nhat ky nang ha)
          /files/videos/mp4/<f>.mp4  /files/logs/<f>.png (video + hinh bo nho duong tung chuyen)
Giao dien: dashboard.html (cung thu muc).
"""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))  # tools/ -> dung module o pi/
import json
import os
import subprocess
import time

import yaml
from flask import Flask, jsonify, request, send_file

from db import AgvDB
from route_map import RouteMap

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
CFG = yaml.safe_load(open('config.yaml'))
db = AgvDB(CFG['database'])
app = Flask(__name__)


@app.get('/api/status')
def api_status():
    d = db.status()
    try:                                                    # do cao cang (lift.py / main.py)
        d['lift_height'] = json.load(open(os.path.join(HERE, 'lift_state.json'))).get('height_steps')
    except (OSError, ValueError):
        d['lift_height'] = None
    d['stop_file'] = os.path.exists(os.path.join(HERE, 'STOP'))
    return jsonify(d)


@app.get('/api/meta')
def api_meta():
    """Thong so co dinh cho giao dien (doi don vi, nguong ve vach)."""
    g, ob, lc = CFG.get('geometry', {}), CFG.get('obstacle', {}), CFG.get('lift', {})
    sps = lc.get('speed_sps', 800)
    return jsonify(mm_per_count=3.14159 * g.get('wheel_diam_mm', 80) / g.get('enc_cpr', 3960),
                   stop_mm=ob.get('stop_mm', 300), slow_mm=ob.get('slow_mm', 800),
                   max_speed_cps=CFG.get('follow', {}).get('speed', 4000),
                   lift_max_steps=lc.get('max_height_steps') or int(round((lc.get('up_s') or 0) * sps)) or None,
                   batt_low_v=CFG.get('battery', {}).get('low_v'), batt_min_v=CFG.get('battery', {}).get('sensor_min_v', 6.0),
                   cam_w=CFG.get('camera', {}).get('width'), cam_h=CFG.get('camera', {}).get('height'))


@app.get('/api/summary')
def api_summary():
    return jsonify(db.summary())


@app.get('/api/trips')
def api_trips():
    return jsonify(db.trips(int(request.args.get('limit', 50))))


@app.get('/api/events')
def api_events():
    return jsonify(db.events(int(request.args.get('limit', 100)), request.args.get('kind')))


@app.get('/api/battery')
def api_battery():
    return jsonify(db.battery(float(request.args.get('hours', 24))))


@app.get('/api/items')
def api_items():
    return jsonify(db.items())


@app.post('/api/items')
def api_items_add():
    d = request.get_json(force=True)
    if not d.get('code') or not d.get('name') or not d.get('warehouse'):
        return jsonify(error='can code, name, warehouse'), 400
    db.upsert_item(d['code'].strip(), d['name'].strip(), d['warehouse'].strip(), d.get('note', '').strip())
    return jsonify(ok=True)


@app.delete('/api/items/<code>')
def api_items_del(code):
    db.delete_item(code)
    return jsonify(ok=True)


@app.get('/api/stats')
def api_stats():
    return jsonify(db.stats(float(request.args.get('days', 30))))


@app.get('/api/trip/<int:trip_id>')
def api_trip(trip_id):
    t = db.trip(trip_id)
    if not t:
        return jsonify(error='khong co chuyen %d' % trip_id), 404
    if not t.get('video'):                                  # chuyen cu: tim video mp4 neu da nen
        p = os.path.join('videos', 'mp4', 'trip_%04d.mp4' % trip_id)
        t['video'] = p if os.path.exists(p) else None
    elif not os.path.exists(t['video']):
        t['video_pending'] = True                           # dang nen
    if not t.get('mem_png'):
        p = os.path.join('logs', 'mem_%04d.png' % trip_id)
        t['mem_png'] = p if os.path.exists(p) else None
    g = CFG.get('geometry', {})
    mpc = 3.14159 * g.get('wheel_diam_mm', 80) / g.get('enc_cpr', 3960)
    return jsonify(trip=t, events=db.trip_events(trip_id), telemetry=db.telemetry(trip_id), mm_per_count=mpc,
                   stop_mm=CFG.get('obstacle', {}).get('stop_mm', 300), slow_mm=CFG.get('obstacle', {}).get('slow_mm', 800))


@app.get('/_delay')
def _delay():
    """Chi dung khi chup man hinh dashboard tu dong (?shot): giu su kien 'load' cho du lieu kip ve."""
    time.sleep(min(5.0, float(request.args.get('ms', 2500)) / 1000.0))
    return ('', 204)


@app.get('/api/lift')
def api_lift():
    return jsonify(db.lift_log(int(request.args.get('limit', 200))))


ALLOWED = (os.path.join(HERE, 'videos', 'mp4'), os.path.join(HERE, 'logs'))


@app.get('/files/<path:rel>')
def files(rel):
    p = os.path.realpath(os.path.join(HERE, rel))
    if not any(p.startswith(a + os.sep) for a in ALLOWED) or not os.path.isfile(p):
        return ('', 404)
    return send_file(p, conditional=True)                   # conditional: tua video duoc (HTTP Range)


@app.post('/api/estop')
def api_estop():
    db.push_command('estop')
    open('STOP', 'w').close()          # line_follow.py / cac script thu deu dung khi thay file nay
    db.event('estop', 'nhan nut DUNG KHAN tren dashboard')
    return jsonify(ok=True)


def _follow_running():
    out = subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True).stdout
    return any(l.startswith(p) for l in out.splitlines()
               for p in ('python3 -u line_follow.py', 'python3 -u main.py', 'python3 main.py', 'python3 -u lift_test.py'))


@app.get('/api/route')
def api_route():
    try:
        rm = RouteMap('station_map.yaml')
    except ValueError as e:
        return jsonify(error=str(e)), 500
    cargo = [{'type': c, 'zone': z, 'plan': rm.plan(cargo_type=c)} for c, z in sorted(rm.cargo_routing.items())]
    return jsonify(stations=[{'id': s['id'], 'name': n, 'action': s['action']} for n, s in rm.stations.items()],
                   cargo=cargo)


@app.get('/api/mission')
def api_mission():
    tail = ''
    if os.path.exists('follow.log'):
        with open('follow.log', 'rb') as f:
            tail = f.read()[-1500:].decode('utf-8', 'replace')
    return jsonify(running=_follow_running(), log=tail.splitlines()[-8:])


@app.post('/api/mission')
def api_mission_start():
    """Giao nhiem vu: kiem tra moi dieu kien TRUOC, roi moi khoi dong line_follow.py (1 tien trinh duy nhat)."""
    d = request.get_json(force=True)
    pin = CFG.get('web', {}).get('control_pin')
    if pin and str(d.get('pin', '')) != str(pin):
        return jsonify(error='Sai ma PIN dieu khien'), 403
    if _follow_running():
        return jsonify(error='Xe dang chay nhiem vu khac - dung truoc (nut DUNG KHAN) roi giao lai'), 409
    try:
        rm = RouteMap('station_map.yaml')
    except ValueError as e:
        return jsonify(error=str(e)), 500
    cargo, dest, item = d.get('cargo'), d.get('dest') or None, (d.get('item') or '').strip() or None
    if item and cargo in (None, '') and not dest:
        it = db.item(item)
        if not it:
            return jsonify(error='Khong co ma hang %s' % item), 400
        dest = it['warehouse']
    try:
        plan = rm.plan(cargo_type=int(cargo) if cargo not in (None, '') else None, dest=dest,
                       pickup=not d.get('no_pickup'), return_home=bool(d.get('return_home')))
    except (ValueError, TypeError) as e:
        return jsonify(error='Nhiem vu khong hop le: %s' % e), 400
    acts = [rm.stations[n]['action'] for n in plan]
    cfg = yaml.safe_load(open('config.yaml'))                       # doc lai: co the vua sua lift.up_mm
    if any(a in ('LIFT_UP', 'LIFT_DOWN') for a in acts) and not (cfg.get('lift', {}).get('up_mm') or cfg.get('lift', {}).get('up_s')) \
            and not d.get('no_lift'):
        return jsonify(error='Chua dat lift.up_mm / lift.up_s trong config.yaml - khong the nang/ha'), 400
    final = plan[-2] if d.get('return_home') and len(plan) > 1 and plan[-1] == 'HOME' else plan[-1]
    cmd = ['python3', '-u', 'main.py', 'run', '--max-s', str(int(d.get('max_s') or 600))]   # main.py: khoa cong STM32 + STOP
    cmd += ['--cargo', str(int(cargo))] if cargo not in (None, '') else ['--dest', final]
    if d.get('no_pickup'):
        cmd.append('--no-pickup')
    if d.get('no_lift'):
        cmd.append('--no-lift')
    if d.get('return_home'):
        cmd.append('--return-home')
    if item:
        cmd += ['--item', item]
    if os.path.exists('STOP'):
        os.remove('STOP')
    log = open('follow.log', 'w')
    subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, cwd=HERE)
    db.event('mission', 'giao tu dashboard: %s (%s)' % (' -> '.join(plan), ' '.join(cmd[4:])))
    return jsonify(ok=True, plan=plan, cmd=' '.join(cmd))


@app.get('/cam.jpg')
def cam():
    if not os.path.exists('cam.jpg'):
        return ('', 204)
    return send_file(os.path.join(HERE, 'cam.jpg'), mimetype='image/jpeg', max_age=0)


@app.get('/')
def index():
    return send_file(os.path.join(HERE, 'dashboard.html'), mimetype='text/html', max_age=0)


if __name__ == '__main__':
    app.run(host=CFG['web']['host'], port=CFG['web']['port'], threaded=True)
