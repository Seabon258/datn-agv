"""Bang ma ArUco (station_map.yaml) + RouteNavigator: tram before/after_back, quang du phong tinh tu cho dan ma."""
import os
import sys

import pytest
import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from route_map import RouteMap, RouteNavigator  # noqa: E402


def _rm():
    return RouteMap(os.path.join(HERE, 'station_map.yaml'))


def test_real_map_valid_and_pickup_turns_first():
    rm = _rm()
    assert rm.stations['PICKUP'].get('before') == 'UTURN'
    assert rm.stations['ZONE_A'].get('after_back_mm') == 500
    assert rm.plan(cargo_type=1) == ['PICKUP', 'ZONE_A']
    assert rm.plan(cargo_type=1, pickup=False) == ['ZONE_A']


def test_tjunction_directions():
    rm = _rm()
    assert rm.junction_dir(35, 'PICKUP') == 'straight'     # J1 di vao: thang vao khu chu U
    assert rm.junction_dir(35, 'ZONE_A') == 'left'         # J1 di vao: trai vao ZONE_A
    assert rm.junction_dir(36, 'ZONE_A') == 'right'        # J2 tu khu chu U quay ra: ZONE_A ben phai
    assert rm.junction_dir(36, 'PICKUP') == 'straight'


@pytest.mark.parametrize('bad', [{'before': 'SPIN'}, {'after_back_mm': 900}, {'after_back_mm': 'x'}])
def test_bad_station_keys_rejected(tmp_path, bad):
    d = yaml.safe_load(open(os.path.join(HERE, 'station_map.yaml')))
    d['stations'][1].update(bad)
    p = tmp_path / 'm.yaml'
    p.write_text(yaml.safe_dump(d, allow_unicode=True))
    with pytest.raises(ValueError):
        RouteMap(str(p))


def test_pre_station_fallback_counts_from_marker():
    rm = _rm()
    nav = RouteNavigator(rm, ['PICKUP'], lambda v: v * 1000, stop_extra_m=lambda st: 0.2)
    nav.on_distance(1.0)
    d = nav.on_marker(11, ahead_m=0.6)                     # ma bao truoc dang cach tam xe 0.6 m
    assert d['stop_after_m'] == pytest.approx(0.6 + 0.3 + 0.2)
    assert nav.on_distance(2.0) is None                    # 1.0 m: chua toi
    assert nav.on_distance(2.11)['stop_at_station'] == 1   # 1.1 m sau: dung theo odometry


def test_marker_reset_allows_reconfirm():
    from markers import MarkerDetector
    mk = MarkerDetector({'confirm_frames': 3, 'unlock_frames': 15, 'process_every_n_frames': 1})
    seen = [{'id': 36, 'cx': 0.5, 'cy': 0.5, 'size': 0.05}]
    mk.detect = lambda f: seen
    got = [mk.update(None) for _ in range(6)]
    assert sum(len(g) for g in got) == 1                   # xac nhan 1 lan roi khoa
    mk.reset(keep=(1,))
    got = [mk.update(None) for _ in range(3)]
    assert sum(len(g) for g in got) == 1                   # dich moi: doc lai ma van con trong anh


def test_junction_read_reverse_uses_routes_reverse():
    rm = _rm()
    nav = RouteNavigator(rm, ['ZONE_A'], lambda v: v * 1000)
    d = nav.on_marker(35, 0.5, rot=2.0)                   # di len (xuoi): ZONE_A ben trai
    assert d['turn_hint'] == 1
    d = nav.on_marker(35, 0.5, rot=-177.0)                # di xuong (nguoc, do that chuyen 86): ZONE_A ben phai
    assert d['turn_hint'] == -1 and 'NGUOC' in d['event']
    nav = RouteNavigator(rm, ['PICKUP'], lambda v: v * 1000)
    d = nav.on_marker(35, 0.5, rot=179.0)                 # nguoc chieu, bang nguoc khong co PICKUP -> bo qua, khong re bua
    assert 'turn_hint' not in d and 'straight_through' not in d


def test_marker_reports_rotation():
    import numpy as np
    from markers import MarkerDetector
    import cv2
    img = np.full((300, 300), 255, np.uint8)
    dct = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    gen = getattr(cv2.aruco, 'generateImageMarker', None) or cv2.aruco.drawMarker      # OpenCV >= 4.7 / cu hon
    tag = gen(dct, 35, 120)
    img[90:210, 90:210] = tag
    mk = MarkerDetector({'min_side_px': 12})
    up = mk.detect(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    down = mk.detect(cv2.cvtColor(cv2.rotate(img, cv2.ROTATE_180), cv2.COLOR_GRAY2BGR))
    assert abs(up[0]['rot']) < 10 and abs(abs(down[0]['rot']) - 180) < 10


def test_uturn_sweep_picks_clear_side():
    from line_follow import rot_sweep_clearance as f
    g = dict(front=240, rear=210, half_w=170, head_x=280, head_r=40)
    # LiDAR that tai tram PICKUP (chuyen 85): goc thung carton o 10 gio, 30-34 cm tu tam xe
    pts = [(172, 245), (184, 261), (192, 272), (215, 254), (227, 246), (205, 265), (434, 92), (459, 32)]
    assert f(pts, 1, 200, **g) < 0          # xoay TRAI: dau LiDAR quet qua goc thung -> dam
    assert f(pts, -1, 200, **g) > 15        # xoay PHAI: ho ~3 cm -> duoc
    assert f([], 1, 200, **g) > 1e6


# ---- 14/12: khu THU CONG tren tuyen (--via-manual) + routes_from (re theo tram vua roi)
def test_xuongca_via_manual_plan_and_routes_from():
    import os
    from route_map import RouteMap, RouteNavigator
    rm = RouteMap(os.path.join(os.path.dirname(__file__), '..', 'station_map_xuongca.yaml'))
    via = rm.manual_station()
    assert via == 'THU_CONG'
    assert rm.plan(cargo_type=1, via=via, return_home=True) == ['THU_CONG', 'ZONE_A', 'HOME']
    nav = RouteNavigator(rm, ['THU_CONG', 'ZONE_A', 'HOME'], lambda v: v * 1000)
    nav.on_distance(0.0)
    assert nav.on_marker(36)['turn_hint'] == -1          # di LEN toi quay: J2 re PHAI
    nav.station_done()                                   # xong THU_CONG -> dich ZONE_A
    d = nav.on_marker(38)
    assert d['turn_hint'] == 1                           # ra tu nhanh THU CONG: J2 re TRAI
    assert nav.on_marker(35)['turn_hint'] == -1          # J1 -> ZONE_A re PHAI (nhu tu PICKUP)
    nav2 = RouteNavigator(rm, ['PICKUP', 'ZONE_A', 'HOME'], lambda v: v * 1000)
    nav2.on_distance(0.0)
    nav2.station_done()
    assert nav2.on_marker(37)['turn_hint'] == -1         # ra tu nhanh PICKUP: J2 re PHAI (khong doi)


def test_routes_from_validation(tmp_path):
    import os
    import pytest
    import yaml
    from route_map import RouteMap
    d = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), '..', 'station_map_xuongca.yaml')))
    d['junctions'][0]['routes_from'] = {'KHONG_CO': {'default': 'up'}}
    p = tmp_path / 'm.yaml'
    p.write_text(yaml.safe_dump(d))
    with pytest.raises(ValueError) as e:
        RouteMap(str(p))
    assert 'KHONG_CO' in str(e.value) and '"up"' in str(e.value)
