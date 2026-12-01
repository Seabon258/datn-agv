#!/usr/bin/env python3
"""Nen video chuyen chay (MJPG .avi) sang H.264 .mp4 de xem tren dashboard (trinh duyet khong phat duoc .avi).
    python3 video_mp4.py videos/trip_0074.avi      -> videos/mp4/trip_0074.mp4
line_follow.py tu goi (chay nen) khi ket thuc chuyen. Giu toi da video.keep_mp4 file moi nhat."""
import os
import sys

import cv2
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))


def convert(src, dst):
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(3)), int(cap.get(4))
    if not w:
        return 0
    tmp = dst + '.tmp.mp4'
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*'avc1'), fps, (w, h))
    n = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        vw.write(f)
        n += 1
    vw.release()
    if n:
        os.replace(tmp, dst)
    elif os.path.exists(tmp):
        os.remove(tmp)
    return n


if __name__ == '__main__':
    os.chdir(HERE)
    src = sys.argv[1]
    out_dir = os.path.join(os.path.dirname(src), 'mp4')
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, os.path.basename(src)[:-4] + '.mp4')
    n = convert(src, dst)
    keep = yaml.safe_load(open('config.yaml')).get('video', {}).get('keep_mp4', 40)
    old = sorted(f for f in os.listdir(out_dir) if f.endswith('.mp4'))
    for f in old[:max(0, len(old) - keep)]:
        os.remove(os.path.join(out_dir, f))
    print('%s: %d khung -> %s' % (src, n, dst))
