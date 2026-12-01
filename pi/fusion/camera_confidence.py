"""Do tin cay camera c in [0, 1] cho MOI khung anh (docs/feature_fusion_experiments.md §2.1).

Bon thanh phan, deu trong [0, 1] (1 = tot):

  c_bands  : Ti le dai ROI thay line HOP LE.
             Chia ROI thanh N dai ngang. Dai k "hop le" khi doan pixel line dai nhat co be rong w_k (px) nam trong
             [wb_lo, wb_hi] * w_exp(y_k), voi w_exp(y) = tape_width_mm / s(y) (s = mm/px o hang y, tu ground_calib).
             Dai rong hon wb_hi (nga re / nhieu) tinh 0.5 diem.
                 c_bands = (so dai hop le + 0.5 * so dai qua rong) / N

  c_align  : Do thang hang cua tam cac dai, tinh TREN SAN (mm).
             Tam dai k -> (y_k, x_k) mm tren san; fit x = a*y^2 + b*y + c (>= 4 diem; 3 diem: bac 1).
                 rms = sqrt(mean(residual^2))        c_align = exp(-rms / align_res0_mm)
             < 3 dai hop le -> c_align = 0.

  c_pixels : Luong pixel line so voi KY VONG.
             r = so pixel line / dien tich ROI,  r0 = sum_y w_exp(y) / dien tich ROI (bang keo thang, giua anh),
             q = r / r0:
                 q <= q_lo -> 0;   q_lo < q < 1 -> (q - q_lo) / (1 - q_lo);   1 <= q <= q_hi -> (q_hi - q) / (q_hi - 1)
             (qua it = bi che / toi; qua nhieu = nhieu mau / nen giong mau line).

  c_image  : Chat luong anh tren ROI (kenh V cua HSV, 0..255):
             b = trung binh V, sd = do lech chuan V, f_sat = ti le pixel V >= 250 (chay sang), f_dark = ti le V <= 20.
                 g_b   = hinh thang(b; b0, b1, b2, b3)  (0 ngoai [b0, b3], 1 trong [b1, b2])
                 g_sd  = min(1, sd / contrast_ok)
                 c_image = g_b * g_sd * (1 - min(1, f_sat / sat_max)) * (1 - min(1, f_dark / dark_max))

Tong hop:
    c_raw = clip( sum_i w_i * c_i , 0, 1 )          w = conf_weights (mac dinh bands .35, align .25, pixels .2, image .2)
    c     = alpha * c_raw + (1 - alpha) * c_prev     (EMA, alpha = conf_ema_alpha; khung dau: c = c_raw)

Thuan Python + numpy/OpenCV, khong phu thuoc phan cung -> chay offline (replay, pytest).
"""
import math

import cv2
import numpy as np

DEFAULTS = {
    'conf_weights': {'bands': 0.35, 'align': 0.25, 'pixels': 0.2, 'image': 0.2},
    'conf_ema_alpha': 0.3,
    'conf_bands': 6,
    'tape_width_mm': 34.0,          # do tren video chuyen 108 (2026-12-01): trung vi 34 mm
    'tape_width_px': 22.0,          # dung khi KHONG co ground_calib (anh 320 px)
    'band_width_lo': 0.4,
    'band_width_hi': 2.5,
    'align_res0_mm': 8.0,
    'align_res0_px': 4.0,
    'pixels_q_lo': 0.2,
    'pixels_q_hi': 4.0,
    'img_brightness': [25, 60, 200, 245],
    'img_contrast_ok': 25.0,
    'img_sat_max': 0.20,
    'img_dark_max': 0.60,
}


def _trap(x, a, b, c, d):
    """Ham hinh thang: 0 ngoai [a, d], tang tuyen tinh [a, b], 1 trong [b, c], giam [c, d]."""
    if x <= a or x >= d:
        return 0.0
    if x < b:
        return (x - a) / (b - a)
    if x <= c:
        return 1.0
    return (d - x) / (d - c)


def _clip01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else float(x)


class CameraConfidence:
    """cc = CameraConfidence(cfg['fusion'], cfg['line'], gcal);  r = cc.update(frame[, mask])  -> dict (xem keys())."""

    KEYS = ('c', 'c_raw', 'c_bands', 'c_align', 'c_pixels', 'c_image',
            'brightness', 'contrast', 'f_sat', 'f_dark', 'px_q', 'n_bands_ok')

    def __init__(self, fcfg=None, line_cfg=None, gcal=None):
        self.p = dict(DEFAULTS)
        self.p.update(fcfg or {})
        self.line_cfg = dict(line_cfg or {})
        self.g = gcal if gcal and gcal.get('scale_coef') else None
        self._det = None
        self.c_prev = None
        self._cache = {}        # (y0, rh, h) -> (w_exp tung hang ROI, r0): khong doi giua cac khung

    # ---------- tien ich ----------
    def _scale(self, y_norm):
        """mm / px o hang y (0..1). Khong co hieu chuan -> None."""
        if self.g is None:
            return None
        from line_vision import ground_scale
        return float(ground_scale(self.g, y_norm))

    def _ground_y(self, y_norm):
        from line_vision import ground_dist_mm
        return float(ground_dist_mm(self.g, y_norm))

    def _w_exp(self, y_norm):
        """Be rong bang keo ky vong (px) o hang y."""
        s = self._scale(y_norm)
        return self.p['tape_width_mm'] / s if s else self.p['tape_width_px']

    def _geom(self, y0, rh, h, w):
        key = (y0, rh, h, w)
        if key not in self._cache:
            we = np.array([self._w_exp((y0 + i) / float(h)) for i in range(rh)])
            self._cache[key] = (we, max(float(we.sum()) / (rh * w), 1e-6))
        return self._cache[key]

    def _mask(self, roi):
        if self._det is None:
            from line_vision import LineDetector
            self._det = LineDetector(dict(self.line_cfg), None)
        return self._det.mask(roi)

    def reset(self):
        self.c_prev = None

    # ---------- thanh phan ----------
    @staticmethod
    def _longest_run(row):
        """(be rong, tam) cua doan pixel lien tiep dai nhat trong 1 hang mask; (0, None) neu trong."""
        xs = np.flatnonzero(row)
        if xs.size == 0:
            return 0, None
        br = np.flatnonzero(np.diff(xs) > 1)
        starts = np.r_[0, br + 1]
        ends = np.r_[br, xs.size - 1]
        k = int(np.argmax(ends - starts))
        a, b = xs[starts[k]], xs[ends[k]]
        return int(b - a + 1), (a + b) / 2.0

    def bands(self, mask, y0, h):
        """-> (c_bands, [(y_norm, x_px)] tam cac dai hop le)."""
        rh, w = mask.shape[:2]
        n = int(self.p['conf_bands'])
        good, score = [], 0.0
        for k in range(n):
            a, b = rh * k // n, rh * (k + 1) // n
            r = (a + b) // 2
            y_norm = (y0 + r) / float(h)
            # gop 3 hang giua dai (it nhay hon 1 hang)
            row = mask[max(a, r - 1): min(b, r + 2)].max(axis=0)
            width, cx = self._longest_run(row)
            if width == 0:
                continue
            we = self._geom(y0, rh, h, w)[0][r]
            if self.p['band_width_lo'] * we <= width <= self.p['band_width_hi'] * we:
                score += 1.0
                good.append((y_norm, cx))
            elif width > self.p['band_width_hi'] * we:
                score += 0.5
        return score / n, good

    def align(self, pts, w):
        if len(pts) < 3:
            return 0.0, None
        yn = np.array([p[0] for p in pts])
        xp = np.array([p[1] for p in pts])
        if self.g is not None:
            from line_vision import ground_dist_mm, ground_scale
            ys = ground_dist_mm(self.g, yn)                              # vector hoa (nhanh hon goi tung diem)
            xs = (xp - w / 2.0) * ground_scale(self.g, yn)
            res0 = self.p['align_res0_mm']
        else:
            ys, xs, res0 = yn * 240.0, xp, self.p['align_res0_px']
        deg = 2 if len(pts) >= 4 else 1
        coef = np.polyfit(ys, xs, deg)
        rms = float(np.sqrt(np.mean((np.polyval(coef, ys) - xs) ** 2)))
        return math.exp(-rms / res0), rms

    def pixels(self, mask, y0, h):
        rh, w = mask.shape[:2]
        r = float(np.count_nonzero(mask)) / mask.size
        q = r / self._geom(y0, rh, h, w)[1]
        lo, hi = self.p['pixels_q_lo'], self.p['pixels_q_hi']
        if q <= lo or q >= hi:
            c = 0.0
        elif q < 1.0:
            c = (q - lo) / (1.0 - lo)
        else:
            c = (hi - q) / (hi - 1.0)
        return c, q

    def image(self, roi):
        v = roi[::2, ::2].max(axis=2)          # V cua HSV = max(B, G, R); lay mau 1/2 moi chieu (du cho thong ke)
        b, sd = float(v.mean()), float(v.std())
        f_sat = float(np.count_nonzero(v >= 250)) / v.size
        f_dark = float(np.count_nonzero(v <= 20)) / v.size
        c = (_trap(b, *self.p['img_brightness'])
             * min(1.0, sd / self.p['img_contrast_ok'])
             * (1.0 - min(1.0, f_sat / self.p['img_sat_max']))
             * (1.0 - min(1.0, f_dark / self.p['img_dark_max'])))
        return c, b, sd, f_sat, f_dark

    # ---------- tong hop ----------
    def evaluate(self, frame, mask=None):
        """Do tin cay 1 khung, KHONG cap nhat EMA. mask: mask line cua ROI (tu LineDetector.mask) neu da co."""
        h, w = frame.shape[:2]
        y0 = int(h * self.line_cfg.get('roi_top', 0.40))
        y1 = int(h * self.line_cfg.get('roi_bottom', 1.0))
        roi = frame[y0:y1]
        if mask is None:
            mask = self._mask(roi)
        cb, pts = self.bands(mask, y0, h)
        ca, _ = self.align(pts, w)
        cp, q = self.pixels(mask, y0, h)
        ci, b, sd, fs, fd = self.image(roi)
        wt = self.p['conf_weights']
        raw = _clip01(wt['bands'] * cb + wt['align'] * ca + wt['pixels'] * cp + wt['image'] * ci)
        return {'c_raw': raw, 'c_bands': cb, 'c_align': ca, 'c_pixels': cp, 'c_image': ci,
                'brightness': b, 'contrast': sd, 'f_sat': fs, 'f_dark': fd, 'px_q': q, 'n_bands_ok': len(pts)}

    def update(self, frame, mask=None):
        """evaluate() + lam muot EMA -> them key 'c'."""
        r = self.evaluate(frame, mask)
        a = self.p['conf_ema_alpha']
        self.c_prev = r['c_raw'] if self.c_prev is None else a * r['c_raw'] + (1 - a) * self.c_prev
        r['c'] = self.c_prev
        return r
