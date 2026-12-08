#!/usr/bin/env python3
"""Camera 2 = Raspberry Pi Camera Module 3 (CSI), nhin PHIA TRUOC xe. Tien trinh RIENG (systemd user agv-cam2):
KHONG dieu khien xe, KHONG mo UART -> loi / cham o day khong lam hong vong bam line.

Chuc nang (bat/tat trong config.yaml muc cam2):
  1. YOLOv8n (OpenCV DNN, CPU) nhan dien NGUOI -> hien thi dashboard (cam2.jpg + cam2.json).
  2. Doc ma QR tren thung hang -> loai hang (vd "AGV-CARGO:2") -> cam2.json['qr'] + qr_log.csv (danh gia C4).
  3. Quay video goc nhin xe khi dang chay chuyen -> videos/cam2/trip_NNNN_cam2.avi (tu doi MP4 sau chuyen).
  4. CAMERA PHU bam line: nhan dien bang keo xanh o xa (0,45-1,8 m), quy ve san bang phep bien doi phoi canh
     (cam2_ground.json, tao bang tools/cam2_calib.py) -> cam2_line.json {ts, found, off_mm, ang_deg, conf}.
     line_follow.py --cam2 CHI dung so do nay khi camera chinh mat line trong che do FOLLOW (mac dinh TAT).

Bat camera khi: cam2.always_on, hoac co nguoi xem dashboard (cam2.jpg.demand < demand_s), hoac line_follow --cam2
dang chay (cam2.need < 2 s), hoac dang co chuyen chay va cam2.record_trips (hoi dashboard /api/status).

    python3 cam2_person.py            # thuong truc (systemd)
    python3 cam2_person.py --once     # 1 anh: in nguoi / QR / line roi thoat
Yeu cau chup anh hieu chuan: tao file cam2_snap.req -> ghi cam2_snap.png (anh goc, khong ve).
"""
import argparse
import csv
import json
import math
import os
import re
import subprocess
import time
import urllib.request

import cv2
import numpy as np
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)

COCO = ['nguoi', 'xe dap', 'o to', 'xe may', 'may bay', 'xe buyt', 'tau', 'xe tai', 'thuyen', 'den giao thong',
        'voi nuoc', 'bien dung', 'dong ho do xe', 'ghe dai', 'chim', 'meo', 'cho', 'ngua', 'cuu', 'bo', 'voi', 'gau',
        'ngua van', 'huou cao co', 'ba lo', 'o', 'tui xach', 'ca vat', 'va li', 'dia bay', 'van truot', 'van truot tuyet',
        'bong', 'dieu', 'gay bong chay', 'gang bong chay', 'van truot', 'van luot song', 'vot tennis', 'chai',
        'ly ruou', 'coc', 'nia', 'dao', 'thia', 'bat', 'chuoi', 'tao', 'banh mi kep', 'cam', 'bong cai', 'ca rot',
        'xuc xich', 'pizza', 'banh donut', 'banh ngot', 'ghe', 'sofa', 'chau cay', 'giuong', 'ban an', 'toilet', 'tivi',
        'laptop', 'chuot', 'dieu khien', 'ban phim', 'dien thoai', 'lo vi song', 'lo nuong', 'may nuong banh', 'bon rua',
        'tu lanh', 'sach', 'dong ho', 'binh hoa', 'keo', 'gau bong', 'may say toc', 'ban chai']
QR_RE = re.compile(r'(?:CARGO|LOAI|HANG|TYPE)\s*[:=\-_ ]\s*(\d+)', re.I)


def load_cfg():
    full = yaml.safe_load(open('config.yaml')) or {}
    c = full.get('cam2', {}) or {}
    line = full.get('line', {}) or {}
    g = c.get
    return {
        'enabled': g('enabled', True), 'always_on': g('always_on', False), 'demand_s': float(g('demand_s', 5.0)),
        'width': int(g('width', 640)), 'height': int(g('height', 360)), 'threads': int(g('threads', 2)),
        'jpg': g('jpg', 'cam2.jpg'), 'json': g('json', 'cam2.json'), 'jpg_fps': float(g('jpg_fps', 5.0)),
        # YOLO
        'yolo': g('yolo', True), 'model': g('model', 'models/yolov8n_320.onnx'), 'imgsz': int(g('imgsz', 320)),
        'conf': float(g('conf', 0.45)), 'nms': float(g('nms', 0.45)), 'classes': g('classes', [0]),
        'fps': float(g('fps', 5.0)), 'yolo_fps_trip': float(g('yolo_fps_trip', 2.0)),
        # QR
        'qr': g('qr', True), 'qr_fps': float(g('qr_fps', 3.0)), 'qr_log': g('qr_log', 'qr_log.csv'),
        # video chuyen
        'record_trips': g('record_trips', True), 'rec_fps': float(g('rec_fps', 10.0)), 'rec_dir': g('rec_dir', 'videos/cam2'),
        'dashboard': g('dashboard_url', (full.get('dashboard', {}) or {}).get('url', 'http://127.0.0.1:8000')),
        # camera phu bam line
        'line': g('line_enabled', True), 'calib': g('calib', 'cam2_ground.json'), 'line_fps': float(g('line_fps', 15.0)),
        'line_json': g('line_json', 'cam2_line.json'),
        'hsv_lo': g('hsv_lo', line.get('blue_hsv_lo', [92, 60, 15])), 'hsv_hi': g('hsv_hi', line.get('blue_hsv_hi', [125, 255, 200])),
        'roi_top': float(g('roi_top', 0.45)), 'row_step': int(g('row_step', 6)),
        'x_range_mm': g('x_range_mm', [450, 1800]), 'tape_mm': g('tape_width_mm', [15, 80]),
        'min_pts': int(g('min_pts', 6)), 'max_rms_mm': float(g('max_rms_mm', 20.0)),
    }


def atomic_write(path, data, mode='wb'):
    tmp = path + '.tmp'
    with open(tmp, mode) as f:
        f.write(data)
    os.replace(tmp, path)


def file_age(path):
    try:
        return time.time() - os.stat(path).st_mtime
    except OSError:
        return 1e9


# ------------------------------------------------------------------ 1. YOLO
class Yolo:
    def __init__(self, cfg):
        self.cfg = cfg
        self.net = cv2.dnn.readNetFromONNX(cfg['model'])
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    def detect(self, bgr):
        s = self.cfg['imgsz']
        h, w = bgr.shape[:2]
        r = min(s / w, s / h)                                 # letterbox giu ti le
        nw, nh = int(round(w * r)), int(round(h * r))
        pad = np.full((s, s, 3), 114, np.uint8)
        dx, dy = (s - nw) // 2, (s - nh) // 2
        pad[dy:dy + nh, dx:dx + nw] = cv2.resize(bgr, (nw, nh))
        blob = cv2.dnn.blobFromImage(pad, 1 / 255.0, (s, s), swapRB=True, crop=False)
        t0 = time.perf_counter()
        self.net.setInput(blob)
        out = self.net.forward()                              # (1, 84, N): cx, cy, w, h, 80 diem lop
        infer_ms = (time.perf_counter() - t0) * 1000
        p = out[0].T
        scores = p[:, 4:]
        cls = scores.argmax(1)
        conf = scores[np.arange(len(cls)), cls]
        keep = conf >= self.cfg['conf']
        if self.cfg['classes'] is not None:
            keep &= np.isin(cls, self.cfg['classes'])
        p, cls, conf = p[keep], cls[keep], conf[keep]
        boxes = [[int((cx - bw / 2 - dx) / r), int((cy - bh / 2 - dy) / r), int(bw / r), int(bh / r)] for cx, cy, bw, bh in p[:, :4]]
        idx = cv2.dnn.NMSBoxes(boxes, conf.tolist(), self.cfg['conf'], self.cfg['nms']) if boxes else []
        dets = []
        for i in np.array(idx).flatten().tolist():
            x, y, bw, bh = boxes[i]
            x, y = max(0, x), max(0, y)
            dets.append({'cls': COCO[int(cls[i])], 'cls_id': int(cls[i]), 'conf': round(float(conf[i]), 2),
                         'box': [x, y, min(bw, w - x), min(bh, h - y)]})
        return dets, infer_ms


# ------------------------------------------------------------------ 2. QR
def parse_cargo(text):
    """'AGV-CARGO:2' / 'LOAI 3' / '4' -> 2 / 3 / 4 ; khong hieu -> None."""
    if not text:
        return None
    m = QR_RE.search(text)
    if m:
        return int(m.group(1))
    t = text.strip()
    return int(t) if t.isdigit() and len(t) <= 2 else None


class QrReader:
    def __init__(self, cfg):
        self.cfg = cfg
        self.det = cv2.QRCodeDetector()
        self.last = None

    def read(self, bgr, trip_id):
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        try:
            text, pts, _ = self.det.detectAndDecode(gray)
        except cv2.error:
            return self.last
        if not text:
            return self.last
        res = {'text': text, 'cargo_type': parse_cargo(text), 'ts': time.time(),
               'pts': pts.reshape(-1, 2).astype(int).tolist() if pts is not None else None}
        new = self.last is None or self.last['text'] != text or res['ts'] - self.last['ts'] > 5.0
        self.last = res
        if new:                                               # ghi log de tinh ti le doc dung (C4)
            fresh = not os.path.exists(self.cfg['qr_log'])
            with open(self.cfg['qr_log'], 'a', newline='') as f:
                w = csv.writer(f)
                if fresh:
                    w.writerow(['ts', 'text', 'cargo_type', 'trip_id'])
                w.writerow([round(res['ts'], 2), text, res['cargo_type'], trip_id])
        return res


# ------------------------------------------------------------------ 4. camera phu bam line
class GroundLine:
    """Bang keo xanh tren anh camera 2 -> diem tren SAN (khung xe: x toi tu TAM XE, phai +) -> khop duong thang
    phai = a * x + b  =>  off_mm = b (+ = line ben PHAI xe, giong camera chinh), ang_deg = atan(a)."""

    def __init__(self, cfg):
        self.cfg = cfg
        d = json.load(open(cfg['calib']))
        self.H = np.array(d['H'], dtype=np.float64)          # anh (u, v) -> san (x toi, y TRAI) mm
        self.size = tuple(d.get('size', [cfg['width'], cfg['height']]))
        self.lo, self.hi = np.array(cfg['hsv_lo'], np.uint8), np.array(cfg['hsv_hi'], np.uint8)

    def to_ground(self, pts):
        g = cv2.perspectiveTransform(np.array(pts, np.float64).reshape(-1, 1, 2), self.H).reshape(-1, 2)
        return g

    def measure(self, bgr):
        c = self.cfg
        h, w = bgr.shape[:2]
        if (w, h) != self.size:
            return {'found': False, 'why': 'kich thuoc anh khac luc hieu chuan'}
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.lo, self.hi)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        y0 = int(h * c['roi_top'])
        cand = []                                             # (u_tam, v, u_trai, u_phai)
        for v in range(h - 1, y0, -c['row_step']):
            row = mask[v] > 0
            if not row.any():
                continue
            d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
            starts, ends = np.where(d == 1)[0], np.where(d == -1)[0] - 1
            for s, e in zip(starts, ends):
                cand.append(((s + e) / 2.0, v, s, e))
        if not cand:
            return {'found': False, 'n': 0}
        arr = np.array(cand, np.float64)
        gc = self.to_ground(arr[:, [0, 1]])
        gl = self.to_ground(arr[:, [2, 1]])
        gr = self.to_ground(arr[:, [3, 1]])
        width = np.hypot(gl[:, 0] - gr[:, 0], gl[:, 1] - gr[:, 1])
        x, right = gc[:, 0], -gc[:, 1]
        xr = c['x_range_mm']
        ok = (x >= xr[0]) & (x <= xr[1]) & (width >= c['tape_mm'][0]) & (width <= c['tape_mm'][1])
        x, right = x[ok], right[ok]
        if len(x) < c['min_pts']:
            return {'found': False, 'n': int(len(x))}
        sel = np.ones(len(x), bool)
        for _ in range(2):                                    # khop + bo diem lech (vet xanh khac, bong)
            a, b = np.polyfit(x[sel], right[sel], 1)
            res = right - (a * x + b)
            sel = np.abs(res) < max(30.0, 2.5 * np.std(res[sel]))
            if sel.sum() < c['min_pts']:
                return {'found': False, 'n': int(sel.sum())}
        a, b = np.polyfit(x[sel], right[sel], 1)
        rms = float(np.sqrt(np.mean((right[sel] - (a * x[sel] + b)) ** 2)))
        n = int(sel.sum())
        found = rms <= c['max_rms_mm']
        conf = min(1.0, n / (2.0 * c['min_pts'])) * math.exp(-(rms / c['max_rms_mm']) ** 2)
        return {'found': bool(found), 'off_mm': round(float(b), 1), 'ang_deg': round(math.degrees(math.atan(a)), 2),
                'n': n, 'rms_mm': round(rms, 1), 'conf': round(conf, 3),
                'x_mm': [round(float(x[sel].min())), round(float(x[sel].max()))]}

    def draw(self, bgr, m):
        if not m.get('found'):
            return
        Hi = np.linalg.inv(self.H)
        xs = np.linspace(m['x_mm'][0], m['x_mm'][1], 12)
        a = math.tan(math.radians(m['ang_deg']))
        pts = np.stack([xs, -(a * xs + m['off_mm'])], 1).reshape(-1, 1, 2)
        uv = cv2.perspectiveTransform(pts, Hi).reshape(-1, 2).astype(int)
        cv2.polylines(bgr, [uv], False, (0, 255, 0), 2)


# ------------------------------------------------------------------ 3. trang thai chuyen (dashboard)
class TripWatch:
    def __init__(self, url):
        self.url = url.rstrip('/') + '/api/status'
        self.t, self.trip = 0.0, None

    def trip_id(self):
        if time.monotonic() - self.t < 1.0:
            return self.trip
        self.t = time.monotonic()
        try:
            with urllib.request.urlopen(self.url, timeout=0.3) as r:
                s = json.loads(r.read())
            self.trip = (s.get('data') or {}).get('trip_id') if s.get('online') else None
        except Exception:
            self.trip = None
        return self.trip


class TripRecorder:
    def __init__(self, cfg):
        self.cfg = cfg
        self.trip, self.vw, self.path, self.t_last = None, None, None, 0.0

    def update(self, trip_id, frame):
        if trip_id != self.trip:
            self.close()
            self.trip = trip_id
            if trip_id is not None:
                os.makedirs(self.cfg['rec_dir'], exist_ok=True)
                self.path = os.path.join(self.cfg['rec_dir'], 'trip_%04d_cam2.avi' % int(trip_id))
                h, w = frame.shape[:2]
                self.vw = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*'MJPG'), self.cfg['rec_fps'], (w, h))
        if self.vw is not None and time.monotonic() - self.t_last >= 1.0 / self.cfg['rec_fps']:
            self.t_last = time.monotonic()
            self.vw.write(frame)

    def close(self):
        if self.vw is not None:
            self.vw.release()
            self.vw = None
            if os.path.exists('video_mp4.py') and self.path:
                subprocess.Popen(['python3', 'video_mp4.py', self.path], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)


# ------------------------------------------------------------------ chung
def draw_overlay(bgr, dets, fps, infer_ms, qr, line):
    for d in dets:
        x, y, w, h = d['box']
        col = (0, 0, 255) if d['cls_id'] == 0 else (0, 200, 255)
        cv2.rectangle(bgr, (x, y), (x + w, y + h), col, 2)
        cv2.putText(bgr, '%s %.2f' % (d['cls'], d['conf']), (x, max(14, y - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 2)
    if qr and qr.get('pts') and time.time() - qr['ts'] < 1.0:
        cv2.polylines(bgr, [np.array(qr['pts'], np.int32)], True, (255, 0, 255), 2)
    n = sum(1 for d in dets if d['cls_id'] == 0)
    txt = 'YOLOv8n nguoi:%d %.1ffps %.0fms' % (n, fps, infer_ms)
    if qr and time.time() - qr['ts'] < 3.0:
        txt += ' | QR:%s' % (qr['cargo_type'] if qr['cargo_type'] is not None else '?')
    if line is not None:
        txt += ' | line:%s' % ('%+.0fmm %+.0fdeg' % (line['off_mm'], line['ang_deg']) if line.get('found') else '-')
    cv2.putText(bgr, txt, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
    return n


def open_cam(cfg):
    from picamera2 import Picamera2
    cam = Picamera2()
    cam.configure(cam.create_video_configuration(main={'size': (cfg['width'], cfg['height']), 'format': 'RGB888'}))
    cam.start()
    time.sleep(0.5)
    return cam


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--once', action='store_true')
    a = ap.parse_args()
    cfg = load_cfg()
    cv2.setNumThreads(cfg['threads'])                       # chua CPU cho vong bam line
    try:
        os.nice(10)
    except OSError:
        pass
    yolo = Yolo(cfg) if cfg['yolo'] else None
    qr = QrReader(cfg) if cfg['qr'] else None
    gl, calib_mtime = None, None
    trips = TripWatch(cfg['dashboard'])
    rec = TripRecorder(cfg)
    cam = None
    dets, infer_ms, fps, t_last = [], 0.0, 0.0, None
    t_yolo = t_qr = t_jpg = 0.0
    qres = None
    try:
        while True:
            trip = trips.trip_id() if cfg['record_trips'] else None
            on = cfg['enabled'] and (a.once or cfg['always_on'] or file_age(cfg['jpg'] + '.demand') < cfg['demand_s']
                                     or file_age('cam2.need') < 2.0 or trip is not None)
            if not on:
                rec.close()
                rec.trip = None
                if cam is not None:
                    cam.stop()
                    cam.close()
                    cam = None
                time.sleep(0.3)
                continue
            if cam is None:
                cam = open_cam(cfg)
            if cfg['line'] and os.path.exists(cfg['calib']):      # nap lai khi vua hieu chuan
                m = os.stat(cfg['calib']).st_mtime
                if m != calib_mtime:
                    try:
                        gl, calib_mtime = GroundLine(cfg), m
                    except Exception:
                        gl, calib_mtime = None, m
            t0 = time.monotonic()
            raw = cam.capture_array()                         # RGB888 cua picamera2 = thu tu BGR cho OpenCV
            ts = time.time()
            if os.path.exists('cam2_snap.req'):               # anh goc cho tools/cam2_calib.py
                cv2.imwrite('cam2_snap.png', raw)
                os.remove('cam2_snap.req')
            line = None
            if gl is not None:
                line = gl.measure(raw)
                line['ts'] = ts
                atomic_write(cfg['line_json'], json.dumps(line), mode='w')
            now = time.monotonic()
            yolo_fps = cfg['yolo_fps_trip'] if trip is not None else cfg['fps']
            if yolo is not None and now - t_yolo >= 1.0 / max(0.1, yolo_fps):
                t_yolo = now
                dets, infer_ms = yolo.detect(raw)
            if qr is not None and now - t_qr >= 1.0 / max(0.1, cfg['qr_fps']):
                t_qr = now
                qres = qr.read(raw, trip)
            if t_last is not None:
                inst = 1.0 / max(1e-3, now - t_last)
                fps = (0.7 * fps + 0.3 * inst) if fps else inst
            t_last = now
            vis = raw.copy()
            if gl is not None and line is not None:
                gl.draw(vis, line)
            n = draw_overlay(vis, dets, fps, infer_ms, qres, line)
            rec.update(trip, vis)
            if a.once or now - t_jpg >= 1.0 / cfg['jpg_fps']:
                t_jpg = now
                ok, jpg = cv2.imencode('.jpg', vis, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if ok:
                    atomic_write(cfg['jpg'], jpg.tobytes())
                info = {'ts': ts, 'n_person': n, 'dets': dets, 'fps': round(fps, 2), 'infer_ms': round(infer_ms, 1),
                        'model': os.path.basename(cfg['model']), 'trip_id': trip, 'recording': rec.vw is not None,
                        'qr': {k: v for k, v in qres.items() if k != 'pts'} if qres else None, 'line': line}
                atomic_write(cfg['json'], json.dumps(info), mode='w')
            if a.once:
                print('nguoi: %d | suy luan %.0f ms | QR: %s | line: %s' % (n, infer_ms, qres and qres['text'], line))
                break
            dt = 1.0 / max(cfg['line_fps'], cfg['fps']) - (time.monotonic() - t0)
            if dt > 0:
                time.sleep(dt)
    finally:
        rec.close()
        if cam is not None:
            cam.stop()
            cam.close()


if __name__ == '__main__':
    main()
