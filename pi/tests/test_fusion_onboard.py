"""Test P4: fusion/onboard.py (gan M3 vao xe) - doi don vi, van toc tu odometry, khoi tao lai, an toan. Khong can xe."""
import json
import math
import os
import sys

import numpy as np
import pytest
import yaml

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI)
sys.path.insert(0, os.path.join(PI, 'tests'))
from fusion.onboard import OnboardFusion                  # noqa: E402
from test_fusion_confidence import scene                  # noqa: E402

CFG = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))
GCAL = json.load(open(os.path.join(PI, 'ground_calib.json')))
MPC = math.pi * 80 / 3960
LXLY = 274.0


def make():
    return OnboardFusion(CFG, 'M3', GCAL, MPC, LXLY)


def test_body_velocity_from_poses():
    f = make()
    f.body_vel(0.0, (0.0, 0.0, math.radians(90)))           # xe huong +y the gioi
    (vx, vy, wz), dt = f.body_vel(0.5, (0.0, 100.0, math.radians(90) + 0.1))
    assert dt == pytest.approx(0.5)
    assert vx == pytest.approx(0.2) and vy == pytest.approx(0.0, abs=1e-9) and wz == pytest.approx(0.2)
    (vx, vy, wz), _ = f.body_vel(1.0, (-50.0, 100.0, math.radians(90) + 0.1))   # truot sang TRAI xe (-x the gioi)
    assert vy > 0.09 and abs(vx) < 0.02


def test_units_to_pulses_and_straight_line():
    f = make()
    frame = scene(0.0)
    from line_vision import LineDetector
    det = LineDetector(dict(CFG['line']), GCAL)
    out = None
    for i in range(90):                                       # 3 s dung tren line, xe dang chay 0.2 m/s
        r = det.process(frame)
        f.confidence(frame, det.last_mask)
        out = f.step(i / 30.0, r, frame, (i / 30.0 * 200.0, 0.0, 0.0), fresh=(i == 0))
    v_ms = out['vx'] * MPC / 1000.0
    assert 0.2 < v_ms <= CFG['fusion']['v_max'] + 1e-6          # c cao -> chay gan v_max (m/s -> xung/s dung)
    assert abs(out['wz']) < 50
    assert not out['lost'] and out['log']['c'] > 0.8 and out['log']['kf_rejected'] == 0


def test_offset_line_steers_toward_it():
    f = make()
    from line_vision import LineDetector
    det = LineDetector(dict(CFG['line']), GCAL)
    frame = scene(30.0)                                        # line lech PHAI 3 cm -> xe ben TRAI -> re PHAI (wz < 0)
    for i in range(30):
        r = det.process(frame)
        f.confidence(frame, det.last_mask)
        out = f.step(i / 30.0, r, frame, (i * 5.0, 0.0, 0.0), fresh=(i == 0))
    assert out['wz'] < 0
    assert out['log']['kf_d_mm'] == pytest.approx(30, abs=6)


def test_not_initialized_counts_as_lost_and_stops():
    f = make()
    frame = scene(line=False)
    f.confidence(frame)
    out = f.step(0.0, {'found': False}, frame, (0.0, 0.0, 0.0), fresh=True)
    assert out['lost'] and out['vx'] == 0 and out['wz'] == 0


def test_lidar_stop_wins():
    f = make()
    from line_vision import LineDetector
    det = LineDetector(dict(CFG['line']), GCAL)
    frame = scene(0.0)
    for i in range(30):
        r = det.process(frame)
        f.confidence(frame, det.last_mask)
        out = f.step(i / 30.0, r, frame, (i * 6.0, 0.0, 0.0), fresh=(i == 0))
    assert out['vx'] > 0
    f.confidence(frame, det.last_mask)
    out = f.step(1.0, det.process(frame), frame, (180.0, 0.0, 0.0), lidar_zone='STOP')
    assert out['vx'] == 0 and out['wz'] == 0 and out['safety'] == 'lidar_stop'


def test_fresh_resets_filter():
    f = make()
    from line_vision import LineDetector
    det = LineDetector(dict(CFG['line']), GCAL)
    frame = scene(20.0)
    for i in range(10):
        r = det.process(frame)
        f.confidence(frame, det.last_mask)
        f.step(i / 30.0, r, frame, (0.0, 0.0, 0.0), fresh=(i == 0))
    assert f.m.kf.initialized
    blank = scene(line=False)
    f.confidence(blank)
    f.step(1.0, {'found': False}, blank, (0.0, 0.0, 0.0), fresh=True)
    assert not f.m.kf.initialized
