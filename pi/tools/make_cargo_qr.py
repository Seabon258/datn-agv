#!/usr/bin/env python3
"""Tao ma QR dan thung hang cho Camera 2 doc loai hang (C4): noi dung "AGV-CARGO:<loai>".

    cd ~/agv && python3 tools/make_cargo_qr.py [--types 1,2,3,4] [--size-mm 80] [--out qr_cargo]
-> qr_cargo/qr_loai_<n>.png (300 dpi, kem chu) + qr_cargo/qr_A4.png (ca bo tren 1 trang A4). In 100 %, dan MAT TRUOC
thung (phia xe nhin toi), phang, khong bong; kich thuoc ma >= 8 cm de doc duoc tu xa ~1 m.
Can OpenCV co QRCodeEncoder (Pi: OpenCV 4.10).
"""
import argparse
import os

import cv2
import numpy as np

DPI = 300


def mm(px_mm):
    return int(round(px_mm / 25.4 * DPI))


def qr_img(text, size_mm):
    enc = cv2.QRCodeEncoder.create()
    q = enc.encode(text)                                    # ma tran nho, 0 = den
    n = mm(size_mm)
    q = cv2.resize(q, (n, n), interpolation=cv2.INTER_NEAREST)
    return q


def card(t, size_mm):
    q = qr_img('AGV-CARGO:%d' % t, size_mm)
    pad = mm(8)
    h = q.shape[0] + 2 * pad + mm(14)
    w = q.shape[1] + 2 * pad
    img = np.full((h, w), 255, np.uint8)
    img[pad:pad + q.shape[0], pad:pad + q.shape[1]] = q
    cv2.putText(img, 'LOAI HANG %d' % t, (pad, pad + q.shape[0] + mm(10)), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 0, 6)
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), 160, 2)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--types', default='1,2,3,4')
    ap.add_argument('--size-mm', type=float, default=80)
    ap.add_argument('--out', default='qr_cargo')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cards = []
    for t in [int(x) for x in a.types.split(',')]:
        c = card(t, a.size_mm)
        cv2.imwrite(os.path.join(a.out, 'qr_loai_%d.png' % t), c)
        ok, _, _ = cv2.QRCodeDetector().detectAndDecode(c)  # tu kiem: doc lai duoc
        print('loai %d -> "%s"' % (t, ok))
        cards.append(c)
    W, H = mm(210), mm(297)
    page = np.full((H, W), 255, np.uint8)
    x = y = mm(10)
    for c in cards:
        if x + c.shape[1] > W - mm(10):
            x, y = mm(10), y + c.shape[0] + mm(6)
        if y + c.shape[0] > H - mm(10):
            break
        page[y:y + c.shape[0], x:x + c.shape[1]] = c
        x += c.shape[1] + mm(6)
    cv2.imwrite(os.path.join(a.out, 'qr_A4.png'), page)
    print('ghi', a.out)


if __name__ == '__main__':
    main()
