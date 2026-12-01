#!/usr/bin/env python3
"""Xem truoc camera bam line LUC XE RANH (chinh goc camera tu dashboard). Chay thuong truc: systemd user agv-campreview.

Chi mo camera khi:
  1. co nguoi dang xem (dashboard GET /api/camera.jpg cham file cam.jpg.demand trong DEMAND_S giay gan nhat), va
  2. khong co chuyen chay (khoa camlock trong + khong co yeu cau nhuong).
Chuyen chay bat dau -> nha camera ngay (camlock). Ghi cam.jpg (co ve nhan dien line) ~PREVIEW_FPS anh/s, ghi nguyen tu.
Khong dieu khien xe, khong mo UART.
"""
import json
import os
import time

import cv2
import yaml

import camlock
from line_vision import LineDetector
from markers import MarkerDetector

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
DEMAND_S = 5.0
PREVIEW_FPS = 5.0


def demand_age():
    try:
        return time.time() - os.stat('cam.jpg.demand').st_mtime
    except OSError:
        return 1e9


def open_camera(cfg):
    cap = cv2.VideoCapture(cfg['camera']['index'], cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg['camera']['width'])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg['camera']['height'])
    cap.set(cv2.CAP_PROP_FPS, cfg['camera']['fps'])
    return cap if cap.isOpened() else None


def main():
    lock = cap = det = mk = None
    last_log = ''

    def log(m):
        nonlocal last_log
        if m != last_log:
            print(time.strftime('%H:%M:%S'), m, flush=True)
            last_log = m

    def stop():
        nonlocal lock, cap
        if cap is not None:
            cap.release()                 # nha thiet bi TRUOC roi moi nha khoa
            cap = None
        camlock.release(lock)
        lock = None

    try:
        while True:
            want = demand_age() < DEMAND_S and not camlock.trip_requested()
            if cap is None:
                if want:
                    lock = camlock.try_lock()
                    if lock is None:
                        log('co nguoi xem nhung camera dang duoc chuyen chay dung -> cho')
                    else:
                        cfg = yaml.safe_load(open('config.yaml'))
                        gcal = json.load(open('ground_calib.json')) if os.path.exists('ground_calib.json') else None
                        det = LineDetector(dict(cfg['line']), gcal)
                        mk = MarkerDetector(cfg['aruco'])
                        cap = open_camera(cfg)
                        if cap is None:
                            log('khong mo duoc camera')
                            camlock.release(lock)
                            lock = None
                            time.sleep(2.0)
                        else:
                            log('mo camera xem truoc')
                time.sleep(0.2)
                continue
            if not want:
                stop()
                log('nha camera (%s)' % ('chuyen chay can camera' if camlock.trip_requested() else 'khong ai xem'))
                continue
            t0 = time.monotonic()
            ok, frame = cap.read()
            if not ok:
                stop()
                log('mat hinh camera -> mo lai sau')
                time.sleep(1.0)
                continue
            r = det.process(frame)
            img = r['debug']
            ms = mk.detect(frame)                         # doc ma ArUco (tho, moi khung) de kiem tra dan ma / goc cam
            mk.visible = {m['id']: m for m in ms}
            mk.draw(img)
            if ms:
                txt = 'MA: ' + ' '.join('ID%d' % m['id'] for m in ms)
                cv2.putText(img, txt, (img.shape[1] - 8 - 9 * len(txt), 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
                cv2.putText(img, txt, (img.shape[1] - 8 - 9 * len(txt), 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 255), 1)
            cv2.putText(img, 'XEM TRUOC (xe ranh)', (6, img.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3)
            cv2.putText(img, 'XEM TRUOC (xe ranh)', (6, img.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1)
            cv2.imwrite('cam_prev_tmp.jpg', img)
            os.replace('cam_prev_tmp.jpg', 'cam.jpg')
            # doc bo cac khung dem cua camera de anh luon moi, nghi toi chu ky ke tiep
            while time.monotonic() - t0 < 1.0 / PREVIEW_FPS:
                if camlock.trip_requested():
                    break
                cap.grab()
    except KeyboardInterrupt:
        pass
    finally:
        stop()


if __name__ == '__main__':
    main()
