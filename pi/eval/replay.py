#!/usr/bin/env python3
"""Chay lai OFFLINE phan nhan dien / uoc luong tren du lieu da ghi (khong can chay xe lai).

    python3 -m eval.replay runs/<lan_chay> [--pipe detector] [--pipe confidence] ...
    -> runs/<lan_chay>/replay_<pipe>.csv
    python3 -m eval.replay videos/raw/trip_0108_raw.avi --pipe confidence [--step 3]
    -> videos/raw/trip_0108_raw_confidence.csv   (video chuyen cu, cau hinh HIEN TAI)

Dung cau hinh CHUP LUC CHAY (config.yaml + ground_calib.json trong thu muc lan chay) -> so sanh cong bang
khi da sua tham so. Gioi han: chi chay lai NHAN DIEN + UOC LUONG; khong tai tao duoc vong kin (lenh dieu khien
thay doi -> xe di duong khac) -> M2 (may trang thai) chi so sanh bang lan chay that.
Anh lay mau image_hz (khong phai moi khung) -> bo loc theo thoi gian chay tren chuoi thua hon luc chay that.
"""
import argparse
import csv
import json
import os
import sys
import time

import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)


def load_run(run_dir):
    """-> (cfg, gcal, rows co anh). cfg/gcal lay tu ban chup trong lan chay, khong co thi lay ban hien tai."""
    def pick(name):
        p = os.path.join(run_dir, name)
        return p if os.path.exists(p) else os.path.join(HERE, name)
    cfg = yaml.safe_load(open(pick('config.yaml')))
    gp = pick('ground_calib.json')
    gcal = json.load(open(gp)) if os.path.exists(gp) else None
    with open(os.path.join(run_dir, 'frames.csv')) as f:
        rows = [r for r in csv.DictReader(f) if r.get('img')]
    return cfg, gcal, rows


def pipe_detector(cfg, gcal):
    """Detector hien tai (line_vision.LineDetector). Tra ve ham(frame, row) -> dict."""
    from line_vision import LineDetector
    det = LineDetector(dict(cfg['line']), gcal)

    def run(frame, row):
        t = time.perf_counter()
        r = det.process(frame)
        return {'found': int(r['found']), 'err_img': round(r['error'], 4) if r['found'] else '',
                'g_offset_mm': round(r['g_offset_mm'], 1) if r.get('g_offset_mm') is not None else '',
                'g_angle_deg': round(r['g_angle'], 2) if r.get('g_angle') is not None else '',
                'area_px': r.get('area', 0), 'proc_ms': round((time.perf_counter() - t) * 1000, 2)}
    return run


def pipe_confidence(cfg, gcal):
    """Do tin cay camera c (fusion/camera_confidence.py) + ket qua detector tren CUNG khung (dung chung mask)."""
    from fusion.camera_confidence import CameraConfidence
    from line_vision import LineDetector
    det = LineDetector(dict(cfg['line']), gcal)
    cc = CameraConfidence(cfg.get('fusion', {}), cfg['line'], gcal)

    def run(frame, row):
        t = time.perf_counter()
        r = det.process(frame)
        t1 = time.perf_counter()
        c = cc.update(frame)
        out = {'found': int(r['found']),
               'g_offset_mm': round(r['g_offset_mm'], 1) if r.get('g_offset_mm') is not None else '',
               'g_angle_deg': round(r['g_angle'], 2) if r.get('g_angle') is not None else ''}
        out.update({k: round(float(c[k]), 4) for k in CameraConfidence.KEYS})
        out.update(proc_ms=round((t1 - t) * 1000, 2), conf_ms=round((time.perf_counter() - t1) * 1000, 2))
        return out
    return run


def pipe_kalman(cfg, gcal):
    """M3 NGOAI VONG (open-loop): detector + c + Kalman tren anh + tu the odometry DA GHI (x_mm, y_mm, th_rad).
    So sanh uoc luong (kf_d_mm) voi do tho (g_offset_mm) va nhan tay. Lenh v/wz chi de tham khao (khong lai duoc xe).
    Can anh 'all' (khung lien tiep); anh lay mau 10 Hz -> buoc du doan dai hon luc chay that."""
    from fusion.onboard import OnboardFusion
    from line_vision import LineDetector
    geo = cfg.get('geometry', {})
    mpc = 3.14159 * geo.get('wheel_diam_mm', 80) / geo.get('enc_cpr', 3960)
    det = LineDetector(dict(cfg['line']), gcal)
    fus = OnboardFusion(cfg, 'M3', gcal, mpc, geo.get('lxly_mm', 274))
    st = {'prev_frame': None}

    def run(frame, row):
        def fl(k):
            try:
                return float(row.get(k))
            except (TypeError, ValueError):
                return None
        r = det.process(frame)
        fus.confidence(frame, det.last_mask)
        fi = int(row.get('frame') or 0)
        fresh = st['prev_frame'] is None or row.get('mode') != 'FOLLOW'
        st['prev_frame'] = fi
        pose = (fl('x_mm'), fl('y_mm'), fl('th_rad')) if fl('x_mm') is not None else None
        o = fus.step(fl('t') or 0.0, r, frame, pose, fresh)
        out = {'mode': row.get('mode', ''), 'found': int(r['found']),
               'g_offset_mm': round(r['g_offset_mm'], 1) if r.get('g_offset_mm') is not None else ''}
        out.update(o['log'])
        out.update(m3_state=o['state'] or '', m3_lost=int(o['lost']), m3_vx=round(o['vx']), m3_wz=round(o['wz']))
        return out
    return run


# Them pipeline moi bang cach dang ky vao day: ten -> ham(cfg, gcal) -> run(frame, row)
PIPELINES = {'detector': pipe_detector, 'confidence': pipe_confidence, 'kalman': pipe_kalman}


def iter_video(path, step=1):
    """Doc thang video chuyen cu (videos/raw/trip_NNNN_raw.avi, anh GOC 30 fps) -> (row, frame)."""
    import cv2
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    i = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % step == 0:
            yield {'frame': i, 't': round(i / fps, 3), 'img': ''}, f
        i += 1
    cap.release()


def replay_video(path, pipe='confidence', step=3, out_csv=None):
    """Chay pipeline tren video (dung config.yaml + ground_calib.json HIEN TAI) -> <video>_<pipe>.csv."""
    cfg = yaml.safe_load(open(os.path.join(HERE, 'config.yaml')))
    gp = os.path.join(HERE, 'ground_calib.json')
    gcal = json.load(open(gp)) if os.path.exists(gp) else None
    run = PIPELINES[pipe](cfg, gcal)
    out = [dict({'frame': r['frame'], 't': r['t']}, **run(f, r)) for r, f in iter_video(path, step)]
    if out:
        fn = out_csv or os.path.splitext(path)[0] + '_%s.csv' % pipe
        with open(fn, 'w', newline='') as fo:
            w = csv.DictWriter(fo, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)
    return out


def replay(run_dir, pipe='detector', out_name=None):
    import cv2
    cfg, gcal, rows = load_run(run_dir)
    run = PIPELINES[pipe](cfg, gcal)
    out = []
    for r in rows:
        im = cv2.imread(os.path.join(run_dir, 'img', r['img']))
        if im is None:
            continue
        res = run(im, r)
        out.append(dict({'frame': r.get('frame', ''), 't': r.get('t', ''), 'img': r['img']}, **res))
    if out:
        fn = os.path.join(run_dir, out_name or 'replay_%s.csv' % pipe)
        with open(fn, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--pipe', action='append', choices=sorted(PIPELINES), help='mac dinh: detector')
    ap.add_argument('--step', type=int, default=3, help='video: lay 1 khung moi STEP khung (mac dinh 3 = 10 Hz)')
    a = ap.parse_args()
    for d in a.runs:
        for p in a.pipe or ['detector']:
            res = replay_video(d, p, a.step) if os.path.isfile(d) else replay(d, p)
            found = sum(int(x.get('found') or 0) for x in res)
            ms = [float(x['proc_ms']) for x in res if x.get('proc_ms') not in (None, '')]
            print('%s [%s]: %d anh, thay line %d (%.0f%%), %.1f ms/anh' % (
                os.path.basename(d.rstrip('/')), p, len(res), found, 100.0 * found / len(res) if res else 0,
                sum(ms) / len(ms) if ms else 0))


if __name__ == '__main__':
    main()
