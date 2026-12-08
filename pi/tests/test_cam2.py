"""Camera 2: do line tren san tu anh (phep bien doi phoi canh) + doc loai hang tu chuoi QR. Anh TONG HOP, khong can camera."""
import json
import math
import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import cam2_person as C2  # noqa: E402

W, H_IMG = 640, 360


def ground_to_img_H():
    """Camera nhin xien xuong san: chon 4 diem san (x toi, y TRAI, mm) <-> 4 diem anh."""
    g = np.float32([[450, 400], [450, -400], [1800, 900], [1800, -900]])
    im = np.float32([[40, 350], [600, 350], [140, 160], [500, 160]])
    return cv2.getPerspectiveTransform(g, im)


@pytest.fixture
def calib(tmp_path):
    Hg2i = ground_to_img_H()
    Hi2g = np.linalg.inv(Hg2i)
    p = tmp_path / 'cam2_ground.json'
    p.write_text(json.dumps({'H': Hi2g.tolist(), 'size': [W, H_IMG]}))
    return str(p), Hg2i


def render_tape(Hg2i, off_mm, ang_deg, tape=34):
    """Ve bang keo xanh: tam line 'phai = tan(ang)*x + off' tren san, rong tape mm."""
    img = np.full((H_IMG, W, 3), (200, 200, 200), np.uint8)         # san xam sang
    a = math.tan(math.radians(ang_deg))
    xs = np.linspace(300, 2200, 60)
    left = np.stack([xs, -(a * xs + off_mm) + tape / 2], 1)          # y TRAI = -phai
    right = np.stack([xs, -(a * xs + off_mm) - tape / 2], 1)
    poly = np.concatenate([left, right[::-1]]).reshape(-1, 1, 2)
    uv = cv2.perspectiveTransform(poly.astype(np.float64), Hg2i).reshape(-1, 2).astype(np.int32)
    cv2.fillPoly(img, [uv], (150, 40, 10))                            # BGR xanh dam -> HSV H~110
    return img


def cfg_for(path):
    return dict(width=W, height=H_IMG, calib=path, hsv_lo=[92, 60, 15], hsv_hi=[125, 255, 200], roi_top=0.3,
                row_step=4, x_range_mm=[450, 1800], tape_mm=[15, 80], min_pts=6, max_rms_mm=20.0)


@pytest.mark.parametrize('off,ang', [(0, 0), (60, 0), (-80, 5), (30, -8)])
def test_ground_line_offset_angle(calib, off, ang):
    path, Hg2i = calib
    gl = C2.GroundLine(cfg_for(path))
    m = gl.measure(render_tape(Hg2i, off, ang))
    assert m['found'], m
    assert abs(m['off_mm'] - off) < 12, m
    assert abs(m['ang_deg'] - ang) < 1.5, m
    assert 0 < m['conf'] <= 1


def test_no_line_and_wrong_size(calib):
    path, Hg2i = calib
    gl = C2.GroundLine(cfg_for(path))
    assert not gl.measure(np.full((H_IMG, W, 3), 200, np.uint8))['found']
    assert not gl.measure(np.full((240, 320, 3), 200, np.uint8))['found']


def test_wide_blue_thing_is_not_tape(calib):
    path, Hg2i = calib
    gl = C2.GroundLine(cfg_for(path))
    assert not gl.measure(render_tape(Hg2i, 0, 0, tape=400))['found']   # tam xanh rong 40 cm khong phai bang keo


def test_parse_cargo():
    assert C2.parse_cargo('AGV-CARGO:2') == 2
    assert C2.parse_cargo('loai 3') == 3
    assert C2.parse_cargo('4') == 4
    assert C2.parse_cargo('https://example.com') is None
    assert C2.parse_cargo('') is None
