#!/usr/bin/env python3
"""Hieu chuan mat san cho CAMERA 2 (Pi Camera Module 3) bang MA ARUCO dat tren san -> cam2_ground.json.

Cach lam (xe DUNG YEN, KHONG chay banh):
  1. Dat >= 4 (nen 6-8) to ma ArUco DICT_4X4_50 PHANG tren san, trong tam nhin camera 2, trai ra ca gan / xa / trai / phai
     (vd x = 600, 900, 1300, 1700 mm; y = -300 .. +300 mm). Dung ID KHONG trung voi ma tren tuyen (vd 44-48).
  2. Do bang thuoc vi tri TAM moi ma trong khung xe: x = khoang cach TOI phia truoc tinh tu TAM XE (mm),
     y = lech sang TRAI (+) / PHAI (-) so voi truc doc xe (mm).
  3. cd ~/agv && python3 tools/cam2_calib.py --pts "44:600,0 45:900,250 46:900,-250 47:1300,0 48:1700,300 49:1700,-300"
Cong cu nho dich vu agv-cam2 chup 1 anh goc (cam2_snap.png), tim tam cac ma, tinh phep bien doi phoi canh
anh -> san, in sai so tung diem, ghi cam2_ground.json (dich vu tu nap lai). Sau do KHONG duoc xoay / dich camera 2.
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)


def snap(timeout=8.0):
    """Yeu cau dich vu cam2 chup anh goc. Dich vu chi bat camera khi co nhu cau -> cham cam2.need trong luc cho."""
    if os.path.exists('cam2_snap.png'):
        os.remove('cam2_snap.png')
    open('cam2_snap.req', 'w').close()
    t0 = time.time()
    while time.time() - t0 < timeout:
        open('cam2.need', 'w').close()
        if os.path.exists('cam2_snap.png') and not os.path.exists('cam2_snap.req'):
            time.sleep(0.2)
            return cv2.imread('cam2_snap.png')
        time.sleep(0.2)
    raise SystemExit('khong chup duoc anh (dich vu agv-cam2 co dang chay khong? systemctl --user status agv-cam2)')


def detect_centers(img):
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    try:
        det = cv2.aruco.ArucoDetector(d, cv2.aruco.DetectorParameters())
        corners, ids, _ = det.detectMarkers(img)
    except AttributeError:                                    # OpenCV cu
        corners, ids, _ = cv2.aruco.detectMarkers(img, d)
    out = {}
    if ids is not None:
        for c, i in zip(corners, ids.flatten()):
            out[int(i)] = c.reshape(-1, 2).mean(0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pts', required=True, help='"ID:x,y ID:x,y ..." (mm, x toi tu tam xe, y sang TRAI +)')
    ap.add_argument('--img', help='dung anh co san thay vi chup')
    ap.add_argument('--out', default='cam2_ground.json')
    a = ap.parse_args()
    ground = {}
    for tok in a.pts.split():
        i, xy = tok.split(':')
        x, y = xy.split(',')
        ground[int(i)] = (float(x), float(y))
    img = cv2.imread(a.img) if a.img else snap()
    h, w = img.shape[:2]
    centers = detect_centers(img)
    common = sorted(set(centers) & set(ground))
    print('thay ma: %s | da khai bao: %s | dung: %s' % (sorted(centers), sorted(ground), common))
    if len(common) < 4:
        raise SystemExit('can >= 4 ma vua THAY tren anh vua KHAI BAO (xem cam2_snap.png)')
    src = np.float64([centers[i] for i in common])
    dst = np.float64([ground[i] for i in common])
    H, inl = cv2.findHomography(src, dst, 0 if len(common) == 4 else cv2.RANSAC, 30.0)
    if H is None:
        raise SystemExit('khong tinh duoc phep bien doi (cac ma thang hang?)')
    proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = np.hypot(*(proj - dst).T)
    for i, e, p in zip(common, err, proj):
        print('  ID %2d: khai bao %s -> tinh lai (%.0f, %.0f)  sai %.1f mm' % (i, ground[i], p[0], p[1], e))
    rms = float(np.sqrt(np.mean(err ** 2)))
    print('sai so RMS: %.1f mm (n = %d)%s' % (rms, len(common), '  <- 4 diem: RMS luon ~0, nen dung >= 6' if len(common) == 4 else ''))
    json.dump({'H': H.tolist(), 'size': [w, h], 'ids': common, 'ground_mm': dst.tolist(), 'img_px': src.tolist(),
               'rms_mm': round(rms, 2), 'date': time.strftime('%Y-%m-%d %H:%M')}, open(a.out, 'w'), indent=1)
    print('ghi %s (dich vu agv-cam2 tu nap lai)' % a.out)


if __name__ == '__main__':
    main()
