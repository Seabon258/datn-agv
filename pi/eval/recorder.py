"""Ghi log thi nghiem cho moi lan chay (docs/feature_fusion_experiments.md §3).

Thu muc: runs/<YYYYmmdd_HHMMSS>_<TN>_<dieu kien>_<phuong phap>/
    meta.yaml     dieu kien, phuong phap, so do tay (lux, tai...), ket qua, thoi luong, so mau bi bo
    frames.csv    1 dong / khung anh (cot FIELDS)
    events.csv    su kien (t, kind, detail)
    img/NNNNNN.jpg anh GOC camera (de chay lai offline + gan nhan), lay mau image_hz hoac 'all'
    config.yaml, ground_calib.json   ban sao cau hinh luc chay (tai lap ket qua)

Thiet ke: vong dieu khien chi goi log() = put_nowait vao hang doi co gioi han; luong rieng ghi CSV + nen JPEG.
Hang doi day -> bo mau, dem 'dropped' (ghi vao meta). KHONG BAO GIO chan / lam cham vong dieu khien.
"""
import csv
import os
import queue
import shutil
import threading
import time

import yaml

# Cot frames.csv. Khong co gia tri -> de trong. Them cot moi: chi them vao CUOI (analyze doc theo ten cot).
FIELDS = [
    't', 'frame', 'mode', 'state', 'method',
    # camera / nhan dien
    'found', 'err_img', 'near_err', 'g_offset_mm', 'g_angle_deg', 'area_px', 'corner',
    'proc_ms', 'fps',
    # do tin cay camera (P2) + Kalman (P3)
    'c', 'c_raw', 'c_bands', 'c_align', 'c_pixels', 'c_image',
    'kf_d_mm', 'kf_psi_deg', 'kf_sd_mm', 'kf_spsi_deg', 'kf_nis', 'kf_rejected',
    # lenh dieu khien (xung/s)
    'vx', 'vy', 'wz',
    # odometry + IMU + STM32
    'x_mm', 'y_mm', 'th_rad', 'heading_deg', 'enc_mean',
    'ax', 'ay', 'az', 'gx', 'gy', 'gz', 'lift_pos', 'batt_v', 'telem_age_ms',
    # vat can
    'ob_zone', 'ob_front_mm', 'lid_zone', 'lid_front_mm', 'cam_zone', 'cam_front_mm',
    # he thong
    'cpu_temp_c', 'img',
]


def cpu_temp_c():
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            return round(int(f.read()) / 1000.0, 1)
    except (OSError, ValueError):
        return None


def load_experiments(path):
    with open(path) as f:
        return yaml.safe_load(f)


def parse_measures(items):
    """['lux=520', 'load_kg=7.5'] -> {'lux': 520, 'load_kg': 7.5} (so neu doc duoc so)."""
    out = {}
    for it in items or []:
        if '=' not in it:
            raise ValueError('so do phai dang key=value: %r' % it)
        k, v = it.split('=', 1)
        k = k.strip()
        try:
            v = int(v) if v.strip().lstrip('-').isdigit() else float(v)
        except ValueError:
            v = v.strip()
        out[k] = v
    return out


def run_name(exp, cond, method, ts=None):
    return '%s_%s_%s_%s' % (time.strftime('%Y%m%d_%H%M%S', time.localtime(ts)), exp, cond, method)


class RunRecorder:
    def __init__(self, base_dir, exp, cond, method, measures=None, note='', image_hz=10, queue_max=400,
                 copy_files=(), extra_meta=None, check=None):
        """check: dict experiments.yaml (tuy chon) -> kiem tra exp/cond/method hop le truoc khi chay."""
        if check is not None:
            ex = check.get('experiments', {}).get(exp)
            if ex is None:
                raise ValueError('khong co thi nghiem %s trong experiments.yaml' % exp)
            if cond not in ex.get('conditions', {}):
                raise ValueError('%s khong co dieu kien %s (co: %s)' % (exp, cond, ', '.join(ex.get('conditions', {}))))
            if method not in ex.get('methods', []):
                raise ValueError('%s khong dung phuong phap %s (co: %s)' % (exp, method, ', '.join(ex.get('methods', []))))
        self.t0 = time.monotonic()
        self.wall0 = time.time()
        name = run_name(exp, cond, method, self.wall0)
        self.dir = os.path.join(base_dir, name)
        n = 1
        while os.path.exists(self.dir):            # 2 lan chay cung giay
            n += 1
            self.dir = os.path.join(base_dir, '%s_%d' % (name, n))
        os.makedirs(os.path.join(self.dir, 'img'))
        for p in copy_files:
            if p and os.path.exists(p):
                shutil.copy(p, self.dir)
        self.meta = {'exp': exp, 'cond': cond, 'method': method, 'note': note or '',
                     'start': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.wall0)),
                     'measures': dict(measures or {}), 'image_hz': image_hz}
        self.meta.update(extra_meta or {})
        self._write_meta()
        self.image_all = image_hz == 'all'
        self.img_period = 0.0 if self.image_all else 1.0 / float(image_hz) if image_hz else None
        self._next_img = None                     # thoi diem (t) duoc luu anh tiep theo -> trung binh dung image_hz
        self.q = queue.Queue(maxsize=queue_max)
        self.dropped = self.frames = self.images = 0
        self._cpu_t, self._cpu = 0.0, None
        self._ff = open(os.path.join(self.dir, 'frames.csv'), 'w', newline='')
        self._fw = csv.DictWriter(self._ff, fieldnames=FIELDS, extrasaction='ignore')
        self._fw.writeheader()
        self._ef = open(os.path.join(self.dir, 'events.csv'), 'w', newline='')
        self._ew = csv.writer(self._ef)
        self._ew.writerow(['t', 'kind', 'detail'])
        self._closed = False
        self._th = threading.Thread(target=self._loop, daemon=True)
        self._th.start()

    # ----- goi tu vong dieu khien (khong chan) -----
    def now(self):
        return time.monotonic() - self.t0

    def log(self, row, frame=None):
        """row: dict theo FIELDS. frame: anh BGR goc (luu theo image_hz). Tra ve True neu nhan, False neu bo."""
        if self._closed:
            return False
        row = dict(row)
        row.setdefault('t', round(self.now(), 3))
        img = None
        due = self._next_img is None or row['t'] >= self._next_img
        if frame is not None and self.img_period is not None and (self.image_all or due):
            img = frame                            # khong copy: camera tra anh moi moi lan read()
        try:
            self.q.put_nowait(('f', row, img))
        except queue.Full:
            self.dropped += 1
            return False
        if img is not None and not self.image_all:
            nxt = (self._next_img if self._next_img is not None else row['t']) + self.img_period
            self._next_img = nxt if nxt > row['t'] else row['t'] + self.img_period     # tre qua nhieu -> hen lai tu bay gio
        return True

    def event(self, kind, detail=''):
        if self._closed:
            return
        try:
            self.q.put_nowait(('e', (round(self.now(), 3), kind, detail), None))
        except queue.Full:
            self.dropped += 1

    # ----- luong ghi -----
    def _loop(self):
        import cv2
        while True:
            item = self.q.get()
            if item is None:
                break
            kind, data, img = item
            try:
                if kind == 'e':
                    self._ew.writerow(data)
                    continue
                if img is not None:
                    fn = '%06d.jpg' % int(data.get('frame') if data.get('frame') not in (None, '') else self.frames)
                    cv2.imwrite(os.path.join(self.dir, 'img', fn), img, [cv2.IMWRITE_JPEG_QUALITY, 90])
                    data['img'] = fn
                    self.images += 1
                now = time.monotonic()
                if now - self._cpu_t >= 1.0:
                    self._cpu_t, self._cpu = now, cpu_temp_c()
                data.setdefault('cpu_temp_c', self._cpu)
                self._fw.writerow(data)
                self.frames += 1
                if self.frames % 50 == 0:
                    self._ff.flush()
                    self._ef.flush()
            except Exception as ex:                # loi ghi 1 dong khong duoc lam chet luong ghi
                self.meta.setdefault('write_errors', []).append(repr(ex)[:200])

    def _write_meta(self):
        tmp = os.path.join(self.dir, 'meta.yaml.tmp')
        with open(tmp, 'w') as f:
            yaml.safe_dump(self.meta, f, allow_unicode=True, sort_keys=False)
        os.replace(tmp, os.path.join(self.dir, 'meta.yaml'))

    def close(self, result=None, state=None, extra=None, timeout=10.0):
        if self._closed:
            return self.dir
        self._closed = True
        self.q.put(None)                          # cho hang doi ghi het (khong con trong vong dieu khien)
        self._th.join(timeout)
        self._ff.close()
        self._ef.close()
        self.meta.update({'end': time.strftime('%Y-%m-%d %H:%M:%S'), 'duration_s': round(self.now(), 2),
                          'result': result, 'final_state': state, 'frames': self.frames, 'images': self.images,
                          'dropped': self.dropped})
        self.meta.update(extra or {})
        self._write_meta()
        return self.dir


def add_measures(run_dir, measures):
    """Them so do tay SAU khi chay (khoang cach dung, nhiet do dong co...) vao meta.yaml."""
    p = os.path.join(run_dir, 'meta.yaml')
    with open(p) as f:
        meta = yaml.safe_load(f)
    meta.setdefault('measures', {}).update(measures)
    tmp = p + '.tmp'
    with open(tmp, 'w') as f:
        yaml.safe_dump(meta, f, allow_unicode=True, sort_keys=False)
    os.replace(tmp, p)
    return meta


def latest_run(base_dir):
    ds = sorted(d for d in os.listdir(base_dir) if os.path.exists(os.path.join(base_dir, d, 'meta.yaml'))) \
        if os.path.isdir(base_dir) else []
    return os.path.join(base_dir, ds[-1]) if ds else None
