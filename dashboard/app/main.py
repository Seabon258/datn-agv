"""Backend dashboard giam sat AGV: FastAPI + SQLite + WebSocket + Firebase (tuy chon).

Chay:  uvicorn app.main:app --host 0.0.0.0 --port 8000      (Swagger: /docs)
Nguyen tac: robot KHONG phu thuoc backend. Backend chet / Firebase loi -> xe van chay va an toan.
"""
import asyncio
import base64
import csv
import io
import json
import os
import re
import time
from contextlib import asynccontextmanager

import psutil
import yaml
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlmodel import select

from . import auth, commands, db, metrics, teleop, warehouse_map
from .config import BASE_DIR, settings
from .firebase_sync import fb
from .ingest import store
from .live import hub
from .models import Event, LiftLog, Order, OrderStep, StopMeasurement, User
from .schemas import (CommandIn, CommandResult, IngestPacket, LoginIn, PasswordIn, StopMeasurementIn, TeleopIn, TeleopLiftIn, UserIn)

STATIC = BASE_DIR / 'app' / 'static'
FRONTEND = BASE_DIR / 'frontend' / 'dist'          # giao dien React (npm run build tren laptop, chep dist/ len Pi)


def _wire():
    store.on_status = [lambda rid, d, ts: hub.publish('status', store.status(rid), throttle_key=rid), fb.on_status]
    store.on_event = [lambda rid, e: hub.publish('event', e), fb.on_event]
    store.on_order = [lambda od: hub.publish('order', od), fb.on_order]

    def remote_cmd(rid, c):
        name = str(c.get('command', '')).upper()
        try:
            CommandIn(command=name, params=c.get('params') or {})
        except ValidationError:
            return
        commands.create('firebase:%s' % c.get('user', '?'), name, c.get('params') or {}, rid, source='firebase')
    fb.on_remote_command = remote_cmd


@asynccontextmanager
async def lifespan(app):
    if db.engine is None:
        db.init_engine()
    hub.attach_loop(asyncio.get_running_loop())
    _wire()
    store.start()
    fb.start()
    yield
    store.stop()
    fb.stop()


app = FastAPI(title='AGV Dashboard', version=settings.version, lifespan=lifespan,
              description='Giam sat noi bo AGV kho logistics: trang thai realtime, telemetry, su kien, don hang, lenh tu xa, so lieu danh gia.')
app.mount('/static', StaticFiles(directory=str(STATIC)), name='static')
if (FRONTEND / 'assets').is_dir():
    app.mount('/assets', StaticFiles(directory=str(FRONTEND / 'assets')), name='assets')


# =============================================================== ingest (xe -> backend)
def _check_token(request: Request, x_ingest_token: str = Header(default='')):
    if x_ingest_token == settings.ingest_token:
        return True
    if settings.allow_localhost_ingest_without_token and request.client and request.client.host in ('127.0.0.1', '::1'):
        return True
    raise HTTPException(401, 'Sai X-Ingest-Token')


@app.post('/api/ingest', tags=['xe'])
async def ingest(request: Request, _=Depends(_check_token)):
    """Nhan 1 goi hoac danh sach goi {type: status|telemetry|event|order|lift, ts, robot_id, data}. Xem docs/ingest_schema.md"""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(422, 'Body phai la JSON')
    items = body if isinstance(body, list) else [body]
    if len(items) > 500:
        raise HTTPException(413, 'Toi da 500 goi / lan')
    now, ok, errors = time.time(), 0, []
    for i, raw in enumerate(items):
        try:
            pkt = IngestPacket.model_validate(raw)
            store.handle(pkt, now)
            ok += 1
        except ValidationError as ex:
            errors.append({'index': i, 'error': json.loads(ex.json(include_url=False))})
    if errors and not ok:
        return JSONResponse(status_code=422, content={'accepted': 0, 'errors': errors})
    return {'accepted': ok, 'errors': errors}


@app.get('/api/commands/next', tags=['xe'])
def command_next(robot_id: str = Query(default=None), _=Depends(_check_token)):
    """Xe lay 1 lenh dang cho (danh dau SENT). Khong co lenh -> {command: null}."""
    c = commands.next_for(robot_id)
    return c or {'command': None}


@app.post('/api/commands/{cmd_id}/result', tags=['xe'])
def command_result(cmd_id: int, res: CommandResult, _=Depends(_check_token)):
    c = commands.set_result(cmd_id, res.status, res.message)
    if not c:
        raise HTTPException(404, 'Khong co lenh %d' % cmd_id)
    hub.publish('command', c)
    return c


# =============================================================== doc du lieu
@app.get('/api/status', tags=['doc'])
def api_status(robot_id: str = None):
    return store.status(robot_id)


def _range(frm, to, default_s):
    to = to or time.time() + 1
    return (frm if frm is not None else to - default_s), to


@app.get('/api/telemetry', tags=['doc'])
def api_telemetry(frm: float = Query(default=None, alias='from'), to: float = None, fields: str = None,
                  trip_id: int = None, limit: int = Query(default=5000, le=50000)):
    a, b = _range(frm, to, 60)
    allowed = {'ts', 'state', 'vx', 'vy', 'wz', 'lateral_error_cm', 'rpm_fl', 'rpm_fr', 'rpm_rl', 'rpm_rr', 'obstacle_min_m',
               'us1_mm', 'us2_mm', 'us3_mm', 'cpu_temp', 'fps_line', 'fps_cargo', 'battery_v', 'lift_pos', 'x_m', 'y_m', 'trip_id'}
    cols = [f for f in (fields.split(',') if fields else allowed) if f in allowed]
    if 'ts' not in cols:
        cols.insert(0, 'ts')
    where = 'trip_id = :t' if trip_id is not None else 'ts BETWEEN :a AND :b'
    return db.raw_rows('SELECT %s FROM telemetry WHERE %s ORDER BY ts LIMIT :n' % (','.join(cols), where),
                       {'a': a, 'b': b, 't': trip_id, 'n': limit})


@app.get('/api/events', tags=['doc'])
def api_events(severity: str = None, type: str = None, frm: float = Query(default=None, alias='from'), to: float = None,
               limit: int = Query(default=200, le=5000), min_severity: str = None):
    with db.session() as s:
        q = select(Event)
        if severity:
            q = q.where(Event.severity == severity.upper())
        if min_severity:
            order = ['INFO', 'WARNING', 'ERROR', 'CRITICAL']
            q = q.where(Event.severity.in_(order[order.index(min_severity.upper()):]))
        if type:
            q = q.where(Event.type == type.upper())
        if frm is not None:
            q = q.where(Event.ts >= frm)
        if to is not None:
            q = q.where(Event.ts <= to)
        return [e.model_dump() for e in s.exec(q.order_by(Event.ts.desc()).limit(limit)).all()]


@app.get('/api/orders', tags=['doc'])
def api_orders(status: str = None, zone: str = None, limit: int = Query(default=200, le=5000)):
    with db.session() as s:
        q = select(Order)
        if status:
            q = q.where(Order.status == status.upper())
        if zone:
            q = q.where(Order.zone == zone)
        return [o.model_dump() for o in s.exec(q.order_by(Order.created_ts.desc()).limit(limit)).all()]


@app.get('/api/orders/{order_id}', tags=['doc'])
def api_order(order_id: str):
    with db.session() as s:
        o = s.get(Order, order_id)
        if not o:
            raise HTTPException(404, 'Khong co don %s' % order_id)
        steps = s.exec(select(OrderStep).where(OrderStep.order_id == order_id).order_by(OrderStep.ts)).all()
        evs = s.exec(select(Event).where(Event.order_id == order_id).order_by(Event.ts)).all()
        return {'order': o.model_dump(), 'steps': [x.model_dump() for x in steps], 'events': [e.model_dump() for e in evs]}


@app.get('/photos/{name}', tags=['doc'])
def photo(name: str):
    if not re.fullmatch(r'[\w.-]+\.(jpg|jpeg|png)', name):
        raise HTTPException(404)
    p = settings.photo_dir / name
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p)


@app.get('/api/camera.jpg', tags=['doc'])
def camera_jpg():
    """Anh camera bam line moi nhat (xe ghi file cam.jpg ~5 lan/s khi dang chay). Cu hon CAMERA_MAX_AGE_S -> 404 (offline),
    KHONG tra anh cu de giao dien khong hien anh cu nhu dang truc tiep."""
    p = settings.camera_jpg
    try:                                                    # bao "co nguoi dang xem" -> pi/cam_preview.py mo camera khi xe ranh
        dm = p.with_name(p.name + '.demand')
        dm.touch(exist_ok=True)
        os.utime(dm, None)
    except OSError:
        pass
    try:
        age = time.time() - p.stat().st_mtime
    except OSError:
        raise HTTPException(404, 'camera offline')
    if age > settings.camera_max_age_s:
        raise HTTPException(404, 'camera offline (anh cu %.0f s)' % age)
    return FileResponse(p, media_type='image/jpeg', headers={'Cache-Control': 'no-store', 'X-Frame-Age-S': '%.2f' % age})


def _cam2_paths():
    """Camera 2 (Pi Camera Module 3 + YOLO, pi/cam2_person.py) ghi canh cam.jpg: cam2.jpg, cam2.json."""
    d = settings.camera_jpg.parent
    return d / 'cam2.jpg', d / 'cam2.json'


@app.get('/api/cam2.jpg', tags=['doc'])
def cam2_jpg():
    """Anh Camera 2 da ve khung YOLO. Cham cam2.jpg.demand -> cam2_person.py bat camera + YOLO khi co nguoi xem."""
    p, _ = _cam2_paths()
    try:
        dm = p.with_name(p.name + '.demand')
        dm.touch(exist_ok=True)
        os.utime(dm, None)
    except OSError:
        pass
    try:
        age = time.time() - p.stat().st_mtime
    except OSError:
        raise HTTPException(404, 'camera 2 offline')
    if age > settings.camera_max_age_s:
        raise HTTPException(404, 'camera 2 offline (anh cu %.0f s)' % age)
    return FileResponse(p, media_type='image/jpeg', headers={'Cache-Control': 'no-store', 'X-Frame-Age-S': '%.2f' % age})


@app.get('/api/cam2', tags=['doc'])
def cam2_info():
    """Ket qua YOLO moi nhat: so nguoi, cac doi tuong, FPS, thoi gian suy luan. Cu / khong co -> online=false."""
    _, j = _cam2_paths()
    try:
        d = json.loads(j.read_text())
    except (OSError, ValueError):
        return {'online': False}
    age = time.time() - float(d.get('ts', 0))
    d.update(online=age <= settings.camera_max_age_s, age_s=round(age, 2))
    return d


@app.get('/api/lift', tags=['doc'])
def api_lift(limit: int = Query(default=200, le=5000)):
    with db.session() as s:
        return [x.model_dump() for x in s.exec(select(LiftLog).order_by(LiftLog.ts.desc()).limit(limit)).all()]


@app.get('/api/stations', tags=['doc'])
def api_stations():
    """Tram doc tu station_map.yaml (khong hard-code) + so do sa ban layout.yaml."""
    st = {}
    try:
        st = yaml.safe_load(open(settings.station_map))
    except Exception as ex:
        st = {'error': 'khong doc duoc %s: %s' % (settings.station_map, ex)}
    lay = {}
    if (BASE_DIR / 'layout.yaml').exists():
        lay = yaml.safe_load(open(BASE_DIR / 'layout.yaml'))
    return {'stations': st.get('stations', []), 'cargo_routing': st.get('cargo_routing', {}), 'layout': lay,
            'error': st.get('error')}


# =============================================================== so do kho (bang ma ArUco cua xe)
def _map_http(ex: 'warehouse_map.MapError'):
    raise HTTPException(ex.status, {'message': ex.msg, 'problems': ex.problems} if ex.problems else ex.msg)


@app.get('/api/map', tags=['so do kho'])
def api_map(user=Depends(auth.require_user)):
    """Bang ma ArUco dang dung tren xe + ket qua kiem tra + ID con trong."""
    try:
        d, text, mtime = warehouse_map.load()
    except warehouse_map.MapError as ex:
        _map_http(ex)
    except yaml.YAMLError as ex:
        raise HTTPException(422, 'station_map.yaml khong doc duoc: %s' % ex)
    probs, warns, checker = warehouse_map.check(d)
    return {'map': d, 'yaml': text, 'mtime': mtime, 'path': str(warehouse_map.map_path()), 'problems': probs,
            'warnings': warns, 'checker': checker, 'free_ids': warehouse_map.free_ids(d),
            'robot_busy': warehouse_map.robot_busy(store.status()), 'can_edit': user['role'] == 'admin'}


@app.post('/api/map/check', tags=['so do kho'])
def api_map_check(body: dict, user=Depends(auth.require_user)):
    d = warehouse_map._clean(body.get('map') or {})
    probs, warns, checker = warehouse_map.check(d)
    return {'problems': probs, 'warnings': warns, 'checker': checker, 'yaml': warehouse_map.dump(d),
            'free_ids': warehouse_map.free_ids(d)}


@app.put('/api/map', tags=['so do kho'])
def api_map_save(body: dict, admin=Depends(auth.require_admin)):
    """Chi admin. Tu choi khi xe dang chay chuyen / bang ma loi / file vua bi sua noi khac."""
    try:
        res = warehouse_map.save(body.get('map') or {}, admin['username'], body.get('base_mtime'), store.status())
    except warehouse_map.MapError as ex:
        _map_http(ex)
    with db.session() as s:
        s.add(Event(robot_id=settings.robot_id, ts=time.time(), type='MAP_SAVED', severity='INFO',
                    message='%s luu so do kho (ban cu: %s)' % (admin['username'], res['backup']),
                    data_json=json.dumps({'backup': res['backup']})))
        s.commit()
    return res


@app.get('/api/map/backups', tags=['so do kho'])
def api_map_backups(admin=Depends(auth.require_admin)):
    return warehouse_map.backups()


@app.get('/api/map/backups/{name}', tags=['so do kho'])
def api_map_backup(name: str, admin=Depends(auth.require_admin)):
    """Doc 1 ban sao luu (de nap vao trinh sua roi bam Luu = khoi phuc)."""
    try:
        return {'map': warehouse_map.read_backup(name)}
    except warehouse_map.MapError as ex:
        _map_http(ex)


@app.get('/api/metrics/summary', tags=['danh gia'])
def api_metrics(frm: float = Query(default=None, alias='from'), to: float = None):
    s = metrics.summary(frm, to)
    s['firebase'] = fb.info()
    return s


@app.get('/api/metrics/evaluation', tags=['danh gia'])
def api_evaluation(frm: float = Query(default=None, alias='from'), to: float = None):
    s = metrics.summary(frm, to)
    s['firebase'] = fb.info()
    return metrics.evaluation(s)


# =============================================================== danh gia: nhap tay + xuat
@app.post('/api/measurements/stop', tags=['danh gia'])
def add_stop_measurement(m: StopMeasurementIn, user=Depends(auth.require_user)):
    with db.session() as s:
        x = StopMeasurement(ts=time.time(), station=m.station, error_mm=m.error_mm, note=m.note, username=user['username'])
        s.add(x)
        s.commit()
        s.refresh(x)
        return x.model_dump()


@app.get('/api/measurements/stop', tags=['danh gia'])
def list_stop_measurements(limit: int = 500):
    with db.session() as s:
        return [x.model_dump() for x in s.exec(select(StopMeasurement).order_by(StopMeasurement.ts.desc()).limit(limit)).all()]


EXPORTS = {
    'telemetry': 'SELECT * FROM telemetry WHERE ts BETWEEN :a AND :b ORDER BY ts',
    'events': 'SELECT * FROM event WHERE ts BETWEEN :a AND :b ORDER BY ts',
    'orders': 'SELECT * FROM "order" WHERE created_ts BETWEEN :a AND :b ORDER BY created_ts',
    'lift': 'SELECT * FROM liftlog WHERE ts BETWEEN :a AND :b ORDER BY ts',
    'commands': 'SELECT * FROM command WHERE ts BETWEEN :a AND :b ORDER BY ts',
    'stop_measurements': 'SELECT * FROM stopmeasurement WHERE ts BETWEEN :a AND :b ORDER BY ts',
}


def _csv(name, a, b):
    if name == 'metrics':
        rows = metrics.evaluation(dict(metrics.summary(a, b), firebase=fb.info()))
    else:
        rows = db.raw_rows(EXPORTS[name], {'a': a, 'b': b})
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return buf.getvalue()


@app.get('/api/export/{name}.csv', tags=['danh gia'])
def export_csv(name: str, frm: float = Query(default=None, alias='from'), to: float = None):
    if name not in EXPORTS and name != 'metrics':
        raise HTTPException(404, 'Khong co bang %s' % name)
    a, b = frm or 0.0, to or time.time() + 1
    return StreamingResponse(iter([_csv(name, a, b)]), media_type='text/csv',
                             headers={'Content-Disposition': 'attachment; filename="%s.csv"' % name})


@app.post('/api/report/export_all', tags=['danh gia'])
def export_all(user=Depends(auth.require_user)):
    """Ghi tat ca CSV vao report_assets/<ngay-gio>/ cho bao cao."""
    d = settings.report_dir / time.strftime('%Y%m%d_%H%M%S')
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for name in list(EXPORTS) + ['metrics']:
        p = d / ('%s.csv' % name)
        p.write_text(_csv(name, 0.0, time.time() + 1), encoding='utf-8')
        out.append(str(p.relative_to(BASE_DIR)))
    return {'files': out}


@app.post('/api/report/png', tags=['danh gia'])
async def save_png(request: Request, user=Depends(auth.require_user)):
    """Luu anh bieu do (trinh duyet gui data URL PNG) vao report_assets/charts/."""
    d = await request.json()
    name = re.sub(r'[^\w-]', '_', str(d.get('name', 'chart')))[:60]
    m = re.match(r'data:image/png;base64,(.+)', str(d.get('data_url', '')))
    if not m:
        raise HTTPException(422, 'data_url phai la PNG base64')
    p = settings.report_dir / 'charts' / ('%s_%s.png' % (name, time.strftime('%Y%m%d_%H%M%S')))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(base64.b64decode(m.group(1)))
    return {'file': str(p.relative_to(BASE_DIR))}


# =============================================================== lenh (can dang nhap)
@app.post('/api/commands', tags=['dieu khien'])
def send_command(c: CommandIn, user=Depends(auth.require_user)):
    """Gui YEU CAU toi xe. Xe tu kiem tra an toan va tra ACCEPTED/REJECTED. Nut STOP KHONG thay the E-stop phan cung."""
    rec = commands.create(user['username'], c.command, c.params)
    hub.publish('command', rec)
    return rec


@app.post('/api/teleop', tags=['dieu khien'])
def teleop_set(c: TeleopIn, user=Depends(auth.require_user)):
    """Lai tay: lenh toc do moi nhat (trinh duyet gui ~10 Hz). Xe chi chay khi chuong trinh lai tay dang bat (TELEOP_START)."""
    d = teleop.set_cmd(c.vx, c.vy, c.wz, c.speed, user['username'])
    return {'ok': True, 'seq': d['seq']}


@app.post('/api/teleop/lift', tags=['dieu khien'])
def teleop_lift(c: TeleopLiftIn, user=Depends(auth.require_user)):
    """Nang/ha luc dang LAI TAY (chuong trinh lai tay giu cong STM32). Xe tu kiem tra: banh dung yen, khong vuot gioi han."""
    return {'ok': True, 'id': teleop.request_lift(c.action, c.amount, user['username'])}


@app.post('/api/teleop/stop', tags=['dieu khien'])
def teleop_stop(user=Depends(auth.require_user)):
    teleop.stop(user['username'])
    return {'ok': True}


@app.get('/api/teleop/cmd', tags=['xe'])
def teleop_cmd(_=Depends(_check_token)):
    """pi/teleop_web.py doc ~20 Hz. age_s > 0.3 -> xe dung."""
    return teleop.get()


@app.get('/api/commands', tags=['dieu khien'])
def list_commands(limit: int = 100, user=Depends(auth.require_user)):
    return commands.recent(limit)


@app.get('/api/commands/{cmd_id}', tags=['dieu khien'])
def get_command(cmd_id: int, user=Depends(auth.require_user)):
    c = commands.get(cmd_id)
    if not c:
        raise HTTPException(404)
    return c


# =============================================================== dang nhap / nguoi dung
@app.post('/api/login', tags=['tai khoan'])
def login(body: LoginIn, response: Response):
    u = auth.authenticate(body.username, body.password)
    if not u:
        raise HTTPException(401, 'Sai ten dang nhap hoac mat khau')
    response.set_cookie(auth.COOKIE, auth.make_token(u), httponly=True, samesite='lax', max_age=settings.session_timeout_min * 60)
    return u


@app.post('/api/logout', tags=['tai khoan'])
def logout(response: Response):
    response.delete_cookie(auth.COOKIE)
    return {'ok': True}


@app.get('/api/me', tags=['tai khoan'])
def me(request: Request):
    u = auth.current_user(request)
    return u or JSONResponse(status_code=401, content={'detail': 'chua dang nhap', 'need_setup': auth.user_count() == 0})


@app.post('/api/me/password', tags=['tai khoan'])
def change_password(body: PasswordIn, user=Depends(auth.require_user)):
    with db.session() as s:
        u = s.get(User, user['username'])
        if not auth.verify_password(body.old_password, u.password_hash):
            raise HTTPException(400, 'Mat khau cu khong dung')
        u.password_hash = auth.hash_password(body.new_password)
        s.add(u)
        s.commit()
    return {'ok': True}


@app.get('/api/users', tags=['tai khoan'])
def users(admin=Depends(auth.require_admin)):
    with db.session() as s:
        return [{'username': u.username, 'role': u.role, 'created_ts': u.created_ts} for u in s.exec(select(User)).all()]


@app.post('/api/users', tags=['tai khoan'])
def add_user(body: UserIn, admin=Depends(auth.require_admin)):
    try:
        auth.create_user(body.username, body.password, body.role)
    except ValueError as ex:
        raise HTTPException(409, str(ex))
    return {'ok': True}


@app.delete('/api/users/{username}', tags=['tai khoan'])
def del_user(username: str, admin=Depends(auth.require_admin)):
    if username == admin['username']:
        raise HTTPException(400, 'Khong tu xoa chinh minh')
    with db.session() as s:
        u = s.get(User, username)
        if u:
            s.delete(u)
            s.commit()
    return {'ok': True}


# =============================================================== he thong
_proc = psutil.Process(os.getpid())
_proc.cpu_percent(None)


@app.get('/api/system', tags=['he thong'])
def system():
    try:
        tc = psutil.sensors_temperatures().get('cpu_thermal', [None])[0]
        temp = tc.current if tc else None
    except Exception:
        temp = None
    return {'version': settings.version, 'robot_id': settings.robot_id, 'firebase': fb.info(),
            'backend': {'cpu_pct': _proc.cpu_percent(None), 'rss_mb': round(_proc.memory_info().rss / 1e6, 1),
                        'host_cpu_pct': psutil.cpu_percent(None), 'host_temp_c': temp},
            'store': {'queue': store.q.qsize(), 'written': store.written, 'dropped': store.dropped},
            'ws_clients': len(hub.clients), 'db_path': str(settings.db_path),
            'db_size_mb': round(settings.db_path.stat().st_size / 1e6, 2) if settings.db_path.exists() else 0,
            'stale_s': settings.stale_s, 'retention_days': settings.telemetry_retention_days}


POWEROFF_CMD = os.environ.get('POWEROFF_CMD', 'sudo -n /usr/sbin/poweroff').split()   # Pi: sudo NOPASSWD chi cho poweroff
POWEROFF_DELAY_S = 3.0      # tra loi web truoc, roi moi tat (de giao dien kip hien "dang tat")


@app.post('/api/system/poweroff', tags=['he thong'])
def poweroff(admin=Depends(auth.require_admin)):
    """Tat Raspberry Pi (chi admin). Tu choi khi xe dang chay chuyen. Pi tat -> STM32 mat UART -> motor dung (timeout)."""
    if warehouse_map.robot_busy(store.status()):
        raise HTTPException(409, 'Xe dang chay chuyen - dung chuyen truoc roi moi tat Pi')
    import shutil
    import subprocess
    import threading
    if not shutil.which(POWEROFF_CMD[0]):
        raise HTTPException(500, 'Khong tim thay lenh tat may: %s' % POWEROFF_CMD[0])
    with db.session() as s:
        s.add(Event(robot_id=settings.robot_id, ts=time.time(), type='PI_POWEROFF', severity='WARNING',
                    message='%s tat Pi tu dashboard' % admin['username'], data_json='{}'))
        s.commit()

    def _go():
        try:
            subprocess.Popen(POWEROFF_CMD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
    threading.Timer(POWEROFF_DELAY_S, _go).start()
    return {'ok': True, 'delay_s': POWEROFF_DELAY_S}


# =============================================================== realtime
@app.websocket('/ws/live')
async def ws_live(ws: WebSocket):
    await ws.accept()
    await hub.register(ws)
    try:
        hub.seq += 1
        await ws.send_text(json.dumps({'seq': hub.seq, 'ts': time.time(), 'kind': 'hello',
                                       'data': {'status': store.status(), 'stale_s': settings.stale_s}}))
        while True:
            await asyncio.wait_for(ws.receive_text(), timeout=60)     # client gui "ping" dinh ky
    except (WebSocketDisconnect, asyncio.TimeoutError, Exception):
        pass
    finally:
        hub.unregister(ws)


# =============================================================== trang web
@app.get('/_shot_delay', include_in_schema=False)
async def _shot_delay(ms: int = 3000):
    """Chi dung khi chup man hinh tu dong (?shot): giu su kien load de du lieu kip hien."""
    await asyncio.sleep(min(6.0, ms / 1000.0))
    return Response(status_code=204)

@app.get('/', include_in_schema=False)
def index():
    """Giao dien React (frontend/dist) neu da build; chua build -> giao dien cu."""
    if (FRONTEND / 'index.html').exists():
        return FileResponse(FRONTEND / 'index.html', headers={'Cache-Control': 'no-cache'})
    return FileResponse(STATIC / 'index.html', headers={'Cache-Control': 'no-cache'})


@app.get('/classic', include_in_schema=False)
def classic():
    """Giao dien cu (JS thuan) van dung duoc."""
    return FileResponse(STATIC / 'index.html', headers={'Cache-Control': 'no-cache'})


@app.get('/favicon.svg', include_in_schema=False)
def favicon():
    p = FRONTEND / 'favicon.svg'
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)
