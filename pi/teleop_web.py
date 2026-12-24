#!/usr/bin/env python3
"""Lai tay tu DASHBOARD (ban phim tren web). Chi chay khi nguoi dung bam "Bat lai tay" (lenh TELEOP_START ->
command_client.py khoi dong file nay); "Tat lai tay" (TELEOP_STOP) / STOP / het thoi gian -> thoat, nha cong STM32.

An toan (xe tu quyet dinh, web chi la yeu cau):
  - Doc lenh moi nhat GET /api/teleop/cmd ~20 Hz. Lenh cu hon teleop_web.max_age_s (0.3 s) hoac backend khong tra loi
    -> van toc 0 (mat mang, dong tab, chuyen tab, nha phim deu dung xe). STM32 cung tu dung khi mat UART.
  - Toc do toi da theo muc slow/normal/fast trong config.yaml (teleop_web:), tang toc tu tu (ramp).
  - LiDAR: chan thanh phan chuyen dong DI VE PHIA vat (toi / sang ngang) khi vat trong vung dung; lui: LiDAR MU phia sau
    -> chi cho lui o muc cham.
  - File STOP / SIGTERM / loi bat ky -> dung banh roi thoat.
  - Nang/ha (nut tren web -> lift trong /api/teleop/cmd): CHI khi banh dung yen; trong luc nang/ha KHOA LAI (van toc 0).
    Dung chung lift.py + lift_state.json voi main.py -> khong nang qua max_height_steps, khong ha qua DAY.
"""
import json
import os
import signal
import sys
import threading
import time
import urllib.error
import urllib.request

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
from db import AgvDB                     # noqa: E402
from lift import LiftController, LiftError   # noqa: E402
from reporter import Reporter            # noqa: E402
from stm32_link import Stm32Link         # noqa: E402

CFG = yaml.safe_load(open('config.yaml'))
TC = CFG.get('teleop_web', {}) or {}
RUN = {'on': True, 'why': ''}


def _term(signum, frame):
    RUN.update(on=False, why='tat lai tay (SIGTERM)')


def get_cmd(base, token):
    req = urllib.request.Request(base + '/api/teleop/cmd', headers={'X-Ingest-Token': token})
    with urllib.request.urlopen(req, timeout=0.15) as r:
        return json.loads(r.read())


def ramp(cur, want, step):
    return want if abs(want - cur) <= step else cur + (step if want > cur else -step)


def clip_by_lidar(vx, vy, pts, geo, tc):
    """Bo thanh phan chuyen dong di VE PHIA vat gan (diem LiDAR he xe: x toi, y trai, tu tam xe). Tra ve (vx, vy, ly do)."""
    front = geo.get('front_extent_mm', 320)
    half_w = geo.get('car_width_mm', 430) / 2.0
    half_l = geo.get('car_length_mm', 450) / 2.0
    stop_f, stop_s = tc.get('stop_front_mm', 250), tc.get('stop_side_mm', 120)
    why = []
    if vx > 0 and any(front < x < front + stop_f and abs(y) < half_w for x, y in pts):
        vx, _ = 0, why.append('vat phia truoc < %d mm' % stop_f)
    if vy > 0 and any(half_w < y < half_w + stop_s and -half_l < x < front for x, y in pts):
        vy, _ = 0, why.append('vat ben trai < %d mm' % stop_s)
    if vy < 0 and any(-half_w - stop_s < y < -half_w and -half_l < x < front for x, y in pts):
        vy, _ = 0, why.append('vat ben phai < %d mm' % stop_s)
    return vx, vy, ', '.join(why)


def main():
    signal.signal(signal.SIGTERM, _term)
    dc = CFG.get('dashboard', {})
    rep = Reporter.from_config(CFG)
    base, token = dc.get('url', 'http://127.0.0.1:8000').rstrip('/'), rep.token or ''
    if os.path.exists('STOP'):
        sys.exit('Con file STOP - xoa loi truoc khi lai tay')
    link = Stm32Link(CFG['serial_port'])          # cong dang bi chuong trinh khac giu -> RuntimeError, khong chay
    time.sleep(0.5)
    if not link.telem:
        link.close()
        sys.exit('Khong co telemetry STM32')
    lid = om = None
    oc = CFG.get('obstacle', {})
    geo = dict(CFG.get('geometry', {}))
    geo['front_extent_mm'] = oc.get('front_extent_mm', 320)
    if TC.get('use_lidar', True) and oc.get('enabled'):
        try:
            from lidar import Lidar
            from obstacle import ObstacleMonitor
            om = ObstacleMonitor(oc, geo.get('car_length_mm', 450), geo.get('car_width_mm', 430), geo.get('car_rear_mm'))
            lid = Lidar(CFG['lidar']['port'], CFG['lidar']['baud']).start()
            if not lid.wait_ready(oc.get('lidar_wait_s', 3.0), oc.get('lidar_retries', 3), log=lambda m: print(m, flush=True)):
                lid.close()
                lid = om = None
                print('LiDAR khong co du lieu -> lai tay chi o muc CHAM', flush=True)
        except Exception as e:                      # LiDAR loi: van lai duoc nhung chi cham
            lid = om = None
            print('LiDAR loi (%s) -> lai tay chi o muc CHAM' % e, flush=True)
    lift = LiftController(link, CFG.get('lift', {}), db=AgvDB(CFG['database']))
    lj = {'th': None, 'want': None, 'last_id': None, 'msg': ''}    # nang/ha dang chay (thread) / yeu cau da xu ly

    def lift_job(up, n, label):
        try:
            r = lift.move(up, n, stop_check=lambda: 'file STOP' if os.path.exists('STOP') else (None if RUN['on'] else 'tat lai tay'),
                          note='lai tay: ' + label)
            lj['msg'] = '%s: %s, cang o %d buoc' % (label, 'xong' if r['ok'] else 'LOI ' + str(r['reason']), r['height'])
            rep.report_event('LIFT_DONE' if r['ok'] else 'LIFT_ERROR', 'Lai tay - ' + lj['msg'], 'INFO' if r['ok'] else 'WARNING')
        except LiftError as e:
            lj['msg'] = '%s: tu choi - %s' % (label, e)
            rep.report_event('COMMAND_REJECTED', 'Lai tay - ' + lj['msg'], 'WARNING')
        except Exception as e:
            lj['msg'] = '%s: loi %s' % (label, e)
            rep.report_event('LIFT_ERROR', 'Lai tay - ' + lj['msg'], 'WARNING')
        print(lj['msg'], flush=True)

    speeds = TC.get('speeds', {})
    max_age = TC.get('max_age_s', 0.3)
    idle_exit = TC.get('idle_exit_s', 180)
    acc = TC.get('accel', 8000)                     # tang toc, xung/s moi giay
    dec = TC.get('decel', 15000)                    # giam toc / dung (nha phim -> dung gon)
    period = TC.get('period_s', 0.02)               # doc lenh 50 Hz (localhost ~3 ms)
    vx = vy = wz = 0.0
    last_move = time.monotonic()
    last_rep = 0.0
    last_why = ''
    rep.report_event('INFO', 'Bat lai tay tu dashboard', 'INFO')
    print('lai tay: san sang (LiDAR %s)' % ('CO' if om else 'KHONG - chi cham'), flush=True)
    try:
        t_prev = time.monotonic()
        while RUN['on']:
            now = time.monotonic()
            dt, t_prev = now - t_prev, now
            if os.path.exists('STOP'):
                RUN.update(on=False, why='file STOP')
                break
            want = (0.0, 0.0, 0.0)
            c = None
            try:
                c = get_cmd(base, token)
            except (urllib.error.URLError, OSError, ValueError):
                c = None
            lvl = 'slow'
            lr = (c or {}).get('lift')
            if lr and lj['last_id'] is None:
                lj['last_id'] = lr['id']                 # yeu cau cu (truoc khi bat lai tay) -> bo qua
            elif lr and lr['id'] != lj['last_id'] and time.time() - lr.get('ts', 0) < 5.0:
                lj['last_id'] = lr['id']
                if lj['th'] is not None and lj['th'].is_alive():
                    rep.report_event('COMMAND_REJECTED', 'Lai tay: lift dang chay lenh khac', 'WARNING')
                else:
                    up = lr['action'] == 'up'
                    n = lift.parse_amount(lr['amount']) if lr.get('amount') else None
                    label = ('NANG' if up else 'HA') + (' ' + lr['amount'] if lr.get('amount') else (' chuan' if up else ' ve day'))
                    lj['want'] = (up, n, label)          # cho banh dung han roi moi chay (xem duoi)
            elif lr:
                lj['last_id'] = lr['id']
            lifting = (lj['th'] is not None and lj['th'].is_alive()) or lj['want'] is not None
            if lifting:
                c = None                                 # KHOA LAI trong luc nang/ha
            if c and c.get('age_s') is not None and c['age_s'] <= max_age:
                lvl = c.get('speed', 'slow') if c.get('speed') in speeds else 'slow'
                if om is None:
                    lvl = 'slow'
                sp = speeds.get(lvl, {'v': 800, 'wz': 600})
                k = lambda a: max(-1.0, min(1.0, float(a or 0)))
                want = (k(c.get('vx')) * sp['v'], k(c.get('vy')) * sp['v'], k(c.get('wz')) * sp['wz'])
            wx, wy, ww = want
            if wx < 0:                                   # lui: LiDAR mu phia sau -> toi da muc cham
                wx = max(wx, -speeds.get('slow', {'v': 800})['v'])
            why = ''
            if om is not None:
                if lid.age() > oc.get('scan_timeout_s', 0.5):
                    wx, wy, ww, why = 0.0, 0.0, 0.0, 'mat du lieu LiDAR'
                else:
                    ob = om.update(lid.scan, now)
                    wx, wy, why = clip_by_lidar(wx, wy, ob.get('points') or [], geo, TC)
            if why and why != last_why:
                rep.report_event('OBSTACLE_STOP', 'Lai tay: %s -> chan huong do' % why, 'WARNING')
            last_why = why
            def rp(cur, want):                           # xa 0 hon = tang toc; ve 0 / doi chieu = giam toc (manh hon)
                return ramp(cur, want, (acc if abs(want) > abs(cur) and want * cur >= 0 else dec) * dt)
            vx, vy, wz = rp(vx, wx), rp(vy, wy), rp(wz, ww)
            if wx == 0 and wy == 0 and ww == 0 and (abs(vx) < 1 and abs(vy) < 1 and abs(wz) < 1):
                vx = vy = wz = 0.0
            if lj['want'] is not None and not (vx or vy or wz) and lift.wheels_still():
                up, n, label = lj['want']
                lj['want'] = None
                lj['msg'] = label + ': dang chay'
                lj['th'] = threading.Thread(target=lift_job, args=(up, n, label), daemon=True)
                lj['th'].start()
                last_move = now
            if lj['th'] is not None and lj['th'].is_alive():
                last_move = now                          # dang nang/ha: lift.move tu lo lenh banh (dung yen), khong gui them
            elif vx or vy or wz:
                link.drive(int(vx), int(vy), int(wz), hold=False)
                last_move = now
            else:
                link.drive(0, 0, 0, hold=False)          # van toc 0, giu lien ket song (khong STOP: khong chot loi)
            if now - last_move > idle_exit:
                RUN.update(on=False, why='khong lai %d s -> tu tat' % idle_exit)
                break
            if now - last_rep >= 0.2:
                last_rep = now
                t = link.telem or {}
                busy_l = lj['th'] is not None and lj['th'].is_alive()
                rep.report_status(state='LAI_TAY', stm32_mode='TELEOP', estop=False, detail=why or lvl, teleop_speed=lvl,
                                  teleop_lidar=om is not None, lift_pos=t.get('lift_pos'), lift_height=lift.height,
                                  lift_max=lift.max_height(), lift_std=lift.standard_steps(), lift_msg=lj['msg'],
                                  lift_state='BUSY' if busy_l else 'IDLE', heading_deg=t.get('heading_deg'),
                                  vx=round(vx * 0.0635 / 1000, 3), vy=round(vy * 0.0635 / 1000, 3), version='teleop_web')
            time.sleep(period)
    except Exception as e:
        RUN['why'] = 'loi: %s' % e
        raise
    finally:
        RUN['on'] = False
        if lj['th'] is not None:
            lj['th'].join(timeout=3.0)                   # lift.move thay stop_check -> dung stepper, ghi do cao
        try:
            link.stop()
        finally:
            link.close()
            if lid:
                lid.close()
            rep.report_event('INFO', 'Tat lai tay (%s)' % (RUN['why'] or 'ket thuc'), 'INFO')
            rep.report_status(state='IDLE', estop=os.path.exists('STOP'), version='teleop_web')
            rep.close()
            print('lai tay: tat (%s)' % RUN['why'], flush=True)


if __name__ == '__main__':
    main()
