"""Test do tin cay camera (fusion/camera_confidence.py, P2) bang anh TONG HOP - khong can xe.

Anh gia: san gach (HSV 87/54/140) + bang keo xanh dam (be rong = fusion.tape_width_mm) (HSV 108/220/40) tren san, chieu qua ground_calib
-> be rong/vi tri dung phoi canh that. Kiem tra c giam dung chieu khi: toi, loa, che line, khong co line, nhieu mau.
"""
import json
import os
import sys

import cv2
import numpy as np
import pytest
import yaml

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI)
from fusion.camera_confidence import CameraConfidence   # noqa: E402
from line_vision import LineDetector, ground_scale       # noqa: E402

GCAL = json.load(open(os.path.join(PI, 'ground_calib.json')))
CFG = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))
W, H = 320, 240


def _hsv(h, s, v):
    return cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()


FLOOR, TAPE = _hsv(87, 54, 140), _hsv(108, 220, 40)


def scene(off_mm=0.0, angle_deg=0.0, tape_mm=None, seed=0, line=True):
    """San + line thang tren san: lech off_mm sang phai, goc angle_deg; nhieu camera nhe."""
    if tape_mm is None:
        tape_mm = CFG['fusion']['tape_width_mm']      # bang keo that (config)
    rng = np.random.default_rng(seed)
    im = np.empty((H, W, 3), np.uint8)
    im[:] = FLOOR
    if line:
        from line_vision import ground_dist_mm
        for y in range(H):
            yn = (y + 0.5) / H
            sc = float(ground_scale(GCAL, yn))
            fwd = float(ground_dist_mm(GCAL, yn))
            cx = off_mm + fwd * np.tan(np.radians(angle_deg))
            x0, x1 = W / 2 + (cx - tape_mm / 2) / sc, W / 2 + (cx + tape_mm / 2) / sc
            im[y, max(0, int(round(x0))):max(0, int(round(x1)))] = TAPE
    noise = rng.normal(0, 4, im.shape)
    return np.clip(im.astype(np.float32) + noise, 0, 255).astype(np.uint8)


def dark(im, k=0.12):
    return np.clip(im.astype(np.float32) * k, 0, 255).astype(np.uint8)


def glare(im, frac=0.45):
    """Vet loa trang chay sang phu len phan duoi anh (den chieu xuong san bong)."""
    out = im.copy()
    yy, xx = np.mgrid[0:H, 0:W]
    blob = ((xx - W / 2) / (W * 0.45)) ** 2 + ((yy - H * 0.75) / (H * frac)) ** 2 < 1
    out[blob] = 255
    return out


def cover(im, frac=0.6):
    """Che line bang giay cung mau san o phan tren cua ROI (frac chieu cao ROI)."""
    out = im.copy()
    y0 = int(H * CFG['line']['roi_top'])
    out[y0:y0 + int((H - y0) * frac)] = FLOOR
    return out


def clutter(im, n=25, seed=1):
    """Nhieu mau: nhieu manh xanh giong mau line rai khap san."""
    rng = np.random.default_rng(seed)
    out = im.copy()
    for _ in range(n):
        x, y = int(rng.integers(0, W)), int(rng.integers(int(H * 0.4), H))
        cv2.circle(out, (x, y), int(rng.integers(6, 16)), TAPE, -1)
    return out


@pytest.fixture()
def cc():
    return CameraConfidence(CFG['fusion'], CFG['line'], GCAL)


def c_of(cc, im):
    return cc.evaluate(im)


def test_detector_sees_synthetic_line():
    det = LineDetector(dict(CFG['line']), GCAL)
    r = det.process(scene(20))
    assert r['found'] and abs(r['g_offset_mm'] - 20) < 8


def test_clean_line_high_confidence(cc):
    for off, ang in ((0, 0), (40, 0), (-60, 10), (0, -20)):
        r = c_of(cc, scene(off, ang))
        assert r['c_raw'] > 0.8, (off, ang, r)
        assert r['c_bands'] > 0.8 and r['c_align'] > 0.8 and r['c_pixels'] > 0.6


def test_components_in_unit_interval(cc):
    for im in (scene(), dark(scene()), glare(scene()), cover(scene()), clutter(scene()), scene(line=False)):
        r = c_of(cc, im)
        for k in ('c_raw', 'c_bands', 'c_align', 'c_pixels', 'c_image'):
            assert 0.0 <= r[k] <= 1.0, (k, r[k])


def test_no_line_low_confidence(cc):
    r = c_of(cc, scene(line=False))
    assert r['c_bands'] == 0 and r['c_align'] == 0 and r['c_pixels'] == 0
    assert r['c_raw'] <= CFG['fusion']['conf_weights']['image'] + 1e-9


def test_dark_lowers_confidence(cc):
    good = c_of(cc, scene())['c_raw']
    r = c_of(cc, dark(scene()))
    assert r['c_image'] < 0.3 and r['c_raw'] < good - 0.4


def test_glare_lowers_confidence(cc):
    good = c_of(cc, scene())
    r = c_of(cc, glare(scene()))
    assert r['f_sat'] > 0.2 and r['c_image'] < 0.1
    assert r['c_raw'] < good['c_raw'] - 0.3


def test_cover_lowers_bands_and_pixels(cc):
    good = c_of(cc, scene())
    r = c_of(cc, cover(scene(), 0.6))
    assert r['c_bands'] < good['c_bands'] - 0.4
    assert r['c_pixels'] < good['c_pixels']
    assert r['c_raw'] < good['c_raw'] - 0.2


def test_clutter_lowers_confidence(cc):
    good = c_of(cc, scene())
    r = c_of(cc, clutter(scene(), 40))
    assert r['c_raw'] < good['c_raw'] - 0.15


def test_monotonic_with_darkness(cc):
    cs = [c_of(cc, dark(scene(), k))['c_raw'] for k in (1.0, 0.5, 0.3, 0.15, 0.05)]
    assert all(a >= b - 0.02 for a, b in zip(cs, cs[1:])), cs
    assert cs[0] - cs[-1] > 0.5


def test_ema_smoothing(cc):
    a = CFG['fusion']['conf_ema_alpha']
    r1 = cc.update(scene())
    assert r1['c'] == pytest.approx(r1['c_raw'])
    r2 = cc.update(scene(line=False))
    assert r2['c'] == pytest.approx(a * r2['c_raw'] + (1 - a) * r1['c'])
    assert r2['c_raw'] < r2['c'] < r1['c']          # 1 khung xau chi keo c xuong 1 phan
    for _ in range(20):
        r = cc.update(scene(line=False))
    assert r['c'] == pytest.approx(r['c_raw'], abs=0.01)
    cc.reset()
    assert cc.update(scene())['c'] == pytest.approx(cc.evaluate(scene())['c_raw'])


def test_accepts_precomputed_mask(cc):
    im = scene(30)
    y0 = int(H * CFG['line']['roi_top'])
    m = LineDetector(dict(CFG['line'])).mask(im[y0:])
    assert cc.evaluate(im, m)['c_raw'] == pytest.approx(cc.evaluate(im)['c_raw'])


def test_without_ground_calib_still_works():
    cc = CameraConfidence(CFG['fusion'], CFG['line'], None)
    # khong ground_calib -> dung tape_width_px (22 px); anh gia ve bang keo 34 mm qua ground_calib laptop ~ 22 px
    good, bad = cc.evaluate(scene(tape_mm=34.0))['c_raw'], cc.evaluate(scene(line=False))['c_raw']
    assert good > 0.6 and bad < 0.25
