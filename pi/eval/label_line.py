#!/usr/bin/env python3
"""Gan nhan GROUND TRUTH vi tri line tren anh da ghi (chay tren laptop, can man hinh). KHONG phai huan luyen mo hinh:
nhan = dap an dung de CHAM sai so thuat toan (cm) va ti le nhan dien dung (%).

    python3 -m eval.label_line runs/<lan_chay> [--n 80] [--seed 1]
    python3 -m eval.label_line runs/20261201_*_TN1_E2_*     # nhieu lan chay cung dieu kien -> chia deu so khung

Moi anh: click 2 diem tren TAM line (gan 2 vach huong dan, cang xa nhau cang tot) -> tu sang anh sau.
    n = khong co line   u = lam lai anh nay   s = bo qua   b = quay lai anh truoc   q = luu + thoat
Ket qua: <lan_chay>/labels.csv  (lam tiep duoc: anh da gan se bo qua).

Doi pixel -> mm tren san bang ground_calib.json CUA LAN CHAY (giong line_vision.LineDetector):
    toi_mm = ground_dist_mm(g, y/h),  phai_mm = (x - w/2) * ground_scale(g, y/h)
2 diem -> duong thang phai_mm = a * toi_mm + b  =>  off_mm = b (lech ngang cua line tai TAM XE, + = line ben phai xe),
ang_deg = atan(a) (cung quy uoc voi g_offset_mm / g_angle_deg cua detector).
"""
import argparse
import csv
import glob
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

LABEL_FIELDS = ['img', 'frame', 'has_line', 'x1', 'y1', 'x2', 'y2', 'off_mm', 'ang_deg', 'ts']
GUIDE_ROWS = (0.40, 0.70)          # vach huong dan (ti le chieu cao anh), nam trong vung hieu chinh mat san


def pixel_to_ground(g, x, y, w, h):
    """(x, y) pixel -> (toi_mm, phai_mm) tren san, tinh tu tam xe."""
    from line_vision import ground_dist_mm, ground_scale
    yn = y / float(h)
    return float(ground_dist_mm(g, yn)), float((x - w / 2.0) * ground_scale(g, yn))


def line_from_points(p1, p2):
    """2 diem (toi_mm, phai_mm) -> (off_mm tai tam xe, ang_deg). Hai diem cung khoang cach -> None."""
    (f1, r1), (f2, r2) = p1, p2
    if abs(f2 - f1) < 1e-6:
        return None
    a = (r2 - r1) / (f2 - f1)
    b = r1 - a * f1
    return b, math.degrees(math.atan(a))


def label_from_clicks(g, pts_px, w, h):
    """[(x,y),(x,y)] pixel -> dict nhan. Dung chung cho GUI va test."""
    gp = [pixel_to_ground(g, x, y, w, h) for x, y in pts_px]
    lf = line_from_points(gp[0], gp[1])
    if lf is None:
        return None
    return {'has_line': 1, 'x1': pts_px[0][0], 'y1': pts_px[0][1], 'x2': pts_px[1][0], 'y2': pts_px[1][1],
            'off_mm': round(lf[0], 1), 'ang_deg': round(lf[1], 2)}


def run_images(run_dir):
    """Anh da luu cua 1 lan chay, theo frames.csv: [(img, frame)]."""
    out = []
    p = os.path.join(run_dir, 'frames.csv')
    if not os.path.exists(p):
        return out
    with open(p) as f:
        for r in csv.DictReader(f):
            if r.get('img'):
                out.append((r['img'], r.get('frame', '')))
    return out


def sample_frames(items, n, seed=1):
    """Chon ngau nhien n khung (co dinh seed -> lan sau chon lai dung cac khung do), giu thu tu thoi gian."""
    if len(items) <= n:
        return list(items)
    rnd = random.Random(seed)
    idx = sorted(rnd.sample(range(len(items)), n))
    return [items[i] for i in idx]


def load_labels(run_dir):
    p = os.path.join(run_dir, 'labels.csv')
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return {r['img']: r for r in csv.DictReader(f)}


def save_labels(run_dir, labels):
    p = os.path.join(run_dir, 'labels.csv')
    tmp = p + '.tmp'
    with open(tmp, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS, extrasaction='ignore')
        w.writeheader()
        for k in sorted(labels):
            w.writerow(labels[k])
    os.replace(tmp, p)


def _gui(jobs, scale):
    import cv2
    win = 'gan nhan line  (2 click tam line | n: khong co line | u: lam lai | s: bo qua | b: lui | q: thoat)'
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    clicks = []

    def on_mouse(ev, x, y, flags, param):
        if ev == cv2.EVENT_LBUTTONDOWN:
            clicks.append((x / scale, y / scale))
    cv2.setMouseCallback(win, on_mouse)
    i, done = 0, 0
    while 0 <= i < len(jobs):
        run_dir, g, labels, (img, frame) = jobs[i]
        im = cv2.imread(os.path.join(run_dir, 'img', img))
        if im is None:
            i += 1
            continue
        h, w = im.shape[:2]
        clicks.clear()
        while True:
            v = cv2.resize(im, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_NEAREST)
            for gy in GUIDE_ROWS:
                cv2.line(v, (0, int(gy * h * scale)), (v.shape[1], int(gy * h * scale)), (0, 255, 255), 1)
            cv2.line(v, (int(w * scale / 2), 0), (int(w * scale / 2), v.shape[0]), (255, 0, 0), 1)
            for c in clicks:
                cv2.circle(v, (int(c[0] * scale), int(c[1] * scale)), 5, (0, 0, 255), 2)
            old = labels.get(img)
            txt = '%d/%d  %s  frame %s%s' % (i + 1, len(jobs), os.path.basename(run_dir), frame,
                                             ('  [da gan: %s]' % ('khong line' if old['has_line'] == '0' else '%s mm' % old['off_mm'])) if old else '')
            cv2.putText(v, txt, (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
            cv2.putText(v, txt, (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            cv2.imshow(win, v)
            k = cv2.waitKey(30) & 0xFF
            if len(clicks) >= 2:
                lb = label_from_clicks(g, clicks[:2], w, h)
                if lb is None:
                    clicks.clear()                  # 2 diem cung hang -> click lai, cach xa nhau theo chieu doc
                    continue
                labels[img] = dict(lb, img=img, frame=frame, ts=int(time.time()))
                save_labels(run_dir, labels)
                done += 1
                i += 1
                break
            if k == ord('n'):
                labels[img] = {'img': img, 'frame': frame, 'has_line': 0, 'ts': int(time.time())}
                save_labels(run_dir, labels)
                done += 1
                i += 1
                break
            if k == ord('u'):
                clicks.clear()
            elif k == ord('s'):
                i += 1
                break
            elif k == ord('b'):
                i = max(0, i - 1)
                break
            elif k in (ord('q'), 27):
                cv2.destroyAllWindows()
                return done
    cv2.destroyAllWindows()
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+', help='thu muc lan chay (co the dung *)')
    ap.add_argument('--n', type=int, default=80, help='tong so khung can gan cho tat ca lan chay (chia deu)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--scale', type=float, default=3.0, help='phong to anh (320x240 -> 960x720)')
    a = ap.parse_args()
    dirs = sorted({d for p in a.runs for d in glob.glob(p) if os.path.isdir(d)})
    if not dirs:
        sys.exit('khong thay thu muc lan chay')
    per = max(1, int(math.ceil(a.n / float(len(dirs)))))
    jobs = []
    for d in dirs:
        gp = os.path.join(d, 'ground_calib.json')
        if not os.path.exists(gp):
            print('bo qua %s: khong co ground_calib.json' % d)
            continue
        g = json.load(open(gp))
        labels = load_labels(d)
        for it in sample_frames(run_images(d), per, a.seed):
            if it[0] not in labels:
                jobs.append((d, g, labels, it))
    print('%d lan chay, %d anh can gan' % (len(dirs), len(jobs)))
    if jobs:
        print('da gan %d anh' % _gui(jobs, a.scale))


if __name__ == '__main__':
    main()
