#!/usr/bin/env python3
"""Xe chay theo line (den/xanh) bang camera + PD, ghi chuyen chay / su co vao SQLite, cap nhat dashboard.

    python3 line_follow.py                 # chay that (xe + camera)
    python3 line_follow.py --no-robot      # chi thu camera + nhan dien, khong dieu khien xe
    python3 line_follow.py --item A01 --src "Tram 1" --dst "Kho A"
    python3 line_follow.py --cargo 2 --item A01          # van chuyen hang loai 2: PICKUP -> ZONE_B (bang station_map.yaml v2)
    python3 line_follow.py --dest ZONE_C --return-home    # -> PICKUP -> ZONE_C -> HOME

Dung: Ctrl+C, file STOP, nut DUNG KHAN tren dashboard, hoac mat line qua lau. Xe luon tu dung neu
chuong trinh chet (STM32 dung sau 0.3 s khong co lenh).
"""
import argparse
import json
import os
import signal
import time

import cv2
import yaml

from db import AgvDB, battery_percent
from line_vision import LineDetector, ground_dist_mm
from markers import MarkerDetector
from route_map import RouteMap, RouteNavigator
from obstacle import ObstacleMonitor, clock_of
import memory_nav as MN
from cam_obstacle import CamObstacle

HERE = os.path.dirname(os.path.abspath(__file__))


def _sigterm(signum, frame):
    raise KeyboardInterrupt          # pkill / systemd stop -> chay khoi finally: dung xe + ghi ket thuc chuyen


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-robot', action='store_true')
    ap.add_argument('--item')
    ap.add_argument('--src', default='Tram xuat phat')
    ap.add_argument('--dst')
    ap.add_argument('--max-s', type=float, default=600)
    ap.add_argument('--max-dist-m', type=float, help='thi nghiem: bam line toi da N m (encoder, D hieu chinh) roi dung')
    ap.add_argument('--stop-at-station', action='store_true', help='thi nghiem TN5: toi tram dau tien thi DUNG va ket thuc chuyen (khong quay dau, khong nang) de do sai so dung bang thuoc')
    ap.add_argument('--no-detour', action='store_true', help='thi nghiem TN2: gap vat chi DUNG CHO, khong lap quy dao ne')
    ap.add_argument('--cam2', action='store_true',
                    help='camera PHU (Pi Camera Module 3, cam2_person.py): dung so do line cua no khi camera chinh mat line (FOLLOW)')
    ap.add_argument('--calib', action='store_true', help='dat xe DUNG GIUA va THANG line, do do lech camera')
    ap.add_argument('--cargo', type=int, help='loai hang -> khu theo cargo_routing trong station_map.yaml')
    ap.add_argument('--dest', help='ten tram dich (vd ZONE_C, HOME)')
    ap.add_argument('--no-pickup', action='store_true', help='khong ghe PICKUP truoc')
    ap.add_argument('--return-home', action='store_true', help='xong thi ve HOME')
    ap.add_argument('--loaded', action='store_true',
                    help='xe DA mang hang luc xuat phat (vd vua nang tay bang "lift up"): cham lai, cam ne, toi kho thi ha')
    ap.add_argument('--wait-cargo', action='store_true',
                    help='khu THU CONG: dung cho nguoi dat hang + bam "Da dat hang xong" (lenh cargo_ok) roi moi nang va chay')
    ap.add_argument('--via-manual', action='store_true',
                    help='KHU THU CONG tren tuyen (sa ban xuong ca): chay toi tram WAIT_CARGO, quay dau, CHO nguoi dat hang len THAN xe '
                         '+ bam "Da dat hang xong" (KHONG nang) -> toi kho CHO nguoi lay hang + bam "Da lay hang" -> di tiep')
    ap.add_argument('--route', help='P5 Teach & Repeat: nap/luu tuyen maps/route_<ten>.json (biet truoc duong sau vat can)')
    ap.add_argument('--no-obstacle', action='store_true', help='TAT kiem tra vat can LiDAR (chi de thu, khong dung khi demo)')
    ap.add_argument('--no-lift', action='store_true',
                    help='KHONG chay stepper: toi tram chi dung station.sim_lift_s giay (test lo trinh khi chua chot lift)')
    # ----- thi nghiem (docs/feature_fusion_experiments.md, eval/recorder.py) -----
    ap.add_argument('--method', default='M2', choices=['M1', 'M2', 'M3'],
                    help='M1 PID tho | M2 luat hien tai (mac dinh) | M3 fusion thich nghi')
    ap.add_argument('--vmax', type=int, default=None,
                    help='toc do toi da xung/s CHUNG cho M1/M2 (follow.speed) va M3 (fusion.v_max) - so sanh cong bang (TN3 S1/S2)')
    ap.add_argument('--exp', help='ghi log thi nghiem: TN1..TN6 (xem experiments.yaml) -> runs/<...>/')
    ap.add_argument('--cond', help='ma dieu kien thi nghiem (vd E1, S1, DARK)')
    ap.add_argument('--measure', action='append', default=[], help='so do tay key=value (lap lai duoc): --measure lux=520')
    ap.add_argument('--note', default='', help='ghi chu lan chay')
    ap.add_argument('--rec-images', help="tan so luu anh (Hz) hoac 'all' (mac dinh theo experiments.yaml)")
    return ap


def main(argv=None, link=None, stop_check=None, on_state=None):
    """Chay 1 chuyen bam line. Goi truc tiep (python3 line_follow.py) hoac tu main.py (Main Controller):
    link       : Stm32Link dung chung do main.py mo (None = tu mo/dong nhu cu). Link dung chung KHONG bi dong o day.
    stop_check : ham tra ve ly do dung (chuoi) hoac None - main.py kiem tra STOP / mat telemetry STM32 moi vong.
    on_state   : on_state(state, lift_action) moi khi trang thai doi (lift_action = 'LIFT_UP'/'LIFT_DOWN' khi dang nang/ha).
    Tra ve (state, result)."""
    shared = link is not None
    if not shared:
        signal.signal(signal.SIGTERM, _sigterm)
    args = build_parser().parse_args(argv)

    os.chdir(HERE)
    cfg = yaml.safe_load(open('config.yaml'))
    if args.no_detour:
        cfg.setdefault('obstacle', {})['detour_enabled'] = False
    fc, lc = cfg['follow'], cfg['line']
    if args.vmax:                                     # cung toc do toi da cho moi phuong phap
        geo_v = cfg.get('geometry', {})
        fc['speed'] = int(args.vmax)
        fc['slow_speed'] = min(fc['slow_speed'], int(args.vmax))
        cfg.setdefault('fusion', {})['v_max'] = args.vmax * 3.14159 * geo_v.get('wheel_diam_mm', 80) / geo_v.get('enc_cpr', 3960) / 1000.0
    db = AgvDB(cfg['database'])
    # ----- dashboard (Module 8): gui trang thai / su kien qua Reporter - KHONG chan vong dieu khien, backend tat van chay -----
    from reporter import Reporter, map_event
    rep = Reporter.from_config(cfg)
    DASH = {'trip': None, 'order': None, 'station': None, 'marker': None, 'obst': None, 'paused': False}
    _db_event = db.event
    REC = {'r': None}                                # bo ghi thi nghiem (tao sau khi co so chuyen)

    def _event_hook(kind, detail='', trip_id=None):
        _db_event(kind, detail, trip_id)
        if REC['r'] is not None:
            REC['r'].event(kind, detail)
        try:
            m = map_event(kind, detail)
            low = (detail or '').lower()
            if kind == 'station' and 'dung tai tram' in low:
                DASH['station'] = detail.split('tram', 1)[1].split('(')[0].strip()
            if kind == 'marker' and low.startswith('id '):
                DASH['marker'] = int(low[3:].split(':')[0])
            if kind == 'trip_end':
                return
            if m and m[0] == 'OBSTACLE_STOP':
                DASH['obst'] = (time.monotonic(), detail)          # gui sau, kem do tre tu luc phat hien toi luc banh dung
            elif m:
                rep.report_event(m[0], detail, m[1], trip_id=trip_id, order_id=DASH['order'])
            if kind == 'station' and low.startswith('xong lift'):
                act = 'LIFT_UP' if 'lift_up' in low else 'LIFT_DOWN'
                rep.report_lift(act, trip_id=trip_id, note=detail)
                if DASH['order']:
                    rep.report_order(DASH['order'], 'DELIVERING' if act == 'LIFT_UP' else 'DELIVERING', step=act, detail=detail)
        except Exception:
            pass
    db.event = _event_hook
    gcal0 = json.load(open('ground_calib.json')) if os.path.exists('ground_calib.json') else None
    det = LineDetector(lc, gcal0)

    import camlock
    try:
        cam_lock = camlock.acquire_for_trip()            # xem truoc luc ranh (cam_preview.py) nha camera cho chuyen chay
    except RuntimeError as e:
        db.event('error', str(e))
        raise SystemExit(str(e))
    cap = cv2.VideoCapture(cfg['camera']['index'], cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg['camera']['width'])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg['camera']['height'])
    cap.set(cv2.CAP_PROP_FPS, cfg['camera']['fps'])
    if not cap.isOpened():
        camlock.release(cam_lock)
        db.event('error', 'khong mo duoc camera %s' % cfg['camera']['index'])
        raise SystemExit('Khong mo duoc camera')
    # camera vua mo: vai khung dau den/toi (dang tu chinh sang) -> bo di, cho anh sang on dinh
    t_cam, prev_m, stable = time.monotonic(), None, 0
    while time.monotonic() - t_cam < 4.0:                     # cho camera tu chinh sang xong: do sang on dinh 8 khung
        ok, f = cap.read()
        if not ok:
            continue
        m = float(f.mean())
        stable = stable + 1 if (m > 30 and prev_m is not None and abs(m - prev_m) < 2.0) else 0
        prev_m = m
        if stable >= 8:
            break

    if args.calib:
        lc['center_offset'] = 0.0
        det = LineDetector(lc)
        es, an = [], []
        for _ in range(60):
            ok, f = cap.read()
            if not ok:
                continue
            rr = det.process(f)
            if rr['found']:
                es.append(rr['error']); an.append(rr['angle'])
        cap.release()
        camlock.release(cam_lock)
        if not es:
            raise SystemExit('Khong thay line de hieu chinh')
        import statistics
        print('HIEU CHINH: do lech TB %+.3f (dat center_offset: %.3f) | goc TB %+.1f do | %d khung'
              % (statistics.mean(es), statistics.mean(es), statistics.mean(an), len(es)))
        return

    if not shared and not args.no_robot:
        from stm32_link import Stm32Link
        link = Stm32Link(cfg['serial_port'])
        time.sleep(0.5)
        if not link.telem:
            db.event('link_lost', 'khong nhan duoc telemetry STM32 luc khoi dong')
            raise SystemExit('Khong nhan duoc telemetry tu STM32')

    # ----- BO NHO DUONG DI (docs/feature_line_memory.md): odometry Pi + polyline line tren san -----
    mcfg = cfg.get('memory', {})
    odo = mem = None
    geo_m = cfg.get('geometry', {})
    GEOM = {'front': float(cfg.get('obstacle', {}).get('front_extent_mm', geo_m.get('car_length_mm', 450) / 2)),
            'rear': float(geo_m.get('car_rear_mm') or geo_m.get('car_length_mm', 450) / 2),
            'half_w': geo_m.get('car_width_mm', 340) / 2.0}
    if link and mcfg.get('enabled', False) and gcal0 and gcal0.get('scale_coef'):
        odo = MN.Odometry(3.14159 * geo_m.get('wheel_diam_mm', 80) / geo_m.get('enc_cpr', 3960))
        link.on_telem = lambda t: odo.update(t, time.monotonic())
        mem = MN.LineMemory(mcfg)
        if args.route and os.path.exists(os.path.join('maps', 'route_%s.json' % args.route)):
            print('nap tuyen %s: %d diem' % (args.route, mem.load(os.path.join('maps', 'route_%s.json' % args.route), time.monotonic())), flush=True)
    elif mcfg.get('enabled', False):
        print('bo nho duong: TAT (can ground_calib.json co scale_coef)', flush=True)

    # ----- SENSOR FUSION (docs/feature_fusion_experiments.md): M3 thay bam line o FOLLOW; c ghi log cho moi phuong phap -----
    fus = None
    fus_last_frame = -9
    fus_lost_t = None
    fus_loss_enc, fus_loss_end, fus_coast_ok = None, False, False
    if args.method == 'M3' and (odo is None or not gcal0):
        raise SystemExit('--method M3 can odometry + ground_calib (memory.enabled: true va co ground_calib.json)')
    if args.method == 'M3' or args.exp:
        from fusion.onboard import OnboardFusion
        fus = OnboardFusion(cfg, args.method, gcal0, 3.14159 * geo_m.get('wheel_diam_mm', 80) / geo_m.get('enc_cpr', 3960),
                            geo_m.get('lxly_mm', 274))

    # ----- LiDAR vat can (kit Module 5): bat -> phai co du lieu + da cau hinh huong lap, khong thi khong chay -----
    oc = cfg.get('obstacle', {})
    lid = om = None
    if link and oc.get('enabled') and not args.no_obstacle:
        from lidar import Lidar
        geo_ = cfg.get('geometry', {})
        om = ObstacleMonitor(oc, geo_.get('car_length_mm', 450), geo_.get('car_width_mm', 340), geo_.get('car_rear_mm'))
        if not om.ready:
            raise SystemExit('obstacle: chua do thong so lap LiDAR: %s (config.yaml)' % ', '.join(om.missing))
        lid = Lidar(cfg['lidar']['port'], cfg['lidar']['baud']).start()
        if not lid.wait_ready(oc.get('lidar_wait_s', 3.0), oc.get('lidar_retries', 3), log=lambda m: print(m, flush=True)):
            lid.close()
            db.event('error', 'LiDAR khong co du lieu luc khoi dong (da thu mo lai %d lan) -> khong chay' % oc.get('lidar_retries', 3))
            raise SystemExit('LiDAR khong co vong quet - kiem tra day / LiDAR co quay khong')

    # ----- camera phat hien vat can (bu cho LiDAR: vat den / bong / thap). Can hieu chinh mat san -----
    coc = cfg.get('cam_obstacle', {})
    co = None
    if coc.get('enabled') and not args.no_obstacle and gcal0:
        geo_ = cfg.get('geometry', {})
        co = CamObstacle(coc, gcal0, geo_.get('car_width_mm', 340), geo_.get('car_length_mm', 450))
        co.front = max(co.front, oc.get('front_extent_mm', co.front))   # khoang cach vat can tinh tu vo LiDAR (nho ra truoc)

    # ----- nhiem vu van chuyen (TRANSPORT) -----
    try:
        rm = RouteMap('station_map.yaml')                  # tu kiem tra loi bang ma, sai -> khong chay
    except ValueError as e:
        raise SystemExit(str(e))
    sc, lift_cfg = cfg.get('station', {}), cfg.get('lift', {})
    geo = cfg.get('geometry', {})
    cps_per_m_s = geo.get('enc_cpr', 3960) / (3.14159 * geo.get('wheel_diam_mm', 80) / 1000.0)
    plan = []
    if args.cargo is not None or args.dest:
        try:
            # khu thu cong: hang da do nguoi dat len xe -> khong ghe PICKUP (tranh nang 2 lan)
            via = None
            if args.via_manual:
                via = rm.manual_station()
                if via is None:
                    raise ValueError('--via-manual: station_map.yaml khong co tram action WAIT_CARGO (khu thu cong)')
            plan = rm.plan(cargo_type=args.cargo, dest=args.dest, pickup=not (args.no_pickup or args.wait_cargo),
                           return_home=args.return_home, via=via)
        except ValueError as e:
            raise SystemExit(str(e))
    if args.via_manual and args.wait_cargo:
        raise SystemExit('--via-manual va --wait-cargo khong dung chung (xe dang dung san o quay thi dung --wait-cargo)')
    if (args.wait_cargo or args.via_manual) and len(plan) < 2 - bool(args.wait_cargo):
        raise SystemExit('khu thu cong can kho dich: --cargo N hoac --dest ZONE_x')
    if args.wait_cargo and not plan:
        raise SystemExit('--wait-cargo can kho dich: --cargo N hoac --dest ZONE_x')
    gc_ = gcal0 if gcal0 and gcal0.get('coef') else None
    trig_m = float(ground_dist_mm(gc_, sc.get('marker_trigger_y', 0.8))) / 1000.0 if gc_ else 0.0

    def stop_extra_m(st):
        # khong thay ma tram: dung o cho tam xe SE dung neu thay ma (= chay them stop_offset sau khi ma o trigger_y)
        # co the AM (vd PICKUP 250 - 350 = -0.10 m: tam xe dung TRUOC ma 10 cm). Truoc day ep >= 0 -> mat dau ma thi dung lo 10 cm
        return (st.get('stop_offset_mm') or sc.get('stop_offset_mm', 250)) / 1000.0 - trig_m
    nav = RouteNavigator(rm, plan, lambda v: v * cps_per_m_s, stop_extra_m=stop_extra_m) if plan else None
    if nav is not None:
        nav.home_by_memory = odo is not None and cfg.get('station', {}).get('home_by_memory', True)
    stations = rm.station_by_id
    steps = [(int(rm.stations[n]['id']), rm.stations[n]['action']) for n in plan]
    if any(a in ('LIFT_UP', 'LIFT_DOWN') for _, a in steps) and not (lift_cfg.get('up_mm') or lift_cfg.get('up_s')) and not args.no_lift:
        raise SystemExit('Nhiem vu co nang/ha nhung lift.up_mm trong config.yaml CHUA DAT (null). '
                         'Do hanh trinh cang nang can thiet (mm) roi dien vao - khong doan.')
    mk = MarkerDetector(cfg['aruco'])

    dst = args.dst
    if args.item and not dst:
        it = db.item(args.item)
        dst = it['warehouse'] if it else None
    if steps and not dst:
        dst = stations[steps[-1][0]]['name']
    if args.wait_cargo and args.src == 'Tram xuat phat':
        args.src = 'Khu thu cong'
    elif steps and args.src == 'Tram xuat phat':
        args.src = stations[steps[0][0]]['name']
    # --method: M1 PID tho (mat line = dung) | M2 luat hien tai | M3 fusion thich nghi (pi/fusion/, chi thay bam line FOLLOW)
    rec = None
    if args.exp:
        from eval.recorder import RunRecorder, load_experiments, parse_measures
        excfg = load_experiments(os.path.join(HERE, 'experiments.yaml'))
        if not args.cond:
            raise SystemExit('--exp can --cond (ma dieu kien, xem experiments.yaml)')
        ex_ = excfg['experiments'].get(args.exp, {})
        ihz = args.rec_images or ex_.get('images') or excfg.get('image_hz', 10)
        try:
            rec = RunRecorder(os.path.join(HERE, excfg.get('runs_dir', 'runs')), args.exp, args.cond, args.method,
                              measures=parse_measures(args.measure), note=args.note,
                              image_hz=ihz if ihz == 'all' else float(ihz), queue_max=excfg.get('queue_max', 400),
                              copy_files=('config.yaml', 'ground_calib.json', 'station_map.yaml'),
                              extra_meta={'argv': list(argv) if argv is not None else None}, check=excfg)
        except ValueError as e:
            raise SystemExit(str(e))
        print('ghi thi nghiem: %s' % rec.dir, flush=True)
    trip = db.start_trip(args.item, args.src, dst)
    if rec is not None:
        rec.meta['trip_id'] = trip
        REC['r'] = rec
    DASH['trip'] = trip
    if steps:
        DASH['order'] = 'T%04d' % trip
        rep.report_order(DASH['order'], 'PENDING' if (args.wait_cargo or args.via_manual) else ('PICKING' if plan and plan[0] == 'PICKUP' else 'DELIVERING'),
                         cargo_type=args.cargo, zone=dst, trip_id=trip, qr_code=args.item,
                         step='WAITING_CARGO' if args.wait_cargo else 'MISSION_START',
                         detail=('KHU THU CONG (cho dat hang) -> ' if args.wait_cargo else '') + ' -> '.join(plan))
    if steps:
        db.event('info', 'nhiem vu%s: ' % ((' hang loai %d' % args.cargo) if args.cargo is not None else '') +
                 ' -> '.join('%s(%d) %s' % (stations[i]['name'], i, a) for i, a in steps), trip)
    if not shared and os.path.exists('STOP'):      # chay tu main.py: main.py giu trang thai STOP, khong tu xoa o day
        os.remove('STOP')

    # ----- tu ghi video moi chuyen -----
    vw, vraw, vc = None, None, cfg.get('video', {})
    if vc.get('record', True):
        os.makedirs(vc.get('dir', 'videos'), exist_ok=True)
        old = sorted(f for f in os.listdir(vc.get('dir', 'videos')) if f.endswith('.avi'))
        for f in old[:max(0, len(old) - vc.get('keep', 20) + 1)]:
            os.remove(os.path.join(vc.get('dir', 'videos'), f))
        vpath = os.path.join(vc.get('dir', 'videos'), 'trip_%04d.avi' % trip)
        vw = cv2.VideoWriter(vpath, cv2.VideoWriter_fourcc(*'MJPG'), 30,
                             (cfg['camera']['width'], cfg['camera']['height']))
        os.makedirs(os.path.join(vc.get('dir', 'videos'), 'raw'), exist_ok=True)
        vraw = cv2.VideoWriter(os.path.join(vc.get('dir', 'videos'), 'raw', 'trip_%04d_raw.avi' % trip), cv2.VideoWriter_fourcc(*'MJPG'), 30,
                               (cfg['camera']['width'], cfg['camera']['height'])) if vc.get('record_raw', True) else None
        print('ghi video: %s' % vpath, flush=True)

    state, result = 'FOLLOW_LINE', 'ok'
    last_err, last_t, lost_since = 0.0, time.monotonic(), None
    d_f, trend, turn_dir, confirm = 0.0, 0.0, 1, 0
    last_dbg = None
    mode, t_mode = 'START', time.monotonic()            # START | FOLLOW | APPROACH | TURN | SEARCH
    if args.wait_cargo:
        mode = 'WAIT_CARGO'                             # khu thu cong: dung yen cho hang truoc khi START
    corner_gone, corner_max_y, h_start, h_prev, turned = 0, 0.0, None, None, 0.0
    enc_c0 = enc_gone = None
    # bang "hang anh -> khoang cach that toi tam xe" (ground_calib.py). Co -> dung nga re dung tam theo do dac
    gcal = json.load(open('ground_calib.json')) if os.path.exists('ground_calib.json') else None
    target_cnt = None                              # encoder TB (xung) tai do tam xe nam tren nga re

    def enc_mean():
        return sum(link.telem['enc']) / 4.0

    def gated_target(old, y):
        """Cap nhat diem dung theo lan thay moi CHI KHI gan uoc luong cu (< corner_gate_mm). Mot line ngang
        nhay ra xa hon han (vd canh doi dien cua duong hinh chu nhat) la line KHAC -> bo qua."""
        new = corner_target(y)
        if old is None or abs(new - old) * mm_per_count <= fc.get('corner_gate_mm', 120):
            return new, True
        return old, False

    def corner_target(y):
        """Diem dich (xung encoder) = vi tri hien tai + khoang cach tu tam xe toi nga re do bang camera."""
        from line_vision import ground_dist_mm
        d = float(ground_dist_mm(gcal, min(y, 1.0)))
        return enc_mean() + max(0.0, d) / mm_per_count
    i_err = 0.0
    votes = 0.0                                    # bau chon huong re qua nhieu khung (+ trai / - phai)
    step_i, loaded, st_id, st_max_y, st_gone, st_cmd_t, st_busy_seen = 0, False, None, 0.0, 0, None, False
    if args.loaded:
        loaded = True                              # da nang hang truoc khi chay (lift up rieng)
    st_pending = None                              # (id tram, quang trav_m phai dung): thay ma tram luc dang VAT_CAN/ne -> nho lai
    st_creep_mm = None                             # ST_CREEP: quang chay them (None = stop_offset_mm cua tram)
    st_turn_for, st_pre_done = None, None          # tram 'before: UTURN': dang xoay cho tram nay / da xoay xong cho tram nay
    back_target, back_last = 0.0, False            # 'after_back_mm': quang lui; lui xong la het nhiem vu?
    cg = {'phase': 'wait', 't': time.monotonic(), 'ok': False, 'cmd_t': None, 'busy': False, 'why': None}   # --wait-cargo
    # --via-manual: cho tai TRAM (WAIT_CARGO = cho dat hang, WAIT_UNLOAD = cho lay hang o kho khi hang tren than xe)
    sw = {'act': None, 'phase': None, 't': 0.0, 'ok': False, 'why': None, 'base': None}
    manual_cargo = False                           # hang do nguoi dat len THAN xe (khong nang) -> toi kho khong ha, cho nguoi lay
    # 14/12 (user): CHO HANG O VI TRI THAP - PICKUP nang xong tien ra carry_out_mm roi HA (trong tam thap, chay on dinh);
    # toi kho: gap MA BAO TRUOC -> dung, NANG lai -> vao tram -> LIFT_DOWN nhu cu. lift.carry_low: false = cach cu.
    carry_on = bool(lift_cfg.get('carry_low', False))
    carry = {'low': False, 'lower_at_m': None, 'up': None, 'cmd_t': None, 'ret': None, 'why': ''}

    def st_act(sid):
        a = stations[sid]['action']
        if a == 'LIFT_DOWN' and manual_cargo:
            return 'WAIT_UNLOAD'                       # khong co nang thi khong ha: cho nguoi lay hang
        return a
    speed_cap = nav.speed_cps if nav else None    # gioi han toc do tu ma ArUco (FAST/NORMAL/SLOW)
    turn_hint, hint_until_m = 0, 0.0              # ma re / nga re bao truoc huong (+1 trai, -1 phai, 2 quay dau)
    straight_until_m = -1.0                       # nga re "di thang": bo qua nga cua trong quang nay
    wait_until = 0.0
    straight_hold = False
    st_blind_enc = None                            # STATION mat line: encoder luc bat dau di thang mu
    st_blind_logged = None
    st_mark_m = None                               # vi tri ma tram (trav_m) luc thay -> du phong khi mat dau ma
    dock_v = None                                  # VAO TRAM: toc do chi GIAM, khong tang lai (truoc: 837 -> 1000 -> dung = giat)
    turn_end_t = -9.0                              # luc vua xoay xong (goc / quay dau): han che be lai ngay sau do
    back_extra = 0.0                               # lui THEM de du cho quay dau (sau khi tha hang, con tram tiep)

    def home_dir():
        """Ve HOME theo BO NHO DUONG (odometry, goc = diem xuat phat): +1 trai / -1 phai / 0 thang / None (sau lung / khong co odo)."""
        import math
        if odo is None:
            return None
        x, y, th = odo.pose
        if math.hypot(x, y) < 200:
            return 0
        a = (math.atan2(-y, -x) - th + math.pi) % (2 * math.pi) - math.pi
        d = math.degrees(a)
        if abs(d) <= sc.get('home_straight_deg', 45):
            return 0
        if abs(d) >= 135:
            return None
        return 1 if d > 0 else -1
    dock_blind_enc = None                          # vao tram: mat line truoc ma tram -> di thang tu day
    dock_sid = None                                # dang VAO TRAM nay (tu ma bao truoc toi khi xong tram): KHONG NE, chi dung cho
    ignored_far = False
    start_ok, s_start = 0, 0.0
    rot_blocked, rot_hold, t_rot = False, False, 0.0                     # xuat phat: so khung lien tiep thay line; quang da di luc bat dau bam
    ob = {'zone': 'CLEAR', 'front_mm': None, 'left_free': False, 'right_free': False}
    ob_scan_t, ob_prev_mode, ob_side, ob_lat0, ob_pass0, ob_clear_n, ob_stale_logged = 0.0, 'FOLLOW', 0, 0.0, None, 0, False
    ob_need = oc.get('detour_mm', 350)
    cst = {'zone': 'CLEAR', 'front_mm': None}
    ob_by_cam = False                              # vat chi CAMERA thay (LiDAR khong thay) -> vuot theo quang an toan
    free_n = {1: 0, -1: 0}                         # so vong quet LIEN TIEP ben trai(+1)/phai(-1) trong (loc nhay)
    ob_last_scan_free = 0.0
    blocked_n = 0                                  # dang ne: so khung lien tiep ben ne bi chan
    ob_noroom_logged = False
    ob_base_lat = None                             # vi tri ngang (mm) cua tuyen luc gap vat; None = dang tren tuyen
    ob_gone_at = None                              # quang (mm) luc vat khuat khoi tam LiDAR khi dang vuot
    ob_theta = 90.0                                # goc ne: 45 = cheo 10 gio 30, 90 = ngang 9 gio
    # ---- bo nho duong ----
    pose_log, frame_i = [], 0                      # (khung, t, x, y, th, mode) -> csv + hinh bao cao
    dplan, dplans, plan_try_t, plan_why = None, [], 0.0, ''
    mem_s0, rj_s0, ob_path_t, ob_path_n, force_block, ob_on_path = 0.0, 0.0, 0.0, 0, False, False
    rejoin_marks, drift_seen = [], []
    PURSUIT = dict(lookahead=mcfg.get('pursuit_lookahead_mm', 150), k_head=mcfg.get('heading_k', 1.5),
                   lxly=cfg.get('geometry', {}).get('lxly_mm', 274))

    def pursue(path_fn, s_c, speed_mm_s):
        return MN.pursuit_cmd(odo.pose, path_fn, s_c, PURSUIT['lookahead'], speed_mm_s, PURSUIT['k_head'],
                              PURSUIT['lxly'], mm_per_count, fc['max_wz'])

    def mem_s(ref=None):
        ref = ref if ref is not None else mem
        pr = ref.project(*odo.pose[:2]) if (ref is not None and len(ref.nodes) >= 2) else None
        return None if pr is None else pr[1]
    mem_ref = None                                 # ban dong bang cua bo nho khi bam bo nho (MEMORY)
    path_mute_until = 0.0                          # tam tat phat hien vat TREN DUONG (xa) toi thoi diem nay
    look_dir, look_h0, look_hp, look_turned, look_dir_n = 1, 0.0, 0.0, 0.0, 0   # xoay nhin quanh khi thay cuoi line (goc nhon?)
    look_last_t, look_from_stop = -99.0, False
    tel_t, tel_period, max_vx = 0.0, 1.0 / cfg.get('database_telemetry_hz', 2.0), 0.0
    dash_t = 0.0
    RUN_KEY = time.strftime('%Y%m%d-%H%M%S')
    end_resume = 0

    def path_blocked(vx_, vy_, wz_, extra_pts=()):
        """An toan khi ne/nhap lai: du doan vi tri than xe sau exec_predict_s; co diem LiDAR (hien tai + vat da ghi) -> chan."""
        import math
        if om is None:
            return False
        if lid.age() > oc.get('scan_timeout_s', 0.5):
            return True
        pc = odo.pose
        T = mcfg.get('exec_predict_s', 0.4)
        k = mm_per_count * T
        c, s_ = math.cos(pc[2]), math.sin(pc[2])
        pred = (pc[0] + (vx_ * c - vy_ * s_) * k, pc[1] + (vx_ * s_ + vy_ * c) * k, pc[2] + wz_ * mm_per_count / PURSUIT['lxly'] * T)
        ps = odo.pose_at(ob_scan_t)
        pts = [MN.to_odom(ps, x, y) for x, y in ob.get('points', []) if abs(x) < 1500 and abs(y) < 1200] + list(extra_pts)
        mg = mcfg.get('exec_margin_mm', 25)
        return MN.footprint_hit(pred, pts, GEOM['front'], GEOM['rear'], GEOM['half_w'], mg)

    def clock_txt(side, theta):
        h = (12 - theta / 30.0) if side > 0 else (theta / 30.0)
        hh, half = int(h + 1e-6) % 12 or 12, (h % 1) >= 0.25
        return '%d gio%s' % (hh, ' 30' if half else '')
    # LiDAR (mui xe) mat dau vat khi vat con ngang ~ x = gone_x_mm (vung mu sau lung LiDAR) -> con chay them toi khi qua duoi xe
    tail_clear_mm = cfg.get('geometry', {}).get('car_rear_mm', 225) + oc.get('gone_x_mm', 150) + oc.get('tail_margin_mm', 100)
    cv = {}                                        # ne CONG: s0, D (mm, + trai), S1 (ra), S3 (ve), pha

    def diag_theta(front_mm, need):
        """Goc ne (do, tinh tu huong 12 gio): 45 = 10 gio 30 (cheo), 90 = 9 gio (ngang). Cang nhieu cho phia truoc -> cang cheo."""
        import math
        room = (front_mm if front_mm is not None else 0.0) - oc.get('diag_front_margin_mm', 80)
        if room <= 0:
            return 90.0
        return max(oc.get('diag_min_deg', 45), min(90.0, math.degrees(math.atan2(need, room))))

    def pick_side():
        """Chon ben ne (trai/phai) du cho + quang lech can. Tra ve (side, need) hoac (0, None)."""
        best_sd, best = 0, None
        for sd in ((1, -1) if oc.get('prefer_side', 'left') == 'left' else (-1, 1)):
            need = detour_need(sd)
            if need > oc.get('detour_max_mm', 700) or not om:
                continue
            free = om._side_free(ob.get('points', []), 'left' if sd > 0 else 'right', need + oc.get('side_margin_mm', 100))
            if free and free_n[sd] >= oc.get('free_scans', 12) and (best is None or need < best):
                best_sd, best = sd, need
        return best_sd, best

    def detour_need(side):
        """Vat chua biet kich thuoc: do mep vat (LiDAR) phia se ne -> quang truot can = mep vat + nua than xe + le."""
        half_w = cfg.get('geometry', {}).get('car_width_mm', 340) / 2.0
        front = cfg.get('geometry', {}).get('car_length_mm', 450) / 2.0
        ys = [y for x, y in ob.get('points', []) if front < x < front + oc.get('object_depth_mm', 700) and abs(y) < oc.get('detour_max_mm', 700) + half_w]
        if cst.get('zone') != 'CLEAR' and cst.get('left_mm') is not None:    # be rong vat do bang camera
            ys += [cst['left_mm'], cst['right_mm']]
        if not ys:
            return oc.get('detour_mm', 350)
        edge = max(ys) if side > 0 else -min(ys)           # vat lan sang phia ne bao xa (mm tu truc xe)
        return max(oc.get('detour_mm', 350), edge + half_w + oc.get('detour_margin_mm', 80))
    MOVING = ('FOLLOW', 'APPROACH', 'CREEP', 'END', 'STATION', 'ST_CREEP', 'ALIGN', 'PASS', 'REACQUIRE', 'MEMORY')

    def lateral_mm():
        """Quang truot ngang (mm, + = trai) tu encoder mecanum: vy = (-fl + rl - rr + fr)/4; enc = [M1 rr, M2 rl, M3 fr, M4 fl]."""
        e = link.telem['enc']
        return (-e[3] + e[1] - e[0] + e[2]) / 4.0 * mm_per_count

    def fwd_mm():
        return sum(link.telem['enc']) / 4.0 * mm_per_count
    uturn = False                                 # dang quay dau
    corner_seen_t, corner_seen_dir = -9.0, 0      # lan cuoi thay nga re (luoi an toan: mat line ngay sau do = re, khong phai cuoi duong) (ma 32): goc xoay toi thieu/toi da khac nga re
    e_f = None

    v_cmd, w_cmd, rem_mm = 0.0, 0.0, None         # lenh sau khi qua bo tang/giam toc

    def ramp(cur, target, up, down):
        """Gioi han toc do thay doi: tang toi da up*dt, giam toi da down*dt."""
        if abs(target) >= abs(cur) and (target >= 0) == (cur >= 0):
            step = up * dt
        else:
            step = down * dt
        return cur + max(-step, min(step, target - cur))

    def brake_mm(v):
        """Quang truot khi dung tu toc do v (xung/s): firmware ham theo gia toc wheel_accel."""
        return v * v / (2.0 * fc.get('wheel_accel', 2500)) * mm_per_count

    geo_r = cfg.get('geometry', {})
    rot_geo = dict(front=float(geo_r.get('car_length_mm', 450)) - float(geo_r.get('car_rear_mm', 210)),
                   rear=float(geo_r.get('car_rear_mm', 210)), half_w=float(geo_r.get('car_width_mm', 340)) / 2,
                   head_x=float(oc.get('mount_x_mm', 280)), head_r=max(0.0, float(oc.get('front_extent_mm', 320)) - float(oc.get('mount_x_mm', 280))))

    lj = {'p0': 0, 'want': 0, 'idle': None, 'sps': 800}   # lenh nang/ha dang chay (lift_start / lift_state)
    h_trip0 = link.telem.get('heading_deg') if (link and link.telem) else None   # huong luc xuat phat (gyro)

    def marker_rot(m):
        """Goc ma de biet xe di XUOI / NGUOC. Ma co 'reverse_by: heading' (station_map): KHONG dung goc to giay (dan xoay
        la sai - chuyen 92/93) ma so huong xe (gyro) voi luc xuat phat: lech > 90 do = da quay dau = nguoc."""
        e = rm.kind(m['id'])[1] or {}
        if e.get('reverse_by') == 'heading' and h_trip0 is not None and link and link.telem:
            d = (link.telem['heading_deg'] - h_trip0 + 180.0) % 360.0 - 180.0
            return float(e.get('forward_rot', 0)) + (180.0 if abs(d) > 90.0 else 0.0)
        return m.get('rot')

    def lift_start(up):
        """Gui 1 lenh nang/ha chuan (lift.up_s theo thoi gian, hoac up_mm). Tra ve (so buoc, mo ta)."""
        sps_l = lift_cfg.get('speed_sps', 800)
        if lift_cfg.get('up_s'):
            n = int(round(lift_cfg['up_s'] * sps_l))          # nang theo THOI GIAN (chua chot buoc vit me)
            what = '%.1f s' % lift_cfg['up_s']
        else:
            n = int(round(lift_cfg['up_mm'] * lift_cfg.get('steps_per_mm', 800)))
            what = '%.0f mm' % lift_cfg['up_mm']
        lj.update(p0=link.telem['lift_pos'], want=(n if up else -n), idle=None, sps=sps_l, last_pos=link.telem['lift_pos'])
        link.lift_move((n if up else -n) * int(lift_cfg.get('dir_sign', 1)), sps_l)
        return n, what

    def lift_state(now):
        """Lenh nang/ha dang chay: 'done' (DI DU so buoc + het ban), 'run', 'short' (het ban >= idle_fail_s ma CHUA du buoc
        -> lift bi dung giua chung). Truoc day chi dua co lift_busy: 1 mau telemetry bao 'het ban' sai -> coi la xong ->
        xe chay + gui STOP -> lift dung o 1591/4000 buoc (chuyen 89)."""
        t = link.telem
        moved = (t['lift_pos'] - lj['p0']) * int(lift_cfg.get('dir_sign', 1))
        busy = bool(t.get('lift_busy')) or t['lift_pos'] != lj.get('last_pos')   # vi tri con doi = con chay (co busy co the bao sai)
        lj['last_pos'] = t['lift_pos']
        if busy:
            lj['idle'] = None
        elif lj['idle'] is None:
            lj['idle'] = now
        if not busy and abs(moved - lj['want']) <= lift_cfg.get('pos_tol_steps', 2):
            return 'done', moved
        if not busy and lj['idle'] is not None and now - lj['idle'] >= lift_cfg.get('idle_fail_s', 0.6):
            return 'short', moved
        return 'run', moved
    end_seen_t = 0.0                               # lan cuoi thay dau mut line trong anh (cuoi duong)
    mm_per_count = 3.14159 * cfg.get('geometry', {}).get('wheel_diam_mm', 80) / cfg.get('geometry', {}).get('enc_cpr', 3960)
    t0 = time.monotonic()
    enc0 = link.telem['enc'] if link else None
    c2cfg = cfg.get('cam2', {}) or {}
    c2st = {'on': False, 'frames': 0, 't_need': 0.0}         # --cam2: dang dung camera 2? / so khung da dung
    last_bat, frames, fps = 0.0, 0, 0.0
    fps_t = time.monotonic()
    cb_state = None
    old_cmds = db.pop_commands()                    # lenh TON tu truoc chuyen (vd 'estop' cu luc khong co chuyen nao chay) -> bo
    if old_cmds:                                    # (dung khan THAT van con: file STOP kiem tra rieng moi vong)
        db.event('info', 'bo %d lenh ton tu truoc chuyen: %s' % (len(old_cmds), ', '.join(old_cmds)), trip)
    try:
        while True:
            # ----- lenh dung -----
            cmds = db.pop_commands()
            for cm in cmds:                                  # nguoi van hanh chon ben ne theo huong dong ho (xe VAN tu kiem tra an toan)
                if cm in ('ne_9', 'ne_3'):
                    oc['prefer_side'] = 'left' if cm == 'ne_9' else 'right'
                    oc['prefer_only'] = True
                    db.event('obstacle', 'nguoi van hanh chon ne ve %s' % ('9 gio (TRAI)' if cm == 'ne_9' else '3 gio (PHAI)'), trip)
            if 'pause' in cmds and not DASH['paused']:
                DASH['paused'] = True
                db.event('info', 'TAM DUNG tu dashboard', trip)
                rep.report_event('INFO', 'Tam dung tu dashboard', 'INFO', trip_id=trip, order_id=DASH['order'])
            if 'cargo_ok' in cmds:
                if mode == 'WAIT_CARGO' and cg['phase'] == 'wait':
                    cg['ok'] = True
                elif mode == 'ST_ACTION' and sw['act'] == 'WAIT_CARGO' and sw['phase'] == 'wait':
                    sw['ok'] = True
                else:
                    db.event('info', 'bo qua "da dat hang xong": xe khong o trang thai cho hang', trip)
            if 'cargo_taken' in cmds:
                if mode == 'ST_ACTION' and sw['act'] == 'WAIT_UNLOAD' and sw['phase'] == 'wait':
                    sw['ok'] = True
                else:
                    db.event('info', 'bo qua "da lay hang": xe khong o trang thai cho lay hang', trip)
            if 'resume' in cmds and DASH['paused']:
                DASH['paused'] = False
                rep.report_event('INFO', 'Chay tiep tu dashboard', 'INFO', trip_id=trip, order_id=DASH['order'])
            if 'estop' in cmds or os.path.exists('STOP'):
                state, result = 'ESTOP', 'aborted'
                db.event('estop', 'dung khan tu dashboard / file STOP', trip)
                break
            why = stop_check() if stop_check else None
            if why:
                state, result = 'ESTOP', 'aborted'
                db.event('estop', 'Main Controller dung: %s' % why, trip)
                break
            if time.monotonic() - t0 > args.max_s:
                state, result = 'TIMEOUT', 'aborted'
                db.event('info', 'het thoi gian toi da %.0f s' % args.max_s, trip)
                break
            if args.max_dist_m and link and enc0 is not None and link.telem:
                _g = cfg.get('geometry', {})
                _d = abs(sum(a - b for a, b in zip(link.telem['enc'], enc0)) / 4.0) * 3.14159265 * _g.get('wheel_diam_mm', 80) / _g.get('enc_cpr', 3960) / 1000.0
                if _d >= args.max_dist_m:
                    state, result = 'DIST_DONE', 'ok'
                    db.event('info', 'du quang duong thi nghiem %.3f m (encoder)' % _d, trip)
                    break

            if args.stop_at_station and mode == 'ST_ACTION':
                state, result = 'STATION_STOP', 'ok'
                db.event('info', 'TN5: da dung tai tram %s (--stop-at-station), ket thuc chuyen de do thuoc' % stations[st_id]['name'], trip)
                break

            ok, frame = cap.read()
            t_proc = time.perf_counter()
            if not ok:
                state, result = 'CAMERA_ERROR', 'failed'
                db.event('error', 'mat hinh camera', trip)
                break
            t_frame = time.monotonic() - mcfg.get('cam_latency_s', 0.08)
            if vraw is not None:
                vraw.write(frame)                           # anh goc, chua ve gi (de thu lai thuat toan)
            r = det.process(frame)
            frame_i += 1
            if fus is not None:
                try:
                    fus.confidence(frame, getattr(det, 'last_mask', None))
                except Exception as ex:                       # fusion loi: M3 khong chay duoc -> dung an toan o duoi
                    fus.last_c = None
                    db.event('error', 'fusion: tinh do tin cay loi %r' % ex, trip)
            c2_used = False
            if args.cam2:
                if time.monotonic() - c2st['t_need'] > 0.5:  # bao dich vu agv-cam2 giu camera bat
                    c2st['t_need'] = time.monotonic()
                    try:
                        open('cam2.need', 'w').close()
                    except OSError:
                        pass
                # CHI khi dang bam line binh thuong: khong o tram, khong vua thay nga re (goc cua chui duoi xe: xu ly nhu cu)
                if (not r['found'] and mode == 'FOLLOW' and dock_sid is None
                        and time.monotonic() - corner_seen_t >= fc.get('corner_memory_s', 1.5)):
                    c2m = cam2_line(c2cfg)
                    if c2m is not None:
                        e2 = max(-1.0, min(1.0, c2m['off_mm'] / c2cfg.get('err_scale_mm', 264.0)))
                        r = dict(r, found=True, error=e2, near_error=e2, angle=c2m['ang_deg'], corner=False, cross=False,
                                 g_offset_mm=c2m['off_mm'], g_angle=c2m['ang_deg'], g_dist_mm=None, g_pts=None)
                        c2_used = True
                        c2st['frames'] += 1
                if c2_used != c2st['on']:
                    c2st['on'] = c2_used
                    db.event('info', ('camera chinh mat line -> dung CAMERA 2 (lech %.0f mm)' % r['g_offset_mm']) if c2_used
                             else 'het dung camera 2 (tong %d khung)' % c2st['frames'], trip)
            if odo is not None:
                pose_f = odo.pose_at(t_frame)
                pose_log.append((frame_i, round(t_frame - t0, 3), round(pose_f[0], 1), round(pose_f[1], 1), round(pose_f[2], 4), mode))
                if r['found'] and r.get('g_pts') and mode not in ('TURN', 'SEARCH', 'START', 'BLOCKED', 'DEXEC', 'MEMORY'):
                    # khong ghi khi dung canh vat / dang ne (line bi vat che, nhin xien) - chi ghi khi dang tren line
                    use_corr = mcfg.get('drift_correction', True) and mode in ('FOLLOW', 'MEMORY', 'REJOIN') and not r['corner']
                    mst = mem.observe(r['g_pts'], pose_f, t_frame, conf=1.0, odo=odo if use_corr else None)
                    if mst['corr_mm']:
                        drift_seen.append(mst['corr_mm'])
            confirmed = mk.update(frame)
            mk.draw(r['debug'])
            if r['found']:
                # loc do lech (giam giat do vien line nhay tung khung)
                e_f = r['error'] if e_f is None else e_f + fc.get('err_lpf', 0.5) * (r['error'] - e_f)
                r['error'] = e_f
            else:
                e_f = None
            now = time.monotonic()
            dt = max(1e-3, now - last_t)
            last_t = now

            vx = wz = vy = 0
            force_block = False
            # VAO TRAM: tu ma bao truoc (ID 11...) toi luc dung o tram. Tram that co khung / ke: chan khung 2 ben duong,
            # mep tam hang tren cao (camera thay) -> chi xet vat NAM TRONG BE NGANG XE phia truoc, khong ne
            docking = dock_sid is not None or mode in ('STATION', 'ST_CREEP') or st_pending is not None
            if docking and mode in ('DEXEC', 'REJOIN', 'CURVE', 'DETOUR', 'PASS', 'RETURN'):
                # dang NE thi gap ma bao truoc / ma tram: vao tram CAM ne -> truoc day ket o NE_THEO_QD vx 0 (chuyen 105).
                # Huy ne, ve lai line (mecanum truot ngang) roi vao tram binh thuong
                db.event('station', 'dang ne (%s) thi toi tram -> huy ne, ve lai line' % mode, trip)
                mode, t_mode, dplan, ob_base_lat = ('ALIGN' if r['found'] else 'REACQUIRE'), now, None, None
            if om or co:
                stale = False
                if om:
                    if lid.scan_t != ob_scan_t:
                        ob_scan_t = lid.scan_t
                        ob = om.update(lid.scan, now)
                    stale = lid.age() > oc.get('scan_timeout_s', 0.5)
                    if stale and not ob_stale_logged:
                        db.event('error', 'LiDAR mat du lieu %.1f s -> coi nhu co vat can, xe dung' % lid.age(), trip)
                    ob_stale_logged = stale
                lid_zone, lid_front = ob['zone'], ob['front_mm']
                if om and ob_scan_t != ob_last_scan_free:
                    ob_last_scan_free = ob_scan_t
                    for sd in (1, -1):
                        wneed = detour_need(sd) + oc.get('side_margin_mm', 100)
                        ok_sd = om._side_free(ob.get('points', []), 'left' if sd > 0 else 'right', wneed)
                        free_n[sd] = free_n[sd] + 1 if ok_sd else 0
                if co and docking and not sc.get('dock_use_camera', False):
                    cst = {'zone': 'CLEAR', 'front_mm': None}
                elif co:
                    cst = co.update(frame, det.mask(frame), mk.last_corners)
                    # gop: canh bao NANG hon thang; khoang cach lay gan hon
                    order = ('CLEAR', 'SLOW', 'STOP')
                    if order.index(cst['zone']) > order.index(ob['zone']):
                        ob = dict(ob, zone=cst['zone'])
                    if cst['front_mm'] is not None and (ob['front_mm'] is None or cst['front_mm'] < ob['front_mm']):
                        ob = dict(ob, front_mm=cst['front_mm'])
                if (co and mode in ('APPROACH', 'CREEP') and cst.get('zone') == 'STOP' and lid_zone != 'STOP'
                        and not stale and fc.get('corner_ignore_cam', True)):
                    # dang toi NGA RE (sap xoay): vat CHI CAMERA thay (LiDAR trong) = thuong la TUONG / cua sau nga re trong goc nhin
                    # camera (chuyen 98: ket o nga 3 vi goc tuong) -> khong chan; LiDAR van bao ve
                    ob = dict(ob, zone=lid_zone, front_mm=lid_front)
                if docking and om and not stale:
                    # DANG VAO TRAM (cham): chi vat trong be ngang xe + dock_margin_mm phia truoc; dung khi < approach_stop_mm
                    # tu mui xe (tuyen: stop_mm 300). Chan khung hai ben / thanh sau cach 40 cm khong lam xe dung.
                    # 14/12 chuyen 190: dung car_width_mm 430 (hanh lang co bien) -> chan khung ZONE_A (cong ~450) lot vao khi xe lech
                    # 10-15 mm -> DOCK_BLOCKED. Vao tram dung be ngang THAT (dock_width_mm, xe 360 tinh ca banh + 10 mm moi ben)
                    hw_d = (sc.get('dock_width_mm') or cfg.get('geometry', {}).get('car_width_mm', 340)) / 2 + sc.get('dock_margin_mm', 20)
                    nose = oc.get('front_extent_mm', 320)
                    ahead = [x - nose for x, y in ob.get('points', []) if x > nose - 20 and abs(y) <= hw_d]
                    fm = max(0.0, min(ahead)) if ahead else None
                    dstop = (stations[dock_sid].get('dock_stop_mm') if dock_sid in stations else None) or sc.get('approach_stop_mm', 150)
                    zone = 'CLEAR' if fm is None else ('STOP' if fm < dstop else 'SLOW')
                    ob = dict(ob, zone=zone, front_mm=fm)
                    lid_zone, lid_front = zone, fm
                near_corner = r['corner'] or now - corner_seen_t < fc.get('corner_memory_s', 1.5) + 0.5
                if not near_corner and mem is not None and len(mem.nodes) > 5 and mode in ('FOLLOW', 'MEMORY'):
                    s_here = mem_s()
                    if s_here is not None and mem.sharpest_turn(s_here, min(mem.length(), s_here + GEOM['front'] + mcfg.get('detour_trigger_mm', 700)),
                                                              mcfg.get('sharp_window_mm', 250)) > mcfg.get('detour_max_turn_deg', 35):
                        near_corner = True                    # bo nho biet line RE phia truoc: logic goc re xu ly, khong "ne" do vat sau goc
                if near_corner and mode in ('FOLLOW', 'MEMORY'):
                    ob_path_n = 0                                 # sap re: duong khong di thang -> bo phat hien xa (vung dung 30 cm + kiem tra xoay van chay)
                elif mem is not None and om and mode in ('FOLLOW', 'MEMORY', 'BLOCKED') and ob_scan_t != ob_path_t and len(mem.nodes) > 5:
                    ob_path_t = ob_scan_t
                    pose_s = odo.pose_at(ob_scan_t)
                    trig = mcfg.get('detour_trigger_mm', 700)
                    near_pts = [MN.to_odom(pose_s, x, y) for x, y in ob.get('points', [])
                                if 0 < x < GEOM['front'] + trig + 300 and abs(y) < 900]
                    pr = mem.project(pose_s[0], pose_s[1])
                    s_lim = (pr[1] + GEOM['front'] + trig) if pr else 0.0
                    if pr and now - end_seen_t < 1.0:
                        s_lim = min(s_lim, mem.length() + 100)   # thay CUOI line / NGA RE: khong ngoai suy thang xuyen qua (tuong sau goc)
                    cl = MN.obstacle_cluster(mem, near_pts, pr[1], s_lim,
                                             GEOM['half_w'] + mcfg.get('path_band_mm', 60)) if (pr and near_pts) else None
                    ob_path_n = ob_path_n + 1 if cl else 0
                    ob_on_path = bool(cl)
                if docking:
                    ob_path_n, ob_on_path = 0, False              # vao tram: khong "ne theo quy dao" quanh chan khung
                if mem is not None and mode in ('FOLLOW', 'MEMORY') and ob_path_n >= oc.get('persist_scans', 2) and now >= path_mute_until:
                    force_block = True
                    ob_path_n = 0
                corner_rem = rem_mm if mode == 'CREEP' else (
                    (target_cnt - enc_mean()) * mm_per_count if (mode == 'APPROACH' and gcal and link and target_cnt is not None) else None)
                if (mode in ('CREEP', 'APPROACH') and now - t_mode > 0.2 and ob['zone'] == 'STOP' and not stale and corner_rem is not None
                        and corner_rem <= fc.get('corner_stop_tol_mm', 350)):
                    rem_mm = corner_rem
                    # dang toi goc (con <= corner_stop_tol_mm) ma phia TRUOC co tuong/do vat: KHONG di thang nua -> xoay luon;
                    # xe mecanum: xoay xong buoc CAN NGANG (ALIGN) tu truot ve tam line moi. Xoay co kiem tra cho trong rieng
                    db.event('info', 'toi gan tam goc (con %.0f mm), phia truoc co vat cach %.0f mm -> xoay %s luon' % (
                        rem_mm, ob['front_mm'] or -1, 'TRAI' if (votes or turn_dir) > 0 else 'PHAI'), trip)
                    mode, t_mode, confirm = 'TURN', now, 0
                    if votes:
                        turn_dir = 1 if votes > 0 else -1
                    h_start = h_prev = None
                    turned = 0.0
                elif (mode == 'FOLLOW' and ob['zone'] == 'STOP' and not stale and not force_block and link and r['found']
                      and r['g_angle'] is not None and abs(r['g_angle']) >= fc.get('stop_turn_min_deg', 20)
                      and now - look_last_t > fc.get('stop_turn_cooldown_s', 2.0)):
                    # vat THANG TRUOC (tuong / lan can) nhung LINE dang re han sang mot ben: khong can di thang - xoay theo line
                    # (che do LOOK: xoay toi khi line ve giua anh, co kiem tra cho trong khi xoay, bo doan line da di)
                    mode, t_mode, confirm = 'LOOK', now, 0
                    look_dir = 1 if r['g_angle'] < 0 else -1
                    look_hp, look_turned, look_dir_n, look_last_t, look_from_stop = link.telem['heading_deg'], 0.0, 1, now, True
                    db.event('info', 'vat thang truoc cach %.0f mm nhung line re %.0f do -> xoay %s theo line' % (
                        ob['front_mm'] or -1, r['g_angle'], 'TRAI' if look_dir > 0 else 'PHAI'), trip)
                elif (ob['zone'] == 'STOP' or stale or force_block) and mode in MOVING and mode not in ('PASS',):
                    if ob_base_lat is None and link and mem is None:
                        ob_base_lat = lateral_mm()            # vi tri ngang cua TUYEN: moi cach thoat deu phai truot ve day
                    ob_by_cam = lid_zone != 'STOP' and not stale and not force_block
                    ob_prev_mode = mode if mode not in ('REACQUIRE',) else 'FOLLOW'
                    mode, t_mode, ob_clear_n, ob_noroom_logged = 'BLOCKED', now, 0, False
                    hw = cfg.get('geometry', {}).get('car_width_mm', 340) / 2 + oc.get('corridor_margin_mm', 50)
                    pts_f = [(x, y) for x, y in ob.get('points', []) if x > 0 and abs(y) <= hw]   # vat TRONG duong di
                    nx, ny = min(pts_f, key=lambda q: q[0] ** 2 + q[1] ** 2) if pts_f else (1.0, 0.0)
                    where = ('o %s, ' % clock_of(nx, ny)) if (pts_f and not ob_by_cam) else ('o 12 gio, ' if ob_by_cam else '')
                    db.event('obstacle', 'VAT CAN %scach mui xe %s mm (%s) -> dung cho' % (
                        where, '%.0f' % ob['front_mm'] if ob['front_mm'] is not None else '?',
                        'camera thay, LiDAR khong' if ob_by_cam else 'LiDAR'), trip)
            if (om and link and mem is None and mode == 'FOLLOW' and ob['zone'] == 'SLOW' and ob['front_mm'] is not None
                    and ob['front_mm'] >= oc.get('curve_trigger_mm', 350) and (oc.get('curve_enabled', True) or oc.get('diag_enabled', True))
                    and oc.get('detour_enabled', True) and not loaded and (nav.detour_allowed if nav else True) and not docking):
                sd, need = pick_side()
                if sd and oc.get('diag_enabled', True):
                    ob_base_lat = lateral_mm()
                    ob_theta = diag_theta(ob['front_mm'], need)
                    mode, t_mode, ob_side, ob_need, ob_lat0, blocked_n = 'DETOUR', now, sd, need, lateral_mm(), 0
                    db.event('obstacle', 'VAT CAN o 12 gio cach %.0f mm -> NE CHEO ve %s (lech %.0f mm, goc %.0f do)' % (
                        ob['front_mm'], clock_txt(sd, ob_theta), need, ob_theta), trip)
                elif sd:
                    s_out = max(oc.get('curve_out_min_mm', 250), min(oc.get('curve_out_max_mm', 600),
                                ob['front_mm'] - oc.get('curve_out_margin_mm', 100)))
                    ob_base_lat = lateral_mm()
                    cv = dict(s0=fwd_mm(), D=sd * need, S1=s_out, phase='OUT', s_hold=None)
                    mode, t_mode, ob_side, ob_need = 'CURVE', now, sd, need
                    db.event('obstacle', 'vat can o xa %.0f mm -> NE CONG ve %s (%s), lech %.0f mm trong %.0f mm' % (
                        ob['front_mm'], '10 gio 30' if sd > 0 else '1 gio 30', 'TRAI' if sd > 0 else 'PHAI', need, s_out), trip)
            if mode == 'START':
                # xuat phat: dung yen cho thay line (khong xoay tim) toi da start_wait_s
                start_ok = start_ok + 1 if r['found'] else 0
                if start_ok >= fc.get('start_confirm', 8):
                    mode, last_err = 'FOLLOW', r['error']
                    s_start = _distance_m(link.telem['enc'], enc0) if link else 0.0
                elif now - t_mode > fc.get('start_wait_s', 3.0):
                    result, state = 'failed', 'NO_LINE_AT_START'
                    db.event('line_lost', 'luc xuat phat khong thay line duoi camera, xe khong chay', trip)
                    break
            # ===== may trang thai: FOLLOW -> (thay nga cua) APPROACH -> TURN -> FOLLOW ; mat line -> SEARCH =====
            trav_m = _distance_m(link.telem['enc'], enc0) if link else 0.0
            directives = [nav.on_marker(m['id'], (float(ground_dist_mm(gcal, min(m['cy'], 1.0))) / 1000.0) if gcal else 0.0,
                                        marker_rot(m)) for m in confirmed] if nav else \
                [{'event': 'thay ma %d (khong co nhiem vu)' % m['id']} for m in confirmed]
            srcs = list(confirmed)
            if nav:
                d_exp = nav.on_distance(trav_m)
                if d_exp:
                    directives.append(d_exp)
                    srcs.append(None)
            for m_d, dv in zip(srcs, directives):
                if dv.get('event'):
                    db.event('marker', ('ID %d: ' % m_d['id'] if m_d else '') + dv['event'], trip)
                if 'speed_cps' in dv:
                    speed_cap = dv['speed_cps']
                # hieu luc ma re / nga re tinh TU CHO DAN MA (khong phai tu cho xe luc thay ma): camera thay ma o ~0.6 m
                # truoc tam xe -> cong khoang cach do (ground_calib). Truoc day ma dan 40-50 cm truoc nga 3 thi het hieu luc
                # truoc khi toi tam nga 3 -> xe re theo anh (sai).
                m_ahead = float(ground_dist_mm(gcal, min(m_d['cy'], 1.0))) / 1000.0 if (m_d and gcal) else 0.0
                if dv.get('slow_for_station') is not None:
                    dock_sid = dv['slow_for_station']
                if dv.get('stop_at_station') is not None:
                    dock_sid = dv['stop_at_station']
                if (carry['low'] and carry['up'] is None and dock_sid is not None and stations.get(dock_sid, {}).get('action') == 'LIFT_DOWN'
                        and (dv.get('slow_for_station') is not None or dv.get('stop_at_station') is not None)):
                    # hang dang o THAP, sap vao kho: DUNG ngay, NANG lai (mat ma bao truoc -> nang khi thay ma tram / dung du phong)
                    carry.update(up=True, cmd_t=None, ret=mode if mode != 'CARRY_LIFT' else 'FOLLOW',
                                 why='ma bao truoc' if dv.get('slow_for_station') is not None else 'ma tram (khong thay ma bao truoc)')
                    mode, t_mode = 'CARRY_LIFT', now
                if dv.get('turn_hint'):
                    turn_hint, hint_until_m = dv['turn_hint'], trav_m + m_ahead + sc.get('hint_valid_m', 1.0)
                    straight_until_m = -1.0                          # chi dan moi (re) thay chi dan "di thang" cu
                if dv.get('straight_through'):
                    straight_until_m = trav_m + m_ahead + sc.get('straight_through_m', 0.8)
                # ma nga re xac nhan TRE (xe da thay nga re, dang APPROACH / CREEP toi tam nga): ma thang anh
                # (14/12 chuyen 202: mat ma 39, ma 35 doc duoc luc CREEP -> truoc day bi bo qua -> re TRAI nham sang ZONE_B)
                if mode in ('APPROACH', 'CREEP') and dv.get('turn_hint') in (1, -1):
                    turn_dir, votes = dv['turn_hint'], dv['turn_hint'] * 1000.0
                    db.event('info', 'ma nga re den tre: doi huong re -> %s' % ('TRAI' if turn_dir > 0 else 'PHAI'), trip)
                elif mode in ('APPROACH', 'CREEP') and dv.get('straight_through'):
                    mode, target_cnt = 'FOLLOW', None
                    db.event('info', 'ma nga re den tre: DI THANG (bo re o nga nay)', trip)
                if dv.get('wait_s') and mode in ('FOLLOW', 'STATION'):
                    mode, wait_until = 'WAIT', now + dv['wait_s']
                if dv.get('end_of_line'):
                    state, result = ('ARRIVED', 'ok') if not dv.get('error') else ('END_NOT_TARGET', 'failed')
                    mode = 'STOP_NOW'
                if dv.get('stop_at_station') is not None and mode in ('FOLLOW', 'STATION', 'WAIT'):
                    sid = dv['stop_at_station']
                    st_pending = None
                    if m_d is not None and m_d['id'] == sid:          # thay ma tram: toi gan roi dung theo marker
                        mode, st_id, st_max_y, st_gone, t_mode = 'STATION', sid, m_d['cy'], 0, now
                        st_mark_m = trav_m + m_ahead                      # vi tri MA TRAM theo odometry (du phong mat dau ma)
                    else:                                              # het quang bao truoc: dung ngay tai day
                        mode, st_id, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', sid, now, None, False
                elif dv.get('stop_at_station') is not None and st_pending is None:
                    # dang VAT_CAN / ne / tim line ma thay ma tram (hoac het quang bao truoc): truoc day BO MAT -> xe chay qua tram.
                    # Nho vi tri phai dung (theo odometry, tinh tu cho dan ma) -> xu ly khi xe chay lai.
                    sid = dv['stop_at_station']
                    stop_m = trav_m
                    if m_d is not None and m_d['id'] == sid:
                        stop_m = trav_m + m_ahead + stop_extra_m(stations[sid])
                    st_pending = (sid, stop_m)
                    db.event('station', 'thay tram %s luc dang %s -> nho, dung tai +%.2f m khi chay lai' % (
                        stations[sid]['name'], mode, stop_m - trav_m), trip)
            if st_pending is not None and mode in ('FOLLOW', 'STATION') and link:
                sid, stop_m = st_pending
                st_pending = None
                if nav is None or nav.target_id == sid:
                    vis = mk.visible.get(sid)
                    rem = (stop_m - trav_m) * 1000.0
                    if vis and vis['cy'] < sc.get('marker_trigger_y', 0.8):
                        mode, st_id, st_max_y, st_gone, t_mode = 'STATION', sid, vis['cy'], 0, now   # ma con o xa: theo ma nhu thuong
                        st_mark_m = trav_m + (float(ground_dist_mm(gcal, min(vis['cy'], 1.0))) / 1000.0 if gcal else 0.0)
                    elif rem > brake_mm(v_cmd):
                        mode, st_id, t_mode, enc_c0, st_creep_mm = 'ST_CREEP', sid, now, list(link.telem['enc']), rem
                    else:
                        mode, st_id, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', sid, now, None, False
                    db.event('station', 'chay lai: vao tram %s (con %.0f mm)' % (stations[sid]['name'], max(0.0, rem)), trip)
            if mode == 'STOP_NOW':
                db.event('arrived' if result == 'ok' else 'error', 'dung theo ma END_OF_LINE', trip)
                break
            if mode == 'WAIT' and now >= wait_until:
                mode = 'FOLLOW'
            if r['found'] and r['corner']:
                corner_seen_t, corner_seen_dir = now, r['corner_dir']
            fcmd = None
            if mode == 'FOLLOW' and args.method == 'M3' and fus is not None and fus.last_c is not None:
                fresh = fus_last_frame != frame_i - 1               # vua vao FOLLOW tu che do khac -> khoi tao lai Kalman
                fus_last_frame = frame_i
                z_mem = None
                if not (r['found'] and r.get('g_offset_mm') is not None) and odo is not None:
                    z_mem = fus.mem_meas(mem, pose_f, fus.fcfg.get('mem_margin_mm', 50.0))   # camera khong do duoc: dung bo nho duong
                fcmd = fus.step(t_frame, r, frame, pose_f if odo is not None else None, fresh,
                                lid_zone if om else None, lid.age() if om else 0.0,
                                (time.monotonic() - link.telem_time) if link else 0.0, z_mem=z_mem)
                for ev in fcmd['events']:
                    db.event('info', 'M3 %s %s' % (ev[1], ev[2]), trip)
                if fcmd['lost']:
                    fus_lost_t = fus_lost_t or now
                else:
                    fus_lost_t = None
                if r['found']:
                    fus_loss_enc = None
                elif fus_loss_enc is None and link:
                    fus_loss_enc, fus_loss_end = list(link.telem['enc']), now - end_seen_t < 1.0
                coast_mm = (sum(a - b for a, b in zip(link.telem['enc'], fus_loss_enc)) / 4 * mm_per_count
                            if (fus_loss_enc is not None and link) else 0.0)
                fus_coast_ok = ((fus_lost_t is None or now - fus_lost_t < fus.fcfg.get('lost_wait_s', 5.0))
                                and (z_mem is not None or coast_mm < fus.fcfg.get('coast_max_m', 0.30) * 1000))
            if mode == 'FOLLOW':
                go_straight = trav_m < straight_until_m           # ma nga re bao di thang: khong re o nga nay
                hd_home = home_dir() if (nav and nav.target == 'HOME') else None
                if hd_home == 0 and r['found'] and r['corner'] and not go_straight:
                    straight_until_m = trav_m + sc.get('straight_through_m', 0.8)      # ve HOME: diem xuat phat THANG truoc -> di thang
                    go_straight = True
                    db.event('info', 've HOME (bo nho duong): nga re nay di THANG', trip)
                if r['found'] and r['corner'] and not go_straight and not (r['cross'] and fc.get('stop_at_cross', False)):
                    mode, turn_dir, corner_gone, corner_max_y = 'APPROACH', r['corner_dir'], 0, r['corner_y']
                    votes = r['corner_dir'] * max(r.get('corner_score', 0.0), 0.05)
                    if turn_hint in (1, -1) and trav_m < hint_until_m:
                        turn_dir, votes = turn_hint, turn_hint * 1000.0   # ma ArUco thang moi phieu bau tu anh
                    if hd_home in (1, -1):
                        turn_dir, votes = hd_home, hd_home * 2000.0       # ve HOME: bo nho duong quyet (thang ca ma nga re)
                        db.event('info', 've HOME (bo nho duong): diem xuat phat ben %s' % ('TRAI' if hd_home > 0 else 'PHAI'), trip)
                    target_cnt = corner_target(r['corner_y']) if (gcal and link) else None
                    db.event('info', 'thay nga cua -> se re %s' % ('TRAI' if turn_dir > 0 else 'PHAI'), trip)
                elif r['found']:
                    d_raw = (r['error'] - last_err) / dt
                    d_f += fc.get('d_lpf', 0.3) * (d_raw - d_f)
                    last_err = r['error']
                    trend += 0.2 * ((r['error'] + r['angle'] / 45.0) - trend)
                    last_dbg = r['debug']
                    if r['top_y'] > r['roi_top'] + fc.get('end_top_margin', 0.06):
                        end_seen_t = now                    # line ket thuc trong anh -> sap het duong
                    # bam tam line: line lech phai (error +) -> xoay phai (wz -). PID: I xoa lech deu 1 phia
                    i_err = max(-fc.get('i_max', 0.3), min(fc.get('i_max', 0.3), i_err + r['error'] * dt))
                    wz = -(fc['kp'] * r['error'] + fc['kd'] * d_f + fc.get('ki', 0.0) * i_err)
                    slow = abs(r['error']) > 0.5 or abs(r['angle']) > fc.get('corner_angle', 25)
                    vx = fc['slow_speed'] if slow else fc['speed']
                    if fcmd is not None and (fus_lost_t is None or now - fus_lost_t < fus.fcfg.get('lost_wait_s', 5.0)):
                        vx, wz = min(fcmd['vx'], fc['speed']), fcmd['wz']   # M3: Kalman + dieu khien thich nghi (thay PID tho)
                    elif fcmd is not None:
                        fcmd = None                         # M3 LOST qua lau du thay line: tam dung PID M2 (ghi log)
                    if c2_used:
                        vx = min(vx, c2cfg.get('follow_speed', 1500))   # so do camera 2 o xa, tre hon -> chay cham
                    dock_blind_enc = None
                elif dock_sid is not None and link and (nav is None or nav.target_id == dock_sid):
                    # DA THAY MA BAO TRUOC TRAM (dang vao tram) ma MAT LINE truoc khi thay ma tram: di THANG cham, gyro giu huong.
                    # Truoc day -> BAM BO NHO (lai gat) -> XOAY TIM -> bi chan khung (chuyen 107)
                    if dock_blind_enc is None:
                        dock_blind_enc = list(link.telem['enc'])
                        db.event('station', 'vao tram: mat line truoc ma tram -> di thang giu huong (toi da %d mm)' % sc.get('dock_blind_max_mm', 800), trip)
                    blind_mm = sum(a - b for a, b in zip(link.telem['enc'], dock_blind_enc)) / 4 * mm_per_count
                    if blind_mm > sc.get('dock_blind_max_mm', 800):
                        result, state = 'failed', 'DOCK_LINE_LOST'
                        db.event('error', 'vao tram: di thang %.0f mm van chua thay ma tram / line -> dung' % blind_mm, trip)
                        break
                    vx, wz = sc.get('approach_speed', 1000), 0
                elif link and not go_straight and now - corner_seen_t < fc.get('corner_memory_s', 1.5):
                    # vua thay nga re roi mat line: do la goc cua (than doc khuat duoi xe) -> chay toi tam roi xoay
                    turn_dir = turn_hint if (turn_hint in (1, -1) and trav_m < hint_until_m) else corner_seen_dir
                    votes = turn_dir * 1.0
                    mode, enc_c0, t_mode, target_cnt = 'CREEP', list(link.telem['enc']), now, None
                    db.event('info', 'mat line ngay sau nga re -> coi la goc cua, xoay %s' % ('TRAI' if turn_dir > 0 else 'PHAI'), trip)
                elif args.method == 'M1':
                    result, state = 'failed', 'LINE_LOST'          # M1 baseline: mat line = dung (khong bo nho / tim / chay them)
                    db.event('error', 'M1: mat line -> dung', trip)
                    break
                elif fcmd is not None and fus_coast_ok:
                    # M3: mat line -> Kalman: con BO NHO DUONG phia truoc thi dung no (c_mem), het bo nho thi chi DU DOAN
                    # (odometry/IMU) them toi da coast_max_m, cham dan theo sigma_d;
                    # sigma_d > sigma_stop -> LOST: dung cho tai bat toi da lost_wait_s
                    vx, wz = min(fcmd['vx'], fc['speed']), fcmd['wz']
                elif fcmd is not None and fus_loss_end and link:
                    # M3 di het quang du doan ma luc mat line DA thay cuoi line -> xu ly nhu cuoi line (tinh tu cho mat line)
                    mode, enc_c0, t_mode = 'END', fus_loss_enc, now
                    db.event('info', 'M3: het quang du doan, luc mat line da thay cuoi line -> xu ly cuoi line', trip)
                elif fc.get('end_on_lost', True) and now - end_seen_t < 1.0 and link:
                    mode, enc_c0, t_mode = 'END', list(link.telem['enc']), now
                    db.event('info', 'thay cuoi line: chay them %d mm roi dung' % fc.get('corner_extra_mm', 240), trip)
                elif mem is not None and mem_s() is not None and mem.length() - mem_s() >= mcfg.get('memory_min_ahead_mm', 350) \
                        and _distance_m(link.telem['enc'], enc0) - s_start >= fc.get('search_min_travel_m', 0.15):
                    mem_ref = mem.snapshot()
                    mode, t_mode, confirm, mem_s0 = 'MEMORY', now, 0, mem_s(mem_ref)
                    db.event('info', 'mat line -> bam theo BO NHO (con %.0f mm duong da biet phia truoc)' % (mem.length() - mem_s0), trip)
                else:
                    if link and _distance_m(link.telem['enc'], enc0) - s_start < fc.get('search_min_travel_m', 0.15):
                        mode, t_mode, start_ok = 'START', now, 0     # chua di duoc bao xa: dung cho line on dinh lai, khong xoay lung tung
                        db.event('info', 'mat line ngay sau xuat phat -> dung cho, khong xoay tim', trip)
                    else:
                        mode, t_mode, confirm = 'SEARCH', now, 0
                        turn_dir = 1 if trend <= 0 else -1
                        db.event('info', 'mat line, xoay %s tim lai' % ('trai' if turn_dir > 0 else 'phai'), trip)
                        if last_dbg is not None:
                            cv2.imwrite('lost_%d.jpg' % trip, last_dbg)

            if mode == 'APPROACH':
                # chay cham toi nga cua, lai theo than line doc gan xe (khong bi nhanh ngang keo lech)
                near = r['near_error'] if r['found'] else None
                if r['found'] and r['corner']:
                    corner_gone, corner_max_y = 0, max(corner_max_y, r['corner_y'])
                else:
                    corner_gone += 1
                    if corner_gone == 1 and link:
                        enc_gone = list(link.telem['enc'])  # tinh quang "chay them" tu khung DAU TIEN mat nga cua
                gone = corner_gone >= fc.get('corner_lost_frames', 6)
                # "toi" = nga cua da troi ra khoi DAY anh (truoc do da xuong gan day), khong dung som nua
                reached = gone and corner_max_y >= fc.get('corner_near_y', 0.60)
                if gone and not reached:
                    mode = 'FOLLOW'                         # nga cua o xa roi bien mat: bao nham, bam line tiep
                    db.event('info', 'nga cua bien mat khi con xa (y max %.2f): bo qua' % corner_max_y, trip)
                elif reached and link and fc.get('corner_extra_mm', 0) > 0:
                    mode, enc_c0, t_mode, ignored_far = 'CREEP', enc_gone, now, False
                    if gcal and target_cnt is not None:
                        db.event('info', 'nga re ra khoi anh: con %.0f mm (do bang camera) toi tam xe' % (
                            (target_cnt - enc_mean()) * mm_per_count), trip)
                    else:
                        db.event('info', 'nga cua ra khoi anh: chay thang them %d mm (chua hieu chinh ground_calib)' % fc['corner_extra_mm'], trip)
                elif reached:
                    h_start = h_prev = None
                    turned = 0.0
                    mode, t_mode, confirm = 'TURN', now, 0
                    db.event('info', 'toi nga cua: dung, xoay %s' % ('TRAI' if turn_dir > 0 else 'PHAI'), trip)
                else:
                    if r['found'] and r['corner']:
                        votes += r['corner_dir'] * max(r.get('corner_score', 0.0), 0.05) * (r['corner_y'] < fc.get('corner_vote_max_y', 0.85))
                        if gcal and link:
                            target_cnt, _ = gated_target(target_cnt, r['corner_y'])
                    vx = fc.get('approach_speed', 500)
                    wz = -fc['kp'] * near if near is not None else 0

            if mode == 'END':
                done_mm = sum(a - b for a, b in zip(link.telem['enc'], enc_c0)) / 4 * mm_per_count
                rem_mm = fc.get('corner_extra_mm', 240) - done_mm
                # line GAY dai hon tam nhin camera trong giong cuoi line: dang chay them ma thay line lai PHIA TRUOC -> bam tiep
                end_resume = end_resume + 1 if (r['found'] and abs(r['error']) < fc.get('gap_resume_err', 0.4) and done_mm > 30) else 0
                if end_resume >= fc.get('search_confirm', 3):
                    mode, d_f, last_err, i_err, end_resume = 'FOLLOW', 0.0, r['error'], 0.0, 0
                    end_seen_t = 0.0
                    db.event('info', 'line GAY (khong phai cuoi line): chay them %.0f mm thi thay line lai -> bam tiep' % done_mm, trip)
                elif rem_mm <= brake_mm(v_cmd) or now - t_mode > 15:
                    if turn_hint == 2 and trav_m < hint_until_m + sc.get('uturn_extra_m', 1.0):
                        # ma U_TURN_AHEAD: cuoi tuyen cut -> quay dau 180 do (theo gyro) roi bam line ve
                        mode, t_mode, confirm, turn_dir, uturn = 'TURN', now, 0, 1, True
                        h_start = h_prev = None
                        turned, turn_hint = 0.0, 0
                        db.event('marker', 'cuoi tuyen cut: quay dau', trip)
                    elif fc.get('end_look', True) and not (nav and nav.done) and link:
                        # "cuoi line" co the la GOC NHON (chu V / Λ, nhanh moi gap nguoc ra khoi khung anh) hoac doan gay:
                        # xoay tai cho nhin quanh ve phia line vua mat (co kiem tra cho trong khi xoay) truoc khi ket luan
                        mode, t_mode, confirm = 'LOOK', now, 0
                        look_dir = 1 if trend <= 0 else -1
                        look_h0 = look_hp = link.telem['heading_deg']
                        look_turned, look_dir_n, look_from_stop = 0.0, 0, False
                        db.event('info', 'thay cuoi line -> xoay %s nhin quanh (toi da %d do moi ben) xem line co re gap khong' % (
                            'TRAI' if look_dir > 0 else 'PHAI', fc.get('end_look_deg', 150)), trip)
                    else:
                        state, result = 'ARRIVED', 'ok'
                        if nav and not nav.done:
                            state, result = 'END_NOT_TARGET', 'failed'
                            db.event('error', 'het line nhung chua toi dich %s' % nav.target, trip)
                        else:
                            db.event('arrived', 'toi cuoi line (chay them %.0f mm)' % done_mm, trip)
                        break
                vx = fc.get('approach_speed', 500)

            if mode == 'LOOK' and not rot_hold:
                hcur = link.telem['heading_deg']
                look_turned += abs((hcur - look_hp + 180.0) % 360.0 - 180.0)
                look_hp = hcur
                ok_line = r['found'] and abs(r['error']) <= fc.get('search_accept', 0.3) and look_turned > 15
                if look_from_stop:                                  # xoay theo line truoc vat: phai xoay toi khi line THANG truoc mat
                    ok_line = ok_line and r['g_angle'] is not None and abs(r['g_angle']) < fc.get('stop_turn_accept_deg', 12)
                if ok_line and mem is not None and r.get('g_pts') and len(mem.nodes) > 5:
                    # bo DOAN LINE VUA DI (xoay ~180 do se thay lai no): diem line nam tren bo nho cu -> khong nhan
                    pf = odo.pose_at(t_frame)
                    pc = mem.project_many([MN.to_odom(pf, x, y) for x, y in r['g_pts']])
                    s_here = mem_s() or mem.length()
                    on_old = sum(1 for s_, c_ in pc if abs(c_) < 60 and s_ < s_here - 100)   # chi doan xe DA DI QUA (sau lung)
                    if on_old >= 0.6 * len(pc):
                        ok_line = False
                confirm = confirm + 1 if ok_line else 0
                if confirm >= fc.get('search_confirm', 3):
                    mode, d_f, last_err, i_err, look_from_stop = 'FOLLOW', 0.0, r['error'], 0.0, False
                    end_seen_t = 0.0
                    if r['g_offset_mm'] is not None and abs(r['g_offset_mm']) > fc.get('align_ok_mm', 15):
                        mode, t_mode = 'ALIGN', now
                    db.event('info', 'xoay %.0f do thay line re gap (goc nhon / khuc cua) -> bam tiep' % look_turned, trip)
                elif look_from_stop and look_turned >= fc.get('stop_turn_max_deg', 100):
                    # xoay theo line ma khong bat duoc line -> quay lai dung cho nhu cu (vung dung van chan phia truoc)
                    look_from_stop = False
                    ob_prev_mode, mode, t_mode, ob_clear_n = 'FOLLOW', 'BLOCKED', now, 0
                    db.event('obstacle', 'xoay %.0f do khong bat lai duoc line -> dung cho' % look_turned, trip)
                elif look_turned >= fc.get('end_look_deg', 150) and look_dir_n == 0:
                    look_dir, look_dir_n = -look_dir, 1        # ben nay khong co: xoay NGUOC qua vi tri ban dau sang ben kia
                    db.event('info', 'ben nay khong thay -> xoay sang %s' % ('TRAI' if look_dir > 0 else 'PHAI'), trip)
                elif look_turned >= 3 * fc.get('end_look_deg', 150) or now - t_mode > fc.get('end_look_s', 30):
                    state, result = 'ARRIVED', 'ok'
                    if nav and not nav.done:
                        state, result = 'END_NOT_TARGET', 'failed'
                        db.event('error', 'het line (da xoay %.0f do nhin quanh) nhung chua toi dich %s' % (look_turned, nav.target), trip)
                    else:
                        db.event('arrived', 'toi cuoi line (xoay %.0f do nhin quanh khong thay line re tiep)' % look_turned, trip)
                    break
                else:
                    wz = fc.get('end_look_wz', 1500) * look_dir

            if mode == 'CREEP':
                # chay thang (STM32 giu huong bang gyro) toi khi tam xe nam tren nga cua
                if r['found'] and r['corner']:
                    votes += r['corner_dir'] * max(r.get('corner_score', 0.0), 0.05) * (r['corner_y'] < fc.get('corner_vote_max_y', 0.85))   # bau chon huong
                    if gcal:
                        target_cnt, used = gated_target(target_cnt, r['corner_y'])   # khoang cach that, co loc nhay
                        if not used and not ignored_far:
                            ignored_far = True
                            db.event('info', 'bo qua line ngang o xa (khong phai nga re dang toi)', trip)
                done_mm = sum(a - b for a, b in zip(link.telem['enc'], enc_c0)) / 4 * mm_per_count
                if gcal and target_cnt is not None:
                    rem_mm = (target_cnt - enc_mean()) * mm_per_count
                else:
                    rem_mm = fc.get('corner_extra_mm', 240) - done_mm
                if rem_mm <= brake_mm(v_cmd) or now - t_mode > 15:
                    mode, t_mode, confirm = 'TURN', now, 0
                    if votes:
                        turn_dir = 1 if votes > 0 else -1   # chot huong theo da so cac khung
                    h_start = h_prev = None
                    turned = 0.0
                    db.event('info', 'tam xe toi nga cua (chay them %.0f mm): dung, xoay %s (phieu %+.2f)' % (
                        done_mm, 'TRAI' if turn_dir > 0 else 'PHAI', votes), trip)
                else:
                    vx = fc.get('approach_speed', 500)

            if mode == 'TURN':
                el = now - t_mode
                if el < fc.get('corner_pause_s', 0.4):
                    pass                                    # dung yen hẳn truoc khi xoay
                elif el > fc.get('turn_max_s', 8.0):
                    result, state = 'failed', 'TURN_FAILED'
                    db.event('line_lost', 'xoay o nga cua %.1f s khong thay line moi, xe dung' % el, trip)
                    break
                else:
                    # QUAY DAU: line moi chi duoc nhan tu uturn_min_deg (150) -> xoay NHANH toi uturn_fast_deg roi moi cham
                    # (truoc cham tu 60 do -> 180 do mat ~14 s, chuyen 116: 3 lan quay dau = 40 s / 157 s)
                    slow_deg = sc.get('uturn_fast_deg', 140) if uturn else fc.get('turn_slow_deg', 60)
                    w_t = fc.get('turn_wz', 800) if turned < slow_deg else fc.get('turn_wz_min', 900)
                    # QUAY DAU TAI TRAM (before: UTURN - PICKUP truoc khi nang, HOME): quay DUNG 180 do theo GYRO, khong dung
                    # theo camera (chuyen 111: camera nhan line o 165 do -> tam nang cheo duoi hang). Gan dich thi cham lai.
                    precise = uturn and st_turn_for is not None and sc.get('uturn_exact', True)
                    if precise and sc.get('uturn_exact_deg', 180.0) - turned < sc.get('uturn_slow_deg', 12.0):
                        w_t = sc.get('uturn_final_wz', 300)
                    wz = w_t * turn_dir
                    hd = link.telem.get('heading_deg') if link and link.telem else None
                    if hd is not None:
                        if h_prev is not None:
                            turned += abs(((hd - h_prev) + 180) % 360 - 180)   # cong don, chiu duoc qua +-180
                        h_prev = hd
                        min_ok = turned >= (sc.get('uturn_min_deg', 150) if uturn else fc.get('turn_min_deg', 50))
                        if turned >= (sc.get('uturn_max_deg', 230) if uturn else fc.get('turn_max_deg', 150)):
                            result, state = 'failed', 'TURN_FAILED'
                            db.event('line_lost', 'xoay %.0f do o nga cua khong thay line moi, xe dung' % turned, trip)
                            break
                    else:
                        min_ok = el > fc.get('corner_pause_s', 0.4) + fc.get('turn_min_s', 0.8)
                    # line moi: than line GAN XE nam giua anh. Cho phep thay nga cua tiep theo o xa
                    # (duong co nhieu nga re lien tiep, vd chu U). Goc chi xet khi khong co nga cua (goc bi nhanh ngang lam sai)
                    e_near = r['near_error'] if r['near_error'] is not None else r['error']
                    # line CHAM MEP ANH (bi khung anh cat 1 phan): goc fit SAI (chuyen 109: anh -7 do, that ~18 do -> quay dau
                    # dung o 160 do). Quay dau: khi line cham mep thi KHONG tin goc anh, quay tiep theo GYRO toi uturn_target_deg
                    edge = fc.get('turn_edge', 0.97)
                    trunc = r['found'] and (r.get('x0', 0.0) <= -edge or r.get('x1', 0.0) >= edge)
                    if uturn and trunc and r['g_offset_mm'] is not None:
                        ok_line = (min_ok and turned >= sc.get('uturn_target_deg', 175)
                                   and abs(r['g_offset_mm']) < fc.get('align_max_mm', 200))
                    elif r['g_angle'] is not None:
                        # goc THAT (mat san): line moi song song huong xe -> xong xoay; lech ngang de ALIGN lo
                        ok_line = (r['found'] and min_ok and abs(r['g_angle']) < fc.get('turn_accept_deg', 8)
                                   and abs(r['g_offset_mm']) < fc.get('align_max_mm', 200))
                    else:
                        ok_line = (r['found'] and abs(e_near) < fc.get('turn_accept', 0.25) and min_ok
                                   and (r['corner'] or abs(r['angle']) < fc.get('turn_accept_angle', 90)))
                    if precise:
                        ok_line = turned >= sc.get('uturn_exact_deg', 180.0) - sc.get('uturn_tol_deg', 0.5)
                        if ok_line:
                            confirm = fc.get('search_confirm', 3) - 1      # du goc gyro -> xong ngay (khong cho 3 khung)
                    confirm = confirm + 1 if ok_line else 0
                    if confirm >= fc.get('search_confirm', 3):
                        mode, d_f, last_err, trend, i_err = 'FOLLOW', 0.0, r['error'], 0.0, 0.0
                        uturn = False
                        if r['g_offset_mm'] is not None and abs(r['g_offset_mm']) > fc.get('align_ok_mm', 15):
                            mode, t_mode = 'ALIGN', now              # line song song nhung lech ngang: truot ve
                        wz = 0
                        db.event('info', 'qua nga cua xong (xoay %.0f do, %.1f s)' % (turned, el), trip)
                        turn_end_t = now
                        if st_turn_for is not None:               # xoay o tram (before: UTURN) xong -> nang/ha tai cho
                            mode, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', now, None, False
                            st_pre_done, st_turn_for = st_turn_for, None

            if mode == 'STATION':
                # da xac nhan tram can toi: van bam line, cham lai, theo doi marker xuong gan day anh
                vis = mk.visible.get(st_id)
                if vis:
                    st_max_y, st_gone = max(st_max_y, vis['cy']), 0
                elif mk.n % max(1, int(cfg['aruco'].get('process_every_n_frames', 2))) == 0:
                    st_gone += 1
                trig = (vis and vis['cy'] >= sc.get('marker_trigger_y', 0.8)) or \
                       (st_gone >= sc.get('marker_gone_frames', 6) and st_max_y >= sc.get('marker_near_y', 0.6))
                if trig and link:
                    mode, enc_c0, t_mode, st_creep_mm = 'ST_CREEP', list(link.telem['enc']), now, None
                elif st_gone >= sc.get('marker_lost_frames', 30) or now - t_mode > sc.get('approach_timeout_s', 20):
                    # MAT DAU MA TRAM (thay tu qua xa - chuyen 97 y 0.28 -, bi che, loa): truoc day BO QUA TRAM -> ra khoi che do
                    # vao tram -> chan khung thanh vat can, ne / xoay bi chan. Nay: van vao tram, dung theo ODOMETRY tai vi tri
                    # ma da thay (st_mark_m) + stop_offset - trigger
                    stop_m = (st_mark_m if st_mark_m is not None else trav_m) + stop_extra_m(stations[st_id])
                    rem = (stop_m - trav_m) * 1000.0
                    db.event('station', 'mat dau ma tram ID %d (y max %.2f) -> van vao tram theo odometry, con %.0f mm' % (
                        st_id, st_max_y, max(0.0, rem)), trip)
                    if rem > brake_mm(v_cmd) and link:
                        mode, enc_c0, t_mode, st_creep_mm = 'ST_CREEP', list(link.telem['enc']), now, rem
                    else:
                        mode, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', now, None, False
                elif r['found']:
                    wz = -(fc['kp'] * r['error'] + fc['kd'] * d_f)
                    vx = sc.get('approach_speed', 1000)
                    st_blind_enc = None
                elif link:
                    # MAT LINE ngay truoc tram (to ma tram dan de len line, gam khung hang toi): truoc day xe DUNG YEN -> ma tram
                    # dung yen trong anh, khong bao gio xuong toi diem dung -> bo qua tram. Nay: di THANG cham, gyro giu huong
                    # (hold), toi da blind_max_mm; qua thi dung tai cho coi nhu toi tram.
                    if st_blind_enc is None:
                        st_blind_enc = list(link.telem['enc'])
                        if st_blind_logged != st_id:
                            st_blind_logged = st_id
                            db.event('station', 'mat line truoc tram %s -> di thang giu huong (toi da %d mm)' % (
                                stations[st_id]['name'], sc.get('blind_max_mm', 600)), trip)
                    blind_mm = sum(a - b for a, b in zip(link.telem['enc'], st_blind_enc)) / 4 * mm_per_count
                    if blind_mm > sc.get('blind_max_mm', 600):
                        mode, t_mode, st_cmd_t, st_busy_seen, st_blind_enc = 'ST_ACTION', now, None, False, None
                        db.event('station', 'di mu %.0f mm chua thay ma xuong diem dung -> dung tai day' % blind_mm, trip)
                    else:
                        vx, wz = sc.get('approach_speed', 1000), 0

            if mode != 'STATION':
                st_blind_enc = None                         # moi lan vao tram dem lai quang di mu tu dau
            if mode not in ('FOLLOW', 'BLOCKED'):
                dock_blind_enc = None
            if mode == 'ST_CREEP':
                off = st_creep_mm if st_creep_mm is not None else (stations[st_id].get('stop_offset_mm') or sc.get('stop_offset_mm', 250))
                done_mm = sum(a - b for a, b in zip(link.telem['enc'], enc_c0)) / 4 * mm_per_count
                rem_mm = off - done_mm
                if rem_mm <= brake_mm(v_cmd) or now - t_mode > sc.get('creep_timeout_s', 15):
                    mode, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', now, None, False
                    db.event('station', 'dung tai tram %s (chay them %.0f mm)' % (stations[st_id]['name'], done_mm), trip)
                else:
                    vx = sc.get('approach_speed', 1000)

            if mode == 'ST_ACTION':
                # KHOA CHUYEN DONG trong luc nang/ha (interlock, kit H8): vx = vy = wz = 0 suot buoc nay
                act = st_act(st_id)
                el = now - t_mode
                t = link.telem if link else {}
                if el < sc.get('pause_s', 0.5):
                    pass
                elif st_cmd_t is None and stations[st_id].get('before') == 'UTURN' and st_pre_done != st_id and link:
                    # khu chu U: XOAY 180 do LUC CHUA NANG (nhe) roi moi nang -> mang hang khong phai xoay.
                    # Dung lai che do TURN quay dau (gyro, >= uturn_min_deg, toi khi thay line thang truoc mat; co kiem tra
                    # LiDAR vung quet khi xoay). Xoay xong TURN tra ve ST_ACTION (st_turn_for).
                    mode, t_mode, confirm, turn_dir, uturn = 'TURN', now, 0, 1, True
                    h_start = h_prev = None
                    turned, turn_hint, st_turn_for = 0.0, 0, st_id
                    why_dir = ''
                    if om and ob.get('points') is not None:
                        # tram chat (kho / khung / thung canh xe): tinh truoc CA 2 chieu xoay theo HINH XE that, chon chieu ho nhieu nhat
                        cl = {d: rot_sweep_clearance(ob['points'], d, sc.get('uturn_check_deg', 200), **rot_geo) for d in (1, -1)}
                        turn_dir = 1 if cl[1] >= cl[-1] else -1
                        why_dir = ' (kho ho trai %.0f mm, phai %.0f mm)' % (min(cl[1], 9999), min(cl[-1], 9999))
                    db.event('station', 'tram %s: xoay 180 do %s truoc khi %s%s' % (
                        stations[st_id]['name'], 'TRAI' if turn_dir > 0 else 'PHAI', act, why_dir), trip)
                elif st_cmd_t is None:
                    if act in ('WAIT_CARGO', 'WAIT_UNLOAD'):
                        # NEN LiDAR luc vua dung (vach quay / khung kho, xe dung yen): kiem tra "nguoi da lui ra" chi tinh
                        # diem MOI so voi nen (quay chu U hep: vach cach tam xe < clear_mm -> truoc day cho mai khong chay)
                        import math
                        base = [(x, y) for x, y in ((ob.get('points') if om else None) or [])
                                if math.hypot(x, y) < cfg.get('cargo', {}).get('clear_mm', 500) + 100]
                        sw.update(act=act, phase='wait', t=now, ok=False, why=None, base=base)
                        if act == 'WAIT_CARGO':
                            db.event('station', 'khu thu cong %s: CHO nguoi dat hang len xe + bam "Da dat hang xong"' % stations[st_id]['name'], trip)
                            rep.report_event('INFO', 'Xe cho dat hang tai %s' % stations[st_id]['name'], 'INFO', trip_id=trip, order_id=DASH['order'])
                            rep.report_order(DASH['order'], 'PENDING', step='WAITING_CARGO', detail='cho dat hang tai ' + stations[st_id]['name'])
                        else:
                            db.event('station', 'toi kho %s (hang tren than xe): CHO nguoi lay hang + bam "Da lay hang"' % stations[st_id]['name'], trip)
                            rep.report_event('INFO', 'Xe cho lay hang tai %s' % stations[st_id]['name'], 'INFO', trip_id=trip, order_id=DASH['order'])
                            rep.report_order(DASH['order'], 'DELIVERING', step='WAITING_UNLOAD', detail='cho lay hang tai ' + stations[st_id]['name'])
                    elif act in ('LIFT_UP', 'LIFT_DOWN') and args.no_lift:
                        db.event('station', '%s GIA LAP (--no-lift): dung %.0f s, khong chay stepper' % (act, sc.get('sim_lift_s', 2)), trip)
                    elif act == 'LIFT_DOWN' and carry['low']:
                        # khong kip nang lai truoc tram (vd khong thay ca 2 ma): cang DA o day -> KHONG ha nua (tranh ha qua day)
                        db.event('error', 'LIFT_DOWN tai %s: hang dang o vi tri THAP (chua nang lai) -> bo qua ha' % stations[st_id]['name'], trip)
                    elif act in ('LIFT_UP', 'LIFT_DOWN') and link:
                        n, what = lift_start(act == 'LIFT_UP')
                        db.event('station', '%s %s (%d buoc)' % (act, what, n), trip)
                    if st_cmd_t is None:
                        st_cmd_t = now
                else:
                    st_busy_seen = st_busy_seen or bool(t.get('lift_busy'))
                    done = act not in ('LIFT_UP', 'LIFT_DOWN', 'WAIT_CARGO', 'WAIT_UNLOAD')
                    if act == 'LIFT_DOWN' and carry['low']:
                        done = True                             # cang da o day (xem tren): khong chay lift
                    elif act in ('WAIT_CARGO', 'WAIT_UNLOAD'):
                        # cho NGUOI (thoi gian cho khong tinh vao --max-s): bam nut -> LiDAR trong quanh xe clear_s giay -> xong
                        t0 += dt
                        st_cmd_t = now                          # khong dung action_timeout_s (lift) cho buoc cho nguoi
                        cc = cfg.get('cargo', {})
                        what = 'dat hang' if act == 'WAIT_CARGO' else 'lay hang'
                        if sw['phase'] == 'wait':
                            if sw['ok']:
                                sw.update(phase='clear', t=now, why=None)
                                db.event('station', 'nguoi van hanh xac nhan DA %s -> kiem tra quanh xe trong' % what.upper(), trip)
                                rep.report_event('INFO', 'Da xac nhan %s - kiem tra quanh xe' % what, 'INFO', trip_id=trip, order_id=DASH['order'])
                            elif now - sw['t'] > cc.get('wait_timeout_s', 900):
                                state, result = 'CARGO_TIMEOUT', 'aborted'
                                db.event('error', 'cho %s qua %.0f s -> huy don' % (what, cc.get('wait_timeout_s', 900)), trip)
                                break
                        elif sw['phase'] == 'clear':
                            import math
                            pts = ob.get('points') if om else []
                            bt = cc.get('static_tol_mm', 60)
                            near = [math.hypot(x, y) for x, y in (pts or []) if math.hypot(x, y) < cc.get('clear_mm', 500)
                                    and not any(abs(x - bx) < bt and abs(y - by) < bt for bx, by in sw['base'] or [])]
                            why = ('LiDAR mat du lieu' if (om and lid.age() > oc.get('scan_timeout_s', 0.5)) else
                                   ('con vat/nguoi cach tam xe %.0f mm' % min(near) if near else None))
                            if why:
                                if why.split(' ')[0] != (sw['why'] or '').split(' ')[0]:
                                    db.event('obstacle', 'chua chay: %s - cho nguoi lui ra' % why, trip)
                                sw.update(t=now, why=why)
                            elif now - sw['t'] >= cc.get('clear_s', 2.0):
                                done = True
                    elif args.no_lift and act in ('LIFT_UP', 'LIFT_DOWN'):
                        done = now - st_cmd_t >= sc.get('sim_lift_s', 2)
                    elif act in ('LIFT_UP', 'LIFT_DOWN') and link:
                        ls, moved = lift_state(now)
                        done = ls == 'done'
                        if ls == 'short':
                            result, state = 'failed', 'LIFT_INCOMPLETE'
                            db.event('error', '%s dung giua chung: %d/%d buoc -> KHONG chay di (kiem tra hang / lift)' % (
                                act, abs(moved), abs(lj['want'])), trip)
                            break
                    if now - st_cmd_t > sc.get('action_timeout_s', 30):
                        result, state = 'failed', 'LIFT_TIMEOUT'
                        db.event('error', '%s qua %d s chua xong -> dung nhiem vu' % (act, sc.get('action_timeout_s', 30)), trip)
                        break
                    if done:
                        if act == 'LIFT_UP':
                            loaded = True
                            if carry_on and step_i + 1 < len(steps):
                                carry['lower_at_m'] = (_distance_m(link.telem['enc'], enc0) if link else 0.0) + lift_cfg.get('carry_out_mm', 700) / 1000.0
                                db.event('station', 'cho hang THAP: tien ra %.0f mm roi ha' % lift_cfg.get('carry_out_mm', 700), trip)
                        elif act == 'LIFT_DOWN':
                            loaded = False
                            carry.update(low=False, lower_at_m=None)
                        elif act == 'WAIT_CARGO':
                            loaded = manual_cargo = True        # hang tren than xe: cham lai + cam ne nhu khi nang
                            rep.report_order(DASH['order'], 'DELIVERING', step='CARGO_LOADED', detail='khu thu cong -> ' + ' -> '.join(plan[step_i + 1:]))
                        elif act == 'WAIT_UNLOAD':
                            loaded = manual_cargo = False
                        sw.update(act=None, phase=None)
                        db.event('station', 'xong %s tai %s (vi tri lift %s)' % (act, stations[st_id]['name'], t.get('lift_pos')), trip)
                        if act in ('LIFT_UP', 'LIFT_DOWN'):
                            try:
                                db.log_lift(act, steps=None, sps=lift_cfg.get('speed_sps'), duration_s=round(now - (st_cmd_t or now), 2),
                                            ok=True, pos_after=t.get('lift_pos'), note='tram %s%s' % (stations[st_id]['name'], ' (gia lap)' if args.no_lift else ''),
                                            trip_id=trip)
                            except Exception:
                                pass
                        step_i += 1
                        dock_sid, dock_blind_enc = None, None
                        mk.reset(keep=(st_id,))                   # dich moi: ma dang thay (vd nga re luc xoay) phai doc LAI theo dich moi
                        turn_hint, straight_until_m = 0, -1.0       # chi dan re/di thang doc theo dich CU -> bo
                        mk.lock(st_id)
                        if nav:
                            nav.station_done()
                            speed_cap = nav.speed_cps
                        st_pre_done = None
                        back_mm = min(float(stations[st_id].get('after_back_mm') or 0), float(sc.get('back_max_mm', 500)))
                        if back_mm > 0 and link:
                            # lui ra khoi cho tha hang (LiDAR MU phia sau: cham, quang ngan, co timeout)
                            mode, t_mode, enc_c0 = 'BACK_OUT', now, list(link.telem['enc'])
                            back_target, back_last = back_mm, step_i >= len(steps)
                            db.event('station', 'lui %.0f mm khoi %s' % (back_mm, stations[st_id]['name']), trip)
                        elif step_i >= len(steps):
                            state, result = 'MISSION_DONE', 'ok'
                            db.event('arrived', 'hoan thanh nhiem vu (%d buoc)' % len(steps), trip)
                            break
                        else:
                            mode, d_f, i_err = 'FOLLOW', 0.0, 0.0
                            turn_end_t = now
                            if r['found'] and r.get('g_offset_mm') is not None and abs(r['g_offset_mm']) > fc.get('align_ok_mm', 15):
                                mode, t_mode = 'ALIGN', now           # sau quay dau + nang: line lech ngang -> truot ve truoc, khong be lai gat

            if mode == 'BACK_OUT':
                done_mm = -sum(a - b for a, b in zip(link.telem['enc'], enc_c0)) / 4 * mm_per_count
                rem_mm = back_target - done_mm
                if rem_mm <= brake_mm(v_cmd) or now - t_mode > sc.get('back_timeout_s', 15):
                    if rem_mm > brake_mm(v_cmd):
                        db.event('error', 'lui qua %.0f s moi duoc %.0f/%.0f mm -> dung lui' % (now - t_mode, done_mm, back_target), trip)
                    db.event('station', 'lui xong %.0f mm' % done_mm, trip)
                    if back_last:
                        state, result = 'MISSION_DONE', 'ok'
                        db.event('arrived', 'hoan thanh nhiem vu (%d buoc)' % len(steps), trip)
                        break
                    # con tram tiep theo (vd --return-home): quay dau 180 do roi bam line di tiep.
                    # Tram chat (cong ZONE_A ~45 cm, xe 43 cm): LUI THEM tung 5 cm toi khi du cho quay (hinh xe that), toi da back_clear_max_mm
                    cl = {d: rot_sweep_clearance(ob['points'], d, 200, **rot_geo) for d in (1, -1)} if (om and ob.get('points') is not None) else {1: 1e9, -1: 1e9}
                    best_d = 1 if cl[1] >= cl[-1] else -1
                    if cl[best_d] < sc.get('uturn_clear_mm', 30) and back_extra < sc.get('back_clear_max_mm', 600):
                        back_extra += 50.0
                        back_target += 50.0
                        if back_extra <= 50.0:
                            db.event('station', 'chua du cho quay dau (ho %.0f mm) -> lui them' % cl[best_d], trip)
                    else:
                        if cl[best_d] < sc.get('uturn_clear_mm', 30):
                            db.event('error', 'lui them %.0f mm van chua du cho quay dau (ho %.0f mm) -> van quay (uturn_check)' % (back_extra, cl[best_d]), trip)
                        db.event('station', 'quay dau %s de di tiep (lui them %.0f mm, ho trai %.0f / phai %.0f mm)' % (
                            'TRAI' if best_d > 0 else 'PHAI', back_extra, min(cl[1], 9999), min(cl[-1], 9999)), trip)
                        mode, t_mode, confirm, turn_dir, uturn = 'TURN', now, 0, best_d, True
                        h_start = h_prev = None
                        turned, back_extra = 0.0, 0.0
                elif om is not None and lid.age() > oc.get('scan_timeout_s', 0.5):
                    t_mode += dt                                # mat LiDAR: dung lui, cho (khong tinh vao timeout)
                else:
                    vx = -sc.get('back_speed', 600)

            if mode == 'WAIT_CARGO':
                # KHU THU CONG: dung yen (interlock nhu ST_ACTION) -> nguoi bam "Da dat hang xong" -> LiDAR trong quanh xe
                # clear_s giay -> NANG -> START (bam line). Thoi gian cho KHONG tinh vao --max-s.
                t0 += dt
                cc = cfg.get('cargo', {})
                t = link.telem if link else {}
                if cg['phase'] == 'wait':
                    if cg['ok']:
                        cg.update(phase='clear', t=now, why=None)
                        db.event('station', 'nguoi van hanh xac nhan DA DAT HANG -> kiem tra quanh xe trong', trip)
                        rep.report_event('INFO', 'Da xac nhan co hang - kiem tra quanh xe', 'INFO', trip_id=trip, order_id=DASH['order'])
                    elif now - cg['t'] > cc.get('wait_timeout_s', 900):
                        state, result = 'CARGO_TIMEOUT', 'aborted'
                        db.event('error', 'cho dat hang qua %.0f s -> huy don' % cc.get('wait_timeout_s', 900), trip)
                        break
                elif cg['phase'] == 'clear':
                    import math
                    pts = ob.get('points') if om else []
                    near = [math.hypot(x, y) for x, y in (pts or []) if math.hypot(x, y) < cc.get('clear_mm', 500)]
                    why = ('LiDAR mat du lieu' if (om and lid.age() > oc.get('scan_timeout_s', 0.5)) else
                           ('con vat/nguoi cach tam xe %.0f mm' % min(near) if near else None))
                    if why:
                        if why.split(' ')[0] != (cg['why'] or '').split(' ')[0]:
                            db.event('obstacle', 'chua nang: %s - cho nguoi lui ra' % why, trip)
                        cg.update(t=now, why=why)
                    elif now - cg['t'] >= cc.get('clear_s', 2.0):
                        cg.update(phase='lift', cmd_t=now, busy=False, why=None)
                        if args.no_lift or not link:
                            db.event('station', 'LIFT_UP GIA LAP (--no-lift) tai khu thu cong', trip)
                        else:
                            n, what = lift_start(True)
                            db.event('station', 'LIFT_UP %s (%d buoc) tai khu thu cong' % (what, n), trip)
                elif cg['phase'] == 'lift':
                    cg['busy'] = cg['busy'] or bool(t.get('lift_busy'))
                    if args.no_lift or not link:
                        done = now - cg['cmd_t'] >= sc.get('sim_lift_s', 2)
                    else:
                        ls, moved = lift_state(now)
                        done = ls == 'done'
                        if ls == 'short':
                            result, state = 'failed', 'LIFT_INCOMPLETE'
                            db.event('error', 'LIFT_UP khu thu cong dung giua chung: %d/%d buoc -> KHONG chay' % (abs(moved), abs(lj['want'])), trip)
                            break
                    if now - cg['cmd_t'] > sc.get('action_timeout_s', 30):
                        result, state = 'failed', 'LIFT_TIMEOUT'
                        db.event('error', 'LIFT_UP khu thu cong qua %d s chua xong -> dung' % sc.get('action_timeout_s', 30), trip)
                        break
                    if done:
                        loaded = True
                        if not args.no_lift and link:
                            try:
                                db.log_lift('LIFT_UP', steps=None, sps=lift_cfg.get('speed_sps'), duration_s=round(now - cg['cmd_t'], 2),
                                            ok=True, pos_after=t.get('lift_pos'), note='khu thu cong', trip_id=trip)
                            except Exception:
                                pass
                        mode, t_mode, start_ok = 'START', now, 0
                        db.event('station', 'da nang hang tai khu thu cong -> xuat phat', trip)
                        rep.report_order(DASH['order'], 'DELIVERING', step='LIFT_UP', detail='khu thu cong -> ' + ' -> '.join(plan))

            if (carry['lower_at_m'] is not None and mode in ('FOLLOW', 'ALIGN')
                    and (_distance_m(link.telem['enc'], enc0) if link else 0.0) >= carry['lower_at_m']):
                carry.update(lower_at_m=None, up=False, cmd_t=None, ret='FOLLOW', why='da ra khoi khung %.0f mm' % lift_cfg.get('carry_out_mm', 700))
                mode, t_mode = 'CARRY_LIFT', now

            if mode == 'CARRY_LIFT':
                # nang/ha GIUA DUONG (cho hang thap): banh dung yen (interlock nhu ST_ACTION), xong quay lai che do cu
                t = link.telem if link else {}
                what = 'NANG lai truoc khi vao kho' if carry['up'] else 'HA xuong de cho hang o vi tri thap'
                if now - t_mode < sc.get('pause_s', 0.5):
                    pass
                elif carry['cmd_t'] is None:
                    carry['cmd_t'] = now
                    if args.no_lift or not link:
                        db.event('station', '%s GIA LAP (--no-lift) (%s)' % (what, carry['why']), trip)
                    else:
                        n, wl = lift_start(carry['up'])
                        db.event('station', '%s: %s %d buoc (%s)' % (what, wl, n, carry['why']), trip)
                else:
                    if args.no_lift or not link:
                        done = now - carry['cmd_t'] >= sc.get('sim_lift_s', 2)
                    else:
                        ls, moved = lift_state(now)
                        done = ls == 'done'
                        if ls == 'short':
                            result, state = 'failed', 'LIFT_INCOMPLETE'
                            db.event('error', '%s dung giua chung: %d/%d buoc -> KHONG chay' % (what, abs(moved), abs(lj['want'])), trip)
                            break
                    if now - carry['cmd_t'] > sc.get('action_timeout_s', 30):
                        result, state = 'failed', 'LIFT_TIMEOUT'
                        db.event('error', '%s qua %d s chua xong -> dung' % (what, sc.get('action_timeout_s', 30)), trip)
                        break
                    if done:
                        if not args.no_lift and link:
                            try:
                                db.log_lift('LIFT_UP' if carry['up'] else 'LIFT_DOWN', steps=None, sps=lift_cfg.get('speed_sps'),
                                            duration_s=round(now - carry['cmd_t'], 2), ok=True, pos_after=t.get('lift_pos'),
                                            note='cho hang thap: %s' % carry['why'], trip_id=trip)
                            except Exception:
                                pass
                        carry['low'] = not carry['up']
                        db.event('station', 'xong %s (vi tri lift %s) -> chay tiep' % (what, t.get('lift_pos')), trip)
                        mode, t_mode, carry['up'] = carry['ret'] or 'FOLLOW', now, None
                        d_f, i_err = 0.0, 0.0

            if mode == 'ALIGN':
                # mecanum truot ngang ve tam line + giu goc that ~0 (chi khi co hieu chinh mat san)
                if not r['found'] or r['g_offset_mm'] is None or now - t_mode > fc.get('align_timeout_s', 8):
                    mode = 'FOLLOW'
                elif abs(r['g_offset_mm']) <= fc.get('align_ok_mm', 15):
                    mode = 'FOLLOW'
                    db.event('info', 'can ngang xong (con lech %.0f mm)' % r['g_offset_mm'], trip)
                elif r['corner'] or abs(r['g_angle']) > fc.get('align_max_angle', 25):
                    # dang can ngang ma thay NGA RE / line nghieng nhieu (vd quay dau ngay sat nga 3: line NGANG cua nga 3
                    # lot vao anh -> chuyen 109 xoay + truot ngang 90 do bam vao no). Bo can ngang: FOLLOW chay toi tam nga roi xoay
                    mode = 'FOLLOW'
                    db.event('info', 'dang can ngang thay nga re / line nghieng %.0f do -> thoi can ngang, chay toi nga re' % r['g_angle'], trip)
                else:
                    vy = max(-fc.get('align_vy_max', 1500), min(fc.get('align_vy_max', 1500),
                             -fc.get('align_k', 8.0) * r['g_offset_mm']))     # line ben phai (+) -> truot phai (vy -)
                    wz = -fc.get('align_kw', 30.0) * r['g_angle']
                    vx = fc.get('align_vx', 300)

            if mode == 'CURVE':
                # quy dao lech ngang hinh sin theo quang di toi: ra (S1) -> giu (vuot qua) -> ve (S1). Than xe giu huong (gyro).
                import math
                s = fwd_mm() - cv['s0']
                lat = lateral_mm() - ob_base_lat
                vxc = oc.get('curve_speed', 1000)
                if cv['phase'] == 'OUT':
                    u = min(1.0, s / cv['S1'])
                    tgt = cv['D'] * (1 - math.cos(math.pi * u)) / 2
                    dtgt = cv['D'] * math.pi / (2 * cv['S1']) * math.sin(math.pi * u)
                    if u >= 1.0:
                        cv.update(phase='HOLD', s_hold=s)
                elif cv['phase'] == 'HOLD':
                    tgt, dtgt = cv['D'], 0.0
                    lean = 'right' if cv['D'] > 0 else 'left'
                    g_now = om.beside_clear(lean, offset_mm=lat)
                    if g_now and cv.get('gone_at') is None:
                        cv['gone_at'] = s
                    elif not g_now:
                        cv['gone_at'] = None
                    passed = (cv.get('gone_at') is not None and s - cv['gone_at'] >= tail_clear_mm
                              and s - cv['s_hold'] >= (oc.get('pass_min_cam_mm', 850) if ob_by_cam else oc.get('pass_min_mm', 450)))
                    if passed:
                        cv.update(phase='BACK', s_back=s)
                        db.event('obstacle', 'da vuot vat -> cong ve tuyen', trip)
                    elif s - cv['s_hold'] > oc.get('pass_max_mm', 1500):
                        result, state = 'failed', 'PASS_TOO_LONG'
                        db.event('obstacle', 'ne cong %.0f mm van chua vuot duoc -> dung' % (s - cv['s_hold']), trip)
                        break
                if cv['phase'] == 'BACK':
                    u = min(1.0, (s - cv['s_back']) / cv['S1'])
                    tgt = cv['D'] * (1 + math.cos(math.pi * u)) / 2
                    dtgt = -cv['D'] * math.pi / (2 * cv['S1']) * math.sin(math.pi * u)
                    if u >= 1.0 and abs(lat) <= oc.get('return_tol_mm', 20) * 2:
                        mode, t_mode, confirm = 'REACQUIRE', now, 0
                        ob_base_lat = None
                        db.event('obstacle', 'ne cong xong (lech con %.0f mm) -> tim lai line' % lat, trip)
                if mode == 'CURVE':
                    vx = vxc
                    vy = vxc * dtgt + oc.get('curve_k', 3.0) * (tgt - lat)         # bam quy dao + sua sai
                    vy = max(-oc.get('strafe_speed', 1200), min(oc.get('strafe_speed', 1200), vy))
                    if ob['zone'] == 'STOP' or lid.age() > oc.get('scan_timeout_s', 0.5):   # an toan: gap vat gan / mat LiDAR -> dung
                        mode, t_mode, ob_clear_n, ob_noroom_logged = 'BLOCKED', now, 0, False
                        vx = vy = 0
                        db.event('obstacle', 'dang ne cong gap vat < %d mm -> dung, chuyen truot ngang' % oc.get('stop_mm', 300), trip)

            if mode == 'BLOCKED':
                # dung cho. Vat di -> chay tiep. Van con sau wait_s -> ne neu duoc phep va du cho, khong thi cho tiep.
                stale = om and lid.age() > oc.get('scan_timeout_s', 0.5)
                ob_clear_n = ob_clear_n + 1 if (ob['zone'] != 'STOP' and not stale and not (mem is not None and ob_on_path)) else 0
                if ob_clear_n >= oc.get('clear_frames', 15):
                    off = abs(lateral_mm() - ob_base_lat) if (ob_base_lat is not None and link) else 0.0
                    if off >= ob_need - oc.get('return_tol_mm', 20) * 2:
                        # da lech DU quang can (theo be rong vat): vuot qua roi ve tuyen
                        mode, ob_pass0, t_mode, ob_gone_at = 'PASS', fwd_mm(), now, None
                        db.event('obstacle', 'da lech du %.0f mm -> chay song song vuot qua' % off, trip)
                    elif off > oc.get('return_tol_mm', 20) * 2:
                        # moi lech MOT PHAN: phia truoc "trong" co the chi vi vat ra khoi tam camera -> chua duoc vuot.
                        # tiep tuc truot khi ben do trong lai; khong thi o lai cho (an toan)
                        if free_n[ob_side] >= oc.get('free_scans', 12):
                            mode, t_mode, blocked_n = 'DETOUR', now, 0
                            db.event('obstacle', 'moi lech %.0f/%.0f mm, ben ne trong lai -> truot tiep' % (off, ob_need), trip)
                        else:
                            ob_clear_n = 0
                    else:
                        mode = ob_prev_mode if ob_prev_mode in ('FOLLOW', 'APPROACH', 'STATION', 'ST_CREEP', 'ALIGN', 'MEMORY', 'DEXEC', 'REJOIN', 'CREEP') else 'FOLLOW'
                        if mode in ('DEXEC', 'REJOIN') and dplan is None:
                            mode = 'FOLLOW'
                        if mode in ('STATION', 'ST_CREEP'):
                            t_mode = now                      # VAO TRAM tiep (truoc: ST_CREEP -> FOLLOW -> mat line -> xoay tim, chay nguoc - chuyen 104)
                        ob_base_lat = None
                        db.event('obstacle', 'vat can da di -> chay tiep', trip)
                elif docking and ob_prev_mode == 'ST_CREEP' and rem_mm is not None and rem_mm <= sc.get('dock_arrive_tol_mm', 60):
                    # gan toi diem dung (con <= dock_arrive_tol_mm) ma vat sat mui: coi nhu TOI TRAM -> nang/ha tai day
                    db.event('station', 'vao tram: vat sat mui khi con %.0f mm toi diem dung -> coi nhu toi, %s tai day' % (
                        rem_mm, stations[st_id]['action'] if st_id in stations else '?'), trip)
                    mode, t_mode, st_cmd_t, st_busy_seen = 'ST_ACTION', now, None, False
                elif docking:
                    # VAO TRAM: chi dung cho vat roi khoi (nguoi / vat la), KHONG ne / KHONG tien sat
                    if now - t_mode > sc.get('dock_block_timeout_s', 30):
                        result, state = 'failed', 'DOCK_BLOCKED'
                        db.event('obstacle', 'vao tram %s: vat chan truoc mui %.0f s -> dung nhiem vu (kiem tra vi tri ma / vat trong tram)' % (
                            stations[dock_sid]['name'] if dock_sid in stations else '?', now - t_mode), trip)
                        break
                elif mem is not None and now - t_mode > oc.get('wait_s', 3.0) and not stale:
                    if now - plan_try_t > 1.0:
                        plan_try_t = now
                        allowed = oc.get('detour_enabled', True) and (not loaded or mcfg.get('detour_when_loaded', False)) \
                            and (nav.detour_allowed if nav else True)
                        ps = odo.pose_at(ob_scan_t)
                        pts_o = [MN.to_odom(ps, x, y) for x, y in ob.get('points', []) if abs(x) < 2500 and abs(y) < 1500]
                        if dplan is not None:
                            pts_o += getattr(dplan, 'pts', [])          # vat da thay truoc (nay o vung mu sau LiDAR)
                        pref = 1 if oc.get('prefer_side', 'left') == 'left' else -1
                        if allowed:
                            pl, sd, why = MN.plan_detour(mem, odo.pose, pts_o, GEOM, mcfg, pref)
                            if pl is None and why.startswith('khong thay vat tren duong') and ob['zone'] == 'STOP':
                                # LiDAR (theo HUONG MUI XE) bat dung nhung bo lap quy dao (theo DUONG LINE) khong thay vat: vat nam
                                # O MEP duong (xe hoi lech / vua xoay xong). Chuyen 114 dung cho 60 s. Thu lai voi dai rong hon ->
                                # thay vat o mep -> ne vong sang ben trong
                                mc2 = dict(mcfg, path_band_mm=mcfg.get('path_band_mm', 20) + mcfg.get('edge_band_extra_mm', 120))
                                pl, sd, why2 = MN.plan_detour(mem, odo.pose, pts_o, GEOM, mc2, pref)
                                why = why2 if pl is not None or not why2.startswith('khong thay') else why
                                if pl is not None:
                                    db.event('obstacle', 'vat o MEP duong (LiDAR chan, ngoai dai duong line) -> ne rong hon', trip)
                            if pl is not None and oc.get('prefer_only') and sd != pref:
                                pl, why = None, 'nguoi van hanh chi cho ne ve %s, ben do khong du cho' % ('9 gio' if pref > 0 else '3 gio')
                        else:
                            pl, sd, why = None, 0, 'khong duoc ne (dang cho hang / vung cam ne)'
                        if pl is not None and len(dplans) >= mcfg.get('max_replans', 4):
                            result, state = 'failed', 'DETOUR_RETRY'
                            db.event('obstacle', 'da lap quy dao ne %d lan van bi chan -> dung (ERROR)' % len(dplans), trip)
                            break
                        if pl is not None:
                            pl.pts = pts_o
                            dplan = pl
                            dplans.append(pl)
                            mode, t_mode, confirm = 'DEXEC', now, 0
                            s0_, s1_, cmin_, cmax_, n_ = pl.obstacle
                            db.event('obstacle', 'QUY DAO NE ve %s (%s): lech %.0f mm, vat rong %.0f mm sau %.0f mm, ra %.0f mm -> song song -> ve %.0f mm%s' % (
                                '10 gio 30' if sd > 0 else '1 gio 30', 'TRAI' if sd > 0 else 'PHAI', abs(pl.D), cmax_ - cmin_, s1_ - s0_,
                                pl.L_out, pl.L_back, '' if pl.end_s() <= pl.s_end_known else ' (duong sau vat: NGOAI SUY THANG)'), trip)
                        elif why.startswith('khong thay vat tren duong') and ob['zone'] != 'STOP' and \
                                (ob['front_mm'] is None or ob['front_mm'] > oc.get('stop_mm', 300) + mcfg.get('resume_clear_mm', 100)):
                            # bo phat hien xa va bo lap quy dao danh gia khac nhau: bo lap quy dao (chi tiet hon) noi KHONG co vat
                            # tren duong va 30 cm truoc mui trong -> chay tiep, tam tat phat hien xa de khong chan lai ngay
                            mode = ob_prev_mode if ob_prev_mode in ('FOLLOW', 'MEMORY', 'APPROACH', 'ALIGN') else 'FOLLOW'
                            path_mute_until = now + mcfg.get('path_mute_s', 2.0)
                            db.event('obstacle', 'kiem tra lai: khong co vat tren duong di -> chay tiep', trip)
                        elif (why.startswith('hai ben khong du cho') or why.startswith('vat chan ngang')) and ob['zone'] != 'STOP' and \
                                (ob['front_mm'] is None or ob['front_mm'] > oc.get('stop_mm', 300) + mcfg.get('resume_clear_mm', 100)):
                            # vat (tuong / lan can chan ngang) thay TU XA ma khong ne duoc: khong dung cho o xa - bam line tien CHAM
                            # toi vung dung 30 cm (line co the het truoc vat). Vung dung + giam toc theo khoang cach van giu an toan
                            mode = ob_prev_mode if ob_prev_mode in ('FOLLOW', 'MEMORY', 'APPROACH', 'ALIGN') else 'FOLLOW'
                            path_mute_until = now + mcfg.get('approach_mute_s', 30.0)
                            db.event('obstacle', 'vat cach %.0f mm chan ngang, khong ne duoc -> tien cham toi vung dung 30 cm (line co the het truoc vat)' % (ob['front_mm'] or -1), trip)
                        elif why != plan_why:
                            plan_why = why
                            db.event('obstacle', 'khong ne: %s -> dung cho' % why, trip)
                            try:                                     # luu du lieu de phan tich lai (bo nho, pose, LiDAR)
                                os.makedirs('logs', exist_ok=True)
                                json.dump({'why': why, 'pose': odo.pose, 'nodes': [n[:2] for n in mem.nodes], 'pts': pts_o,
                                           'hits': {str(k): v for k, v in getattr(MN.plan_detour, 'last_hits', {}).items()}},
                                          open(os.path.join('logs', 'planfail_%04d.json' % trip), 'w'))
                            except Exception:
                                pass
                    if mode == 'BLOCKED' and now - t_mode > oc.get('block_timeout_s', 60):
                        result, state = 'failed', 'BLOCKED_TIMEOUT'
                        db.event('obstacle', 'vat can chan %.0f s, khong ne duoc (%s) -> dung nhiem vu' % (now - t_mode, plan_why), trip)
                        break
                elif now - t_mode > oc.get('wait_s', 3.0) and not stale:
                    allowed = oc.get('detour_enabled', True) and not loaded and (nav.detour_allowed if nav else True) and om is not None
                    side, best = 0, None
                    order = (1, -1) if oc.get('prefer_side', 'left') == 'left' else (-1, 1)
                    for sd in (order[:1] if oc.get('prefer_only') else order):
                        need = detour_need(sd)
                        if need > oc.get('detour_max_mm', 700):
                            continue                                  # vat qua rong phia nay
                        free = om._side_free(ob.get('points', []), 'left' if sd > 0 else 'right', need + oc.get('side_margin_mm', 100))
                        free = free and free_n[sd] >= oc.get('free_scans', 6)   # phai trong lien tuc ~1 s
                        if free and (best is None or need < best):
                            side, best = sd, need
                    ob_need = best or oc.get('detour_mm', 350)
                    if allowed and side:
                        mode, ob_side, ob_lat0, t_mode, blocked_n = 'DETOUR', side, lateral_mm(), now, 0
                        ob_theta = diag_theta(ob['front_mm'], ob_need) if (oc.get('diag_enabled', True) and not ob_by_cam) else 90.0
                        db.event('obstacle', 'vat can van con -> NE ve %s (%s) %.0f mm, goc %.0f do' % (
                            clock_txt(side, ob_theta), 'TRAI' if side > 0 else 'PHAI', ob_need, ob_theta), trip)
                    elif allowed and not ob_noroom_logged:
                        ob_noroom_logged = True
                        db.event('obstacle', 'khong ben nao du cho de ne (can %.0f mm trong) -> dung cho vat di' % (
                            min(detour_need(1), detour_need(-1)) + oc.get('side_clearance_mm', 500) - oc.get('detour_mm', 350)), trip)
                    elif now - t_mode > oc.get('block_timeout_s', 60):
                        result, state = 'failed', 'BLOCKED_TIMEOUT'
                        db.event('obstacle', 'vat can chan %.0f s, khong ne duoc (%s) -> dung nhiem vu' % (
                            now - t_mode, 'dang cho hang' if loaded else ('khu cam ne' if not allowed else 'hai ben khong du cho')), trip)
                        break

            if mode == 'DETOUR':
                # truot ngang (mecanum, giu huong gyro) ra khoi tuyen. Ben do bi chan LIEN TUC -> dung lai cho.
                d = abs(lateral_mm() - (ob_base_lat if ob_base_lat is not None else ob_lat0))
                remain = max(0.0, ob_need - d)
                side_ok = om._side_free(ob.get('points', []), 'left' if ob_side > 0 else 'right', remain + oc.get('side_margin_mm', 100))
                blocked_n = 0 if side_ok else blocked_n + 1
                free = blocked_n < oc.get('block_scans', 3) * 5          # ~3 vong quet (camera 30 khung/s, LiDAR 6 vong/s)
                if d >= ob_need:
                    mode, ob_pass0, t_mode, ob_gone_at = 'PASS', fwd_mm(), now, None
                    db.event('obstacle', 'da ne ngang %.0f mm -> chay song song' % d, trip)
                elif not free and d < ob_need - 50:
                    mode, t_mode = 'BLOCKED', now
                    db.event('obstacle', 'ben dang ne bi chan -> dung cho', trip)
                else:
                    import math
                    sp = oc.get('strafe_speed', 1200)
                    vy = ob_side * sp * math.sin(math.radians(ob_theta))
                    vx = sp * math.cos(math.radians(ob_theta))
                    if vx > 0 and ob['front_mm'] is not None and ob['front_mm'] < oc.get('diag_front_margin_mm', 80) + 20:
                        vx = 0.0                                   # sat vat phia truoc (< 10 cm) -> chi truot ngang

            if mode == 'MEMORY':
                # P2: mat line tam thoi (gay / mo / bi che) -> bam theo duong DA NHO bang pure pursuit
                if mem_ref is None:
                    mem_ref = mem.snapshot()
                s_c = mem_s(mem_ref)
                confirm = confirm + 1 if r['found'] else 0
                if confirm >= fc.get('search_confirm', 3):
                    mode, d_f, last_err, i_err = 'FOLLOW', 0.0, r['error'], 0.0
                    db.event('info', 'thay lai line sau khi bam bo nho %.0f mm' % ((s_c or mem_s0) - mem_s0), trip)
                elif s_c is None or s_c - mem_s0 > mcfg.get('memory_follow_max_mm', 600) or s_c > mem_ref.length() + 20:
                    mode, t_mode, confirm = 'SEARCH', now, 0
                    turn_dir = 1 if trend <= 0 else -1
                    db.event('line_lost', 'bam bo nho %.0f mm van khong thay line -> xoay tim' % ((s_c or mem_s0) - mem_s0), trip)
                elif now - t_mode > mcfg.get('memory_timeout_s', 15):
                    result, state = 'failed', 'MEMORY_TIMEOUT'
                    db.event('error', 'bam bo nho qua %.0f s -> dung' % (now - t_mode), trip)
                    break
                else:
                    vx, vy, wz = pursue(mem_ref.point_at, s_c, mcfg.get('memory_follow_speed', 60))

            if mode == 'DEXEC':
                # P3: bam quy dao ne (bo nho + lech ngang smoothstep) - giu huong than theo duong
                s_c = mem_s(dplan.mem)
                if not r['found']:
                    confirm = 0
                if s_c is None:
                    mode, t_mode = 'BLOCKED', now
                elif (s_c >= dplan.obstacle[1] + GEOM['rear'] + mcfg.get('detour_long_margin_mm', 80)
                      and r['found'] and r['g_offset_mm'] is not None and (confirm := confirm + 1) >= mcfg.get('rejoin_confirm_frames', 5)):
                    # da qua vat va camera THAY line that (line cong / re ve phia xe): bo phan quy dao doan, bam line luon
                    pc = odo.pose
                    rejoin_marks.append((pc[0], pc[1], 'nhap som %+.0f mm' % r['g_offset_mm']))
                    mode, d_f, last_err, i_err, dplan = 'FOLLOW', 0.0, r['error'], 0.0, None
                    if abs(r['g_offset_mm']) > fc.get('align_ok_mm', 15):
                        mode, t_mode = 'ALIGN', now
                    db.event('obstacle', 'da qua vat, camera thay line that (lech %+.0f mm) -> bam line, bo doan quy dao con lai' % r['g_offset_mm'], trip)
                elif s_c >= dplan.end_s():
                    mode, t_mode, confirm, rj_s0 = 'REJOIN', now, 0, s_c
                    db.event('obstacle', 'het quy dao ne -> nhap lai line (lech ngang odom %.0f mm)' % (dplan.mem.cross_track(odo.pose) or 0), trip)
                elif now - t_mode > mcfg.get('detour_timeout_s', 60):
                    result, state = 'failed', 'DETOUR_TIMEOUT'
                    db.event('error', 'ne qua %.0f s -> dung' % (now - t_mode), trip)
                    break
                else:
                    side = 1.0 if dplan.D > 0 else -1.0             # phia ne (+ trai)
                    front_blk = ob['zone'] == 'STOP' or (ob['front_mm'] is not None and ob['front_mm'] < oc.get('stop_mm', 300))
                    ct_now = abs(dplan.mem.cross_track(odo.pose) or 0.0)
                    if front_blk and ct_now >= abs(dplan.D) - 30 and getattr(dplan, 'extra', 0.0) < mcfg.get('detour_slip_extra_mm', 150):
                        # 14/12 chuyen 207-209: odometry bao DA LECH DU nhung LiDAR VAN thay vat thang truoc = banh mecanum
                        # TRUOT khi di ngang (lech that < odometry). Tin LiDAR: doi CA quy dao ne ra xa vat them, truot tiep.
                        add = min(mcfg.get('detour_slip_extra_mm', 150) - getattr(dplan, 'extra', 0.0),
                                  ct_now - abs(dplan.D) + 30 + mcfg.get('detour_slip_step_mm', 40))
                        dplan.extra = getattr(dplan, 'extra', 0.0) + add
                        dplan.D += side * add
                        if not getattr(dplan, 'extra_logged', False):
                            dplan.extra_logged = True
                            db.event('obstacle', 'dang ne: odometry bao da lech %.0f mm nhung LiDAR van thay vat thang truoc %.0f mm '
                                     '(banh truot ngang) -> truot them, doi quy dao ra xa vat' % (ct_now, ob['front_mm'] or -1), trip)
                    vx, vy, wz = pursue(dplan.point, s_c, mcfg.get('detour_speed', 80))
                    if vx > 0 and front_blk and abs(dplan.mem.cross_track(odo.pose) or 0.0) < abs(dplan.D) - 30:
                        # vat THANG TRUOC mui trong vung dung ma xe CHUA lech du khoi no -> khong duoc tien (chi truot ngang)
                        vx = 0.0
                    if front_blk and vy * side < 0:
                        vy = 0.0                                     # vat con chan truoc: KHONG BAO GIO truot ve phia vat
                    if vx > 0 and ob['front_mm'] is not None and ob['front_mm'] < oc.get('stop_mm', 300) \
                            and abs(dplan.mem.cross_track(odo.pose) or 0.0) >= abs(dplan.D) - 30 \
                            and (s_c > dplan.s_a + dplan.L_out or getattr(dplan, 'extra', 0.0) >= mcfg.get('detour_slip_extra_mm', 150)):
                        # da lech du ma VAN co vat thang truoc trong vung dung: khong phai chai -> vat MOI chan duong
                        ob_prev_mode, mode, t_mode, ob_clear_n = 'DEXEC', 'BLOCKED', now, 0
                        vx = vy = wz = 0
                        db.event('obstacle', 'dang ne: vat THANG TRUOC cach mui %.0f mm -> dung' % ob['front_mm'], trip)
                    if mode == 'DEXEC' and path_blocked(vx, vy, wz) and vx > 0:
                        # vat sat mui: chua lech du thi CHUA tien - truot ngang truoc (cung toc do)
                        lat_need = dplan.offset(s_c + PURSUIT['lookahead']) - (dplan.mem.cross_track(odo.pose) or 0.0)
                        sp = mcfg.get('detour_speed', 80) / mm_per_count
                        vx, vy = 0.0, (sp if lat_need > 0 else -sp) if abs(lat_need) > 10 else 0.0
                        if front_blk:
                            vy = side * sp                           # vat chan truoc: chi truot RA XA vat (odometry ngang co the sai)
                    if mode == 'DEXEC' and path_blocked(vx, vy, wz):
                        ob_prev_mode, mode, t_mode, ob_clear_n = 'DEXEC', 'BLOCKED', now, 0
                        vx = vy = wz = 0
                        db.event('obstacle', 'co vat MOI tren quy dao ne -> dung', trip)

            if mode == 'REJOIN':
                # P3: ve lai duong tham chieu, CAMERA phai thay line that N khung moi tin
                s_c = mem_s(dplan.mem)
                ok_line = r['found'] and (r['g_offset_mm'] is None or abs(r['g_offset_mm']) < mcfg.get('rejoin_max_offset_mm', 120))
                confirm = confirm + 1 if ok_line else 0
                if confirm >= mcfg.get('rejoin_confirm_frames', 5):
                    off_mm = r['g_offset_mm']
                    pc = odo.pose
                    rejoin_marks.append((pc[0], pc[1], 'nhap lai %+.0f mm' % (off_mm or 0)))
                    mode, d_f, last_err, i_err, dplan = 'FOLLOW', 0.0, r['error'], 0.0, None
                    if off_mm is not None and abs(off_mm) > fc.get('align_ok_mm', 15):
                        mode, t_mode = 'ALIGN', now
                    db.event('obstacle', 'NHAP LAI LINE: camera thay line, lech %s mm -> bam line tiep' % ('%+.0f' % off_mm if off_mm is not None else '?'), trip)
                elif s_c is None or s_c - rj_s0 > mcfg.get('rejoin_search_distance_mm', 400):
                    result, state = 'failed', 'REJOIN_FAILED'
                    db.event('line_lost', 'ne xong di them %.0f mm khong thay line -> dung (ERROR)' % ((s_c or rj_s0) - rj_s0), trip)
                    break
                else:
                    vx, vy, wz = pursue(dplan.mem.point_at, s_c, mcfg.get('rejoin_speed', 50))
                    if ob['front_mm'] is not None and ob['front_mm'] < oc.get('stop_mm', 300) and vx > 0:
                        ob_prev_mode, mode, t_mode, ob_clear_n = 'REJOIN', 'BLOCKED', now, 0
                        vx = vy = wz = 0
                        db.event('obstacle', 'nhap lai line: vat thang truoc cach mui %.0f mm -> dung' % ob['front_mm'], trip)
                    elif path_blocked(vx, vy, wz):
                        ob_prev_mode, mode, t_mode, ob_clear_n = 'REJOIN', 'BLOCKED', now, 0
                        vx = vy = wz = 0
                        db.event('obstacle', 'co vat tren duong nhap lai -> dung', trip)

            if mode == 'PASS':
                # chay thang song song tuyen toi khi vat da o SAU than xe (lidar) + them pass_clearance
                lean = (lateral_mm() - ob_base_lat) if (ob_base_lat is not None and link) else ob_side
                gone = (not om) or om.beside_clear('right' if lean > 0 else 'left', offset_mm=lean if ob_base_lat is not None else ob_need)
                done_mm = fwd_mm() - ob_pass0
                need_pass = oc.get('pass_min_cam_mm', 850) if ob_by_cam else oc.get('pass_min_mm', 450)
                if ob['zone'] == 'STOP':
                    mode, t_mode = 'BLOCKED', now
                    db.event('obstacle', 'gap vat can khi dang vuot -> dung', trip)
                if gone and ob_gone_at is None:
                    ob_gone_at = done_mm                  # vat vua khuat khoi tam LiDAR (mui xe): duoi xe van con ngang vat
                elif not gone:
                    ob_gone_at = None
                tail_ok = ob_gone_at is not None and done_mm - ob_gone_at >= tail_clear_mm
                if ob['zone'] == 'STOP':
                    pass
                elif gone and tail_ok and r['found'] and done_mm >= need_pass:
                    # duong line cong/re ve phia xe: da qua vat va THAY lai line -> bam line luon, khong chay thang tiep
                    mode, t_mode, confirm, ob_base_lat = 'REACQUIRE', now, 0, None
                    db.event('obstacle', 'da vuot vat (%.0f mm) va thay lai line -> bam line' % done_mm, trip)
                elif gone and tail_ok and done_mm >= need_pass:
                    mode, ob_lat0, t_mode = 'RETURN', lateral_mm(), now
                    db.event('obstacle', 'da vuot vat can (%.0f mm) -> quay ve tuyen' % done_mm, trip)
                elif done_mm > oc.get('pass_max_mm', 1500):
                    result, state = 'failed', 'PASS_TOO_LONG'
                    db.event('obstacle', 'chay song song %.0f mm van chua vuot duoc -> dung' % done_mm, trip)
                    break
                else:
                    vx = oc.get('pass_speed', 1000)

            if mode == 'RETURN':
                off = lateral_mm() - (ob_base_lat if ob_base_lat is not None else ob_lat0 - ob_side * ob_need)
                if abs(off) <= oc.get('return_tol_mm', 20):
                    mode, t_mode, confirm = 'REACQUIRE', now, 0
                    ob_base_lat = None
                    db.event('obstacle', 'da truot ve tuyen (con lech %.0f mm) -> tim lai line' % off, trip)
                else:
                    vy = -oc.get('strafe_speed', 1200) if off > 0 else oc.get('strafe_speed', 1200)
                    if abs(off) < 60:
                        vy *= 0.5                                  # cham lai khi gan ve tuyen
                    if oc.get('diag_enabled', True) and ob['zone'] == 'CLEAR':
                        import math
                        vx = abs(vy) / math.tan(math.radians(oc.get('return_deg', 45)))   # ve cheo (1 gio 30 / 10 gio 30)

            if mode == 'REACQUIRE':
                confirm = confirm + 1 if r['found'] else 0
                if confirm >= fc.get('search_confirm', 3):
                    mode, d_f, last_err, i_err = 'FOLLOW', 0.0, r['error'], 0.0
                    if r['g_offset_mm'] is not None and abs(r['g_offset_mm']) > fc.get('align_ok_mm', 15):
                        mode, t_mode = 'ALIGN', now
                    db.event('obstacle', 'tim lai duoc line sau khi ne -> bam line tiep', trip)
                elif now - t_mode > oc.get('reacquire_s', 5.0):
                    result, state = 'failed', 'REACQUIRE_FAILED'
                    db.event('line_lost', 'ne xong %.0f s khong thay lai line -> dung' % (now - t_mode), trip)
                    break
                else:
                    vx = oc.get('reacquire_speed', 400)

            if mode in ('SEARCH', 'TURN', 'LOOK') and om and ob.get('points') is not None:
                import math
                r_rot = math.hypot(cfg['geometry'].get('car_length_mm', 450) / 2, cfg['geometry'].get('car_width_mm', 340) / 2) \
                    + oc.get('rotation_margin_mm', 60)
                if mode == 'TURN' and uturn and not sc.get('uturn_check', False):
                    near = []                                 # nguoi dung 2026-11-30: quay dau o tram -> CU QUAY HET (khung rong hon tam quay)
                elif mode == 'TURN' and uturn:
                    # quay dau (tram / sau khi lui): kiem tra theo HINH XE that cho phan goc CON LAI (cho phep tram chat)
                    rest = max(0.0, sc.get('uturn_check_deg', 200) - turned)
                    clr = rot_sweep_clearance(ob['points'], turn_dir, rest, **rot_geo) if rest > 0 else 1e9
                    near = [clr] if clr < sc.get('uturn_margin_mm', 15) else []
                    r_rot = sc.get('uturn_margin_mm', 15)
                else:
                    near = [math.hypot(x, y) for x, y in ob['points'] if math.hypot(x, y) < r_rot]
                stale_r = lid.age() > oc.get('scan_timeout_s', 0.5) and not (mode == 'TURN' and uturn and not sc.get('uturn_check', False))
                if near or stale_r:
                    if not rot_blocked:
                        rot_blocked, t_rot = True, now
                        db.event('obstacle', ('KHONG XOAY (quay dau): kho ho theo hinh xe %.0f mm < %.0f mm -> dung' if (mode == 'TURN' and uturn) else
                                              'KHONG XOAY: co vat cach tam xe %.0f mm (goc xe quet toi %.0f mm) -> dung') % (
                            min(near) if near else -1, r_rot), trip)
                    if now - t_rot > oc.get('rotation_wait_s', 15):
                        result, state = 'failed', 'ROTATION_BLOCKED'
                        db.event('obstacle', 'vat can sat xe %.0f s, khong xoay duoc -> dung' % (now - t_rot), trip)
                        break
                    t_mode += dt                               # dong bang thoi gian cua trang thai xoay trong luc cho
                    vx = vy = wz = 0
                    w_cmd = 0.0
                    rot_hold = True
                else:
                    rot_blocked, rot_hold = False, False
            else:
                rot_hold = False
            if mode == 'SEARCH' and not rot_hold:
                el = now - t_mode
                if el > fc.get('search_s', 8.0):
                    result, state = 'failed', 'LINE_LOST'
                    db.event('line_lost', 'mat line, xoay tim %.1f s khong thay, xe dung' % el, trip)
                    break
                wz = fc.get('search_wz', 800) * turn_dir
                # chi nhan line hien ve phia dang xoay (bo doan line cu troi ra mep ben kia)
                ok_line = r['found'] and r['error'] * turn_dir <= fc.get('search_accept', 0.3)
                confirm = confirm + 1 if ok_line else 0
                if confirm >= fc.get('search_confirm', 3):
                    mode, d_f, last_err = 'FOLLOW', 0.0, r['error']
                    wz = 0
                    db.event('info', 'tim lai duoc line sau %.1f s' % el, trip)

            # ma nga re bao DI THANG va anh dang thay nhanh re: tam vet line bi nhanh KEO LECH (xe troi vao nhanh) ->
            # khong lai theo anh, giu huong bang gyro cua STM32 (wz = 0, hold) toi khi het thay nhanh
            straight_hold = (mode == 'FOLLOW' and trav_m < straight_until_m and link is not None
                             and (r['corner'] or now - corner_seen_t < fc.get('straight_hold_s', 0.6)))
            if straight_hold:
                wz = 0
            # ===== DIEU TOC THICH NGHI (ghi de vx theo ngu canh, roi gioi han tang/giam toc) =====
            vmax, vmin, vpt = fc['speed'], fc['slow_speed'], fc.get('point_speed', 600)
            if speed_cap:                                    # ma toc do ArUco (FAST/NORMAL/SLOW)
                vmax = min(vmax, speed_cap)
                vmin, vpt = min(vmin, vmax), min(vpt, vmax)
            if loaded:                                       # dang mang hang: cham lai toan bo (kit H10)
                ks = sc.get('loaded_speed_scale', 0.6)
                vmax, vmin, vpt = vmax * ks, vmin * ks, vpt * ks
            if mode == 'FOLLOW' and vx > 0 and r['found'] and fcmd is None:   # (M3 tu chon toc do; mat line = di thang vao tram)
                # line cang lech / nghieng -> cang cham (noi suy muot, khong nhay 2 muc nhu truoc)
                k = min(1.0, max(abs(r['error']) / fc.get('err_full', 0.5), abs(r['angle']) / fc.get('angle_full', 30)))
                vx = vmax - (vmax - vmin) * k
                # thay cuoi line trong anh -> ham dan theo vi tri dau mut (cang gan day anh cang cham)
                m0 = r['roi_top'] + fc.get('end_top_margin', 0.12)
                if r['found'] and r['top_y'] > m0:
                    f = max(0.0, (1.0 - r['top_y']) / (1.0 - m0))
                    vx = min(vx, vpt + (vmax - vpt) * f)
            elif mode == 'APPROACH' and vx > 0:
                # nga cua cang xuong gan day anh -> cang cham, toi day thi con point_speed
                f = max(0.0, min(1.0, (0.95 - corner_max_y) / 0.5))
                vx = vpt + (vmax - vpt) * f
            elif mode in ('CREEP', 'END', 'ST_CREEP') and vx > 0 and rem_mm is not None:
                # ham theo quang con lai: v = sqrt(2 a d), dung dung cho ma khong giat
                v_d = (2.0 * fc.get('creep_decel', 2000) * max(0.0, rem_mm) / mm_per_count) ** 0.5
                vx = max(fc.get('creep_min_speed', 300), min(vpt if mode != 'ST_CREEP' else sc.get('approach_speed', 1000), v_d))
            if (om or co) and ob['zone'] == 'SLOW' and mode in ('FOLLOW', 'APPROACH', 'STATION', 'ALIGN'):
                # giam toc THEO KHOANG CACH (truoc day: co vat trong 80 cm la ha thang 800 -> trong phong luc nao cung cham)
                fm = ob['front_mm']
                if fm is None:
                    slow_cap = oc.get('slow_speed', 800)
                else:
                    u = (fm - oc.get('stop_mm', 300)) / max(1.0, oc.get('slow_mm', 800) - oc.get('stop_mm', 300))
                    u = max(0.0, min(1.0, u))
                    slow_cap = oc.get('slow_speed', 800) + (vmax - oc.get('slow_speed', 800)) * u ** oc.get('slow_curve', 1.5)
                vx = min(vx, slow_cap)
                if mode == 'FOLLOW' and r['near_error'] is not None and not straight_hold and fcmd is None:
                    wz = -fc['kp'] * r['near_error']          # bo phan line o xa (co the la vat can mau xanh)
            if mode in ('STATION', 'ST_CREEP') and vx > 0:
                # vao tram: toc do CHI GIAM (gioi han LiDAR / ham cuoi), khong tang lai -> xe muot, khong "cham-nhanh-dung"
                dock_v = vx if dock_v is None else min(dock_v, vx)
                vx = dock_v
            elif mode not in ('STATION', 'ST_CREEP', 'BLOCKED'):
                dock_v = None
            if mode == 'FOLLOW' and now - turn_end_t < fc.get('post_turn_s', 1.0):
                lim = fc.get('post_turn_wz', 400)            # vua xoay xong: be lai nhe (truoc -1023 o vx 900 -> banh trong khung lai)
                wz = max(-lim, min(lim, wz))
            if mode in ('ST_ACTION', 'WAIT_CARGO', 'CARRY_LIFT'):
                vx = vy = wz = 0                            # interlock: tuyet doi khong chay khi nang/ha / cho dat hang
            if loaded and vx > vmax:
                vx = vmax
            if mode in ('DETOUR', 'RETURN', 'MEMORY', 'DEXEC', 'REJOIN'):
                v_cmd = vx                                  # ne / ve tuyen CHEO: giu thanh phan tien da tinh (truoc day bi ep = 0 -> chi chay 9 gio)
            elif mode in ('START', 'TURN', 'SEARCH', 'ST_ACTION', 'WAIT', 'BLOCKED', 'LOOK', 'WAIT_CARGO', 'CARRY_LIFT'):
                v_cmd = 0.0                                 # dung tai cho (xoay / cho / nang ha)
            else:
                v_cmd = ramp(v_cmd, vx, fc.get('accel_up', 2500), fc.get('accel_down', 2500))
            vx = v_cmd
            if mode == 'TURN':
                w_cmd = ramp(w_cmd, wz, fc.get('turn_accel', 4000), fc.get('turn_accel', 4000))
                wz = w_cmd
            else:
                w_cmd = 0.0
            wz = max(-fc['max_wz'], min(fc['max_wz'], wz))
            state = {'LOOK': 'NHIN_QUANH', 'MEMORY': 'BAM_BO_NHO', 'DEXEC': 'NE_THEO_QD', 'REJOIN': 'NHAP_LAI_LINE', 'CURVE': 'NE_CONG', 'BLOCKED': 'VAT_CAN', 'DETOUR': 'NE_NGANG', 'PASS': 'VUOT_QUA', 'RETURN': 'VE_TUYEN',
                     'REACQUIRE': 'TIM_LAI_LINE', 'WAIT': 'DUNG_CHO', 'STATION': 'TOI_TRAM', 'ST_CREEP': 'VAO_TRAM',
                     'ST_ACTION': {'WAIT_CARGO': 'CHO_HANG', 'WAIT_UNLOAD': 'CHO_LAY_HANG'}.get(sw['act'], 'NANG_HA'),
                     'WAIT_CARGO': 'CHO_HANG' if cg['phase'] != 'lift' else 'NANG_HA', 'BACK_OUT': 'LUI_RA', 'CARRY_LIFT': 'NANG_HA',
                     'START': 'START', 'ALIGN': 'CAN_NGANG', 'END': 'CUOI_LINE', 'CREEP': 'CHAY_THEM', 'FOLLOW': 'FOLLOW_LINE', 'APPROACH': 'TOI_NGA_CUA', 'TURN': 'XOAY_NGA_CUA', 'SEARCH': 'SEARCH'}[mode]
            if on_state is not None and state != cb_state:
                cb_state = state
                try:
                    on_state(state, st_act(st_id) if mode == 'ST_ACTION' and st_id is not None else None)
                except Exception:
                    pass
            if vw is not None:
                f = r['debug']
                hd = link.telem.get('heading_deg') if link and link.telem else None
                txt = '%5.1fs %s vx%d wz%+d' % (now - t0, state, vx, wz) + (' h%+.0f' % hd if hd is not None else '')
                if mode == 'TURN':
                    txt += ' xoay%.0f' % turned
                cv2.putText(f, txt, (5, f.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3)
                cv2.putText(f, txt, (5, f.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
                vw.write(f)

            if DASH['paused']:
                vx = vy = wz = 0                            # TAM DUNG tu dashboard: dung banh, dong bang dong ho trang thai
                t_mode += dt
            if link and now - dash_t >= 0.2:
                # ---- dashboard 5 Hz: trang thai + telemetry (don vi SI) ----
                dash_t = now
                try:
                    tt = link.telem
                    sp = tt.get('speed') or [0, 0, 0, 0]               # M1 rr, M2 rl, M3 fr, M4 fl (xung/s)
                    k_rpm = 60.0 / geo_m.get('enc_cpr', 3960)
                    tnow = time.monotonic()
                    if DASH['obst'] and (max(abs(x) for x in sp) < 80 or tnow - DASH['obst'][0] > 2.0):
                        # do tre dung = tu luc phat hien vat (su kien) toi luc ca 4 banh da ve ~0 (encoder, mau STM32 moi nhat)
                        t_ob, msg_ob = DASH['obst']
                        DASH['obst'] = None
                        rep.report_event('OBSTACLE_STOP', msg_ob, 'WARNING', trip_id=trip, order_id=DASH['order'],
                                         latency_ms=round(max(0.0, link.telem_time - t_ob) * 1000) if max(abs(x) for x in sp) < 80 else None)
                    pz = odo.pose if odo is not None else None
                    faults = [n for n, f in (('TIMEOUT', tt.get('timeout')), ('WDG_RESET', tt.get('wdg_reset')), ('IMU', not tt.get('imu_ok', True))) if f]
                    lat_cm = round(r['g_offset_mm'] / 10.0, 2) if (r['found'] and r.get('g_offset_mm') is not None) else None
                    bv = tt['batt_v'] if tt['batt_v'] >= cfg['battery'].get('sensor_min_v', 6.0) else None
                    common = dict(state=('PAUSED' if DASH['paused'] else state), vx=round(vx * mm_per_count / 1000, 3), vy=round(vy * mm_per_count / 1000, 3),
                                  wz=round(wz * mm_per_count / geo_m.get('lxly_mm', 274), 3), lateral_error_cm=lat_cm,
                                  obstacle_min_m=round(ob['front_mm'] / 1000, 3) if (om or co) and ob.get('front_mm') is not None else None,
                                  fps_line=round(fps, 1), battery_v=bv, lift_pos=tt['lift_pos'],
                                  x_m=round(pz[0] / 1000, 3) if pz else None, y_m=round(pz[1] / 1000, 3) if pz else None)
                    rep.report_telemetry(trip_id=trip, rpm=[round(sp[3] * k_rpm, 1), round(sp[2] * k_rpm, 1), round(sp[1] * k_rpm, 1), round(sp[0] * k_rpm, 1)],
                                         **common)
                    rep.report_status(trip_id=trip, order_id=DASH['order'], mission=' -> '.join(plan) if plan else None,
                                      station=DASH['station'], target_station=nav.target if nav else None, loaded=bool(loaded),
                                      cargo_type=args.cargo, line_found=bool(r['found']), last_marker=DASH['marker'],
                                      obstacle_zone=ob['zone'] if (om or co) else None, lift_state='BUSY' if tt.get('lift_busy') else None,
                                      estop=False, stm32_link=(time.monotonic() - link.telem_time) < 0.5, stm32_mode='BODY',
                                      stm32_faults=faults, heading_deg=tt['heading_deg'], distance_m=round(_distance_m(tt['enc'], enc0), 2),
                                      rpm=[round(sp[3] * k_rpm, 1), round(sp[2] * k_rpm, 1), round(sp[1] * k_rpm, 1), round(sp[0] * k_rpm, 1)],
                                      run_key=RUN_KEY, version='line_follow', **common)
                except Exception:
                    pass
            if link and (mode in ('ST_ACTION', 'WAIT_CARGO', 'CARRY_LIFT') or (link.telem and link.telem.get('lift_busy'))):
                # dang NANG / HA: KHONG gui STOP (firmware STOP = dung ca lift). Gui van toc 0 -> banh dung yen, lien ket con song
                link.drive(0, 0, 0, hold=False)
            elif link:
                if vx or wz or vy:
                    link.drive(int(vx), int(vy), int(wz), hold=(straight_hold or (mode == 'STATION' and st_blind_enc is not None) or (mode == 'FOLLOW' and dock_blind_enc is not None) or mode in ('CREEP', 'END', 'ST_CREEP', 'DETOUR', 'PASS', 'RETURN', 'REACQUIRE', 'CURVE', 'BACK_OUT')))
                else:
                    link.stop()
            if rec is not None:
                # ghi log thi nghiem: put_nowait vao hang doi, luong rieng ghi file -> khong cham vong dieu khien
                tt = (link.telem if link else None) or {}
                acc, gyr = tt.get('acc') or ('', '', ''), tt.get('gyro') or ('', '', '')
                pz = odo.pose if odo is not None else None
                try:
                    rec.log({'frame': frame_i, 'mode': mode, 'state': state, 'method': args.method, 'found': int(r['found']),
                             'err_img': round(r['error'], 4) if r['found'] else '', 'near_err': r.get('near_error'),
                             'g_offset_mm': r.get('g_offset_mm'), 'g_angle_deg': r.get('g_angle'), 'area_px': r.get('area'),
                             'corner': int(bool(r.get('corner'))), 'proc_ms': round((time.perf_counter() - t_proc) * 1000, 2),
                             'fps': round(fps, 1), 'vx': int(vx), 'vy': int(vy), 'wz': int(wz),
                             'x_mm': round(pz[0], 1) if pz else '', 'y_mm': round(pz[1], 1) if pz else '',
                             'th_rad': round(pz[2], 4) if pz else '',
                             'heading_deg': tt.get('heading_deg', ''), 'enc_mean': round(sum(tt['enc']) / 4.0, 1) if tt.get('enc') else '',
                             'ax': acc[0], 'ay': acc[1], 'az': acc[2], 'gx': gyr[0], 'gy': gyr[1], 'gz': gyr[2],
                             'lift_pos': tt.get('lift_pos', ''), 'batt_v': tt.get('batt_v', ''),
                             'telem_age_ms': round((time.monotonic() - link.telem_time) * 1000) if link else '',
                             'ob_zone': ob['zone'] if (om or co) else '', 'ob_front_mm': ob.get('front_mm') if (om or co) else '',
                             'lid_zone': lid_zone if om else '', 'lid_front_mm': lid_front if om else '',
                             'cam_zone': cst['zone'] if co else '', 'cam_front_mm': cst.get('front_mm') if co else '',
                             **(fcmd['log'] if fcmd is not None else (fus.conf_log() if fus is not None else {}))}, frame)
                except Exception as ex:                     # ghi log loi khong duoc anh huong xe, nhung phai biet
                    rec.log_errors = getattr(rec, 'log_errors', 0) + 1
                    if rec.log_errors == 1:
                        db.event('error', 'ghi log thi nghiem loi: %r' % ex, trip)

            # ----- dashboard: anh debug + trang thai (~5 lan/s) -----
            frames += 1
            if now - fps_t >= 1.0:
                fps, frames, fps_t = frames / (now - fps_t), 0, now
                print('%5.1f s %-12s fps %4.1f | line %s lech %+.2f nga cua %s | vx %4d vy %+5d wz %+5d%s' % (
                    now - t0, state, fps, 'CO ' if r['found'] else 'MAT', r['error'],
                    ('%s y%.2f' % ('T' if r['corner_dir'] > 0 else 'P', r['corner_y'])) if r['corner'] else '-  ', vx, vy, wz,
                    (' | vat can %s %s mm (cam %s) T%s P%s' % (ob['zone'], '%.0f' % ob['front_mm'] if ob['front_mm'] is not None else '-',
                     cst['zone'], 'trong' if ob['left_free'] else 'chan', 'trong' if ob['right_free'] else 'chan')) if (om or co) else ''), flush=True)
            if link and now - tel_t >= tel_period:
                # ---- telemetry ~2 lan/s vao DB (bieu do chi tiet chuyen tren dashboard) ----
                tel_t = now
                tt = link.telem
                pz = odo.pose if odo is not None else (None, None, None)
                try:
                    db.log_telem(trip, state=state, vx=float(vx), vy=float(vy), wz=float(wz),
                                 line_err=round(float(r['error']), 3) if r['found'] else None,
                                 front_mm=round(ob['front_mm']) if (om or co) and ob.get('front_mm') is not None else None,
                                 zone=ob['zone'] if (om or co) else None, battery_v=tt['batt_v'], heading=tt['heading_deg'],
                                 fps=round(fps, 1), lift_pos=tt['lift_pos'],
                                 x_mm=round(pz[0], 1) if pz[0] is not None else None, y_mm=round(pz[1], 1) if pz[1] is not None else None)
                except Exception:
                    pass
            if mode == 'FOLLOW' and vx > max_vx:
                max_vx = vx
            if frames % 6 == 0:
                cv2.imwrite('cam_tmp.jpg', r['debug'])
                os.replace('cam_tmp.jpg', 'cam.jpg')
                t = link.telem if link else None
                dist = _distance_m(t['enc'], enc0) if t else 0.0
                db.set_status(state=state, trip_id=trip, item=args.item, dst=dst, line_found=r['found'],
                              loaded=loaded, mission_step=('%d/%d' % (step_i, len(steps))) if steps else None,
                              target=nav.target if nav else None, plan=plan, speed_cap=round(speed_cap) if speed_cap else None,
                              lift_pos=t['lift_pos'] if t else None,
                              line_error=round(r['error'], 3), fps=round(fps, 1), distance_m=round(dist, 2),
                              battery_v=t['batt_v'] if t else None, heading=t['heading_deg'] if t else None,
                              speed=t['speed'] if t else None, imu_ok=t['imu_ok'] if t else None,
                              obstacle=ob['zone'] if (om or co) else None, obstacle_mm=round(ob['front_mm']) if (om or co) and ob['front_mm'] is not None else None)
                if t and t['batt_v'] >= cfg['battery'].get('sensor_min_v', 6.0) and now - last_bat > cfg['battery']['log_every_s']:
                    last_bat = now
                    db.log_battery(t['batt_v'])
                    if t['batt_v'] < cfg['battery']['low_v'] and battery_percent(t['batt_v']) < 10:
                        db.event('low_battery', 'pin %.2f V' % t['batt_v'], trip)
    except KeyboardInterrupt:
        state, result = 'STOPPED', 'aborted'
    finally:
        if lid:
            lid.close()
        if link:
            link.stop()
            time.sleep(0.3)
            dist = _distance_m(link.telem['enc'], enc0) if link.telem else None
            if shared:
                link.on_telem = None                   # bo odometry cua chuyen nay, link van mo cho main.py
            else:
                link.close()
        else:
            dist = None
        cap.release()
        camlock.release(cam_lock)                       # het chuyen: camera tra lai cho xem truoc
        if vw is not None:
            vw.release()
        if vraw is not None:
            vraw.release()
        if mem is not None:
            try:
                os.makedirs('logs', exist_ok=True)
                with open(os.path.join('logs', 'pose_%04d.csv' % trip), 'w') as fpl:
                    fpl.write('khung,t,x_mm,y_mm,th_rad,mode\n')
                    for q in pose_log:
                        fpl.write(','.join(str(v) for v in q) + '\n')
                obst = [p for pl in dplans for p in getattr(pl, 'pts', [])]
                dl = mem.drift_log
                ttl = 'chuyen %d | bo nho %.2f m, %d nut | hieu chinh troi: %d lan, TB %.1f mm, max %.1f mm, tong %.0f/%.0f mm' % (
                    trip, mem.length() / 1000, len(mem.nodes), len(drift_seen),
                    (sum(abs(v) for v in drift_seen) / len(drift_seen)) if drift_seen else 0, max([abs(v) for v in drift_seen] or [0]),
                    odo.corr[0], odo.corr[1])
                MN.draw_png(os.path.join('logs', 'mem_%04d.png' % trip), mem, pose_log, dplans, obst, rejoin_marks, ttl)
                mem.save(os.path.join('logs', 'mem_%04d.json' % trip), {'trip': trip, 'drift': drift_seen[-200:]})
                with open(os.path.join('logs', 'drift_%04d.csv' % trip), 'w') as fd:
                    fd.write('t,lech_ngang_mm,lech_goc_do\n')
                    for q in dl:
                        fd.write('%.2f,%.1f,%.2f\n' % (q[0] - t0, q[1], q[2]))
                print(ttl, flush=True)
                if args.route and result == 'ok':
                    os.makedirs('maps', exist_ok=True)
                    mem.save(os.path.join('maps', 'route_%s.json' % args.route), {'trip': trip})
                    print('da luu tuyen maps/route_%s.json' % args.route, flush=True)
            except Exception as ex:                     # log loi, khong chan viec dung xe
                print('luu bo nho loi: %r' % ex, flush=True)
        db.end_trip(trip, result, dist)
        try:
            if DASH['order']:
                rep.report_order(DASH['order'], 'DONE' if result == 'ok' else ('CANCELLED' if result == 'aborted' else 'FAILED'),
                                 step='END', detail=state)
            if result != 'ok':
                rep.report_event('MISSION_FAILED' if result == 'failed' else 'INFO', 'Ket thuc chuyen %d: %s' % (trip, state),
                                 'ERROR' if result == 'failed' else 'INFO', trip_id=trip, order_id=DASH['order'])
            rep.report_status(state='IDLE', trip_id=None, order_id=None, run_key=RUN_KEY, version='line_follow')
            rep.close(1.0)
        except Exception:
            pass
        try:
            tr = db.trip(trip)
            dur = (tr['end_ts'] - tr['start_ts']) if tr and tr.get('end_ts') else None
            mp4 = None
            if vw is not None:
                mp4 = os.path.join(vc.get('dir', 'videos'), 'mp4', 'trip_%04d.mp4' % trip)
                import subprocess
                subprocess.Popen(['python3', 'video_mp4.py', vpath], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 stdin=subprocess.DEVNULL, start_new_session=True, cwd=HERE)     # nen nen, khong chan ket thuc
            png = os.path.join('logs', 'mem_%04d.png' % trip)
            db.finish_trip_meta(trip, state=state, duration_s=round(dur, 1) if dur else None, max_speed=round(max_vx),
                                avg_speed=round((dist or 0) / dur, 3) if dur and dist else None, video=mp4,
                                mem_png=png if os.path.exists(png) else None, loaded=int(bool(loaded)))
        except Exception as ex:
            print('ghi chi so chuyen loi: %r' % ex, flush=True)
        db.set_status(state=state, trip_id=None, line_found=False)
        if rec is not None:
            try:
                d_rec = rec.close(result=result, state=state, extra={'distance_m': round(dist, 3) if dist else None,
                                                                     'log_errors': getattr(rec, 'log_errors', 0)})
                print('log thi nghiem: %s (%d khung, %d anh, bo %d)' % (d_rec, rec.frames, rec.images, rec.dropped), flush=True)
            except Exception as ex:
                print('dong log thi nghiem loi: %r' % ex, flush=True)
        print('Ket thuc: %s (%s)' % (state, result))
    return state, result


def rot_sweep_clearance(points, direction, deg, front=240.0, rear=210.0, half_w=170.0, head_x=280.0, head_r=40.0, step=3.0):
    """Xoay tai cho `deg` do theo chieu `direction` (+1 trai / -1 phai): khoang ho NHO NHAT (mm) giua cac diem LiDAR
    (khung xe, mm) va HINH XE that (than chu nhat front/rear/half_w + dau LiDAR tron o mui). Am = dam.
    Diem phia sau LiDAR mu (115-245 do) khong co trong points -> khong kiem tra duoc phia sau."""
    import math
    best = 1e9
    pts = [(x, y) for x, y in points if math.hypot(x, y) < max(front, head_x + head_r, rear) + half_w + 200]
    if not pts:
        return best
    n = max(1, int(abs(deg) / step))
    for k in range(n + 1):
        a = -direction * math.radians(deg * k / n)       # xe quay +a -> diem (trong khung xe) quay -a
        c, s = math.cos(a), math.sin(a)
        for x, y in pts:
            u, v = x * c - y * s, x * s + y * c
            dx = max(u - front, -rear - u, 0.0)
            dy = max(abs(v) - half_w, 0.0)
            d_body = math.hypot(dx, dy) if (dx or dy) else -min(front - u, u + rear, half_w - abs(v))
            d = min(d_body, math.hypot(u - head_x, v) - head_r)
            if d < best:
                best = d
    return best


def cam2_line(c2cfg):
    """So do line moi nhat cua camera 2 (cam2_line.json). Cu / tin cay thap / khong thay -> None."""
    try:
        with open(c2cfg.get('line_json', 'cam2_line.json')) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if (not d.get('found') or time.time() - float(d.get('ts', 0)) > c2cfg.get('max_age_s', 0.25)
            or float(d.get('conf', 0)) < c2cfg.get('min_conf', 0.4)):
        return None
    return d


def _distance_m(enc, enc0):
    """Quang duong tien trung binh 4 banh (m). ~3960 xung / vong banh 80 mm."""
    d = sum(a - b for a, b in zip(enc, enc0)) / 4
    return abs(d) / 3960 * 3.14159 * 0.080


if __name__ == '__main__':
    main()
