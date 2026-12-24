"""Lai tay tu web: chan huong di ve phia vat (LiDAR), tang toc tu tu."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def _mod():
    import importlib
    cwd = os.getcwd()
    try:
        return importlib.import_module('teleop_web')
    finally:
        os.chdir(cwd)


GEO = {'front_extent_mm': 320, 'car_width_mm': 430, 'car_length_mm': 450}
TC = {'stop_front_mm': 250, 'stop_side_mm': 120}


def test_block_forward_only_when_obstacle_ahead():
    tw = _mod()
    assert tw.clip_by_lidar(800, 0, [(450, 0)], GEO, TC)[0] == 0          # vat 130 mm truoc mui -> khong tien
    assert tw.clip_by_lidar(-800, 0, [(450, 0)], GEO, TC)[0] == -800      # lui ra van duoc
    assert tw.clip_by_lidar(800, 0, [(900, 0)], GEO, TC)[0] == 800        # vat xa -> tien binh thuong
    assert tw.clip_by_lidar(800, 0, [(450, 400)], GEO, TC)[0] == 800      # vat ngoai be ngang xe


def test_block_sideways_toward_obstacle():
    tw = _mod()
    vx, vy, why = tw.clip_by_lidar(0, 800, [(0, 260)], GEO, TC)          # vat sat hong TRAI
    assert vy == 0 and 'trai' in why
    assert tw.clip_by_lidar(0, -800, [(0, 260)], GEO, TC)[1] == -800      # sang phai (xa vat) van duoc
    assert tw.clip_by_lidar(0, -800, [(0, -260)], GEO, TC)[1] == 0


def test_ramp():
    tw = _mod()
    assert tw.ramp(0, 1000, 150) == 150
    assert tw.ramp(900, 1000, 150) == 1000
    assert tw.ramp(0, -1000, 150) == -150
