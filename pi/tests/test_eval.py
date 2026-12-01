"""Test ha tang thi nghiem P1 (eval/): recorder, label geometry, replay, analyze - khong can xe."""
import csv
import json
import os
import sys
import time

import numpy as np
import pytest
import yaml

PI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PI)
from eval import analyze as A          # noqa: E402
from eval import label_line as LL      # noqa: E402
from eval import recorder as R         # noqa: E402

GCAL = json.load(open(os.path.join(PI, 'ground_calib.json')))
CFG = yaml.safe_load(open(os.path.join(PI, 'config.yaml')))
EXCFG = yaml.safe_load(open(os.path.join(PI, 'experiments.yaml')))


def line_image(x=160, w=320, h=240):
    """Anh gia: nen xam sang + bang keo xanh dam doc tai cot x."""
    im = np.full((h, w, 3), 165, np.uint8)
    im[:, max(0, x - 9):x + 9] = (120, 35, 10)          # BGR xanh duong dam (H ~ 107)
    return im


def ground_line_image(off_mm, w=320, h=240, half_mm=12):
    """Anh gia cua line THANG tren SAN, song song xe, lech off_mm sang phai: chieu nguoc qua ground_calib."""
    from line_vision import ground_scale
    im = np.full((h, w, 3), 165, np.uint8)
    for y in range(h):
        sc = float(ground_scale(GCAL, (y + 0.5) / h))     # mm / pixel ngang o hang nay
        x0, x1 = w / 2 + (off_mm - half_mm) / sc, w / 2 + (off_mm + half_mm) / sc
        im[y, max(0, int(round(x0))):max(0, int(round(x1)))] = (120, 35, 10)
    return im


def make_run(base, exp='TN3', cond='S1', method='M2', **kw):
    rec = R.RunRecorder(str(base), exp, cond, method, measures={'lux': 520}, image_hz='all', check=EXCFG, **kw)
    return rec


def test_recorder_writes_run(tmp_path):
    rec = make_run(tmp_path, copy_files=(os.path.join(PI, 'ground_calib.json'),))
    for i in range(20):
        assert rec.log({'frame': i, 't': i * 0.05, 'mode': 'FOLLOW', 'found': 1, 'wz': i}, line_image())
    rec.event('info', 'thu')
    d = rec.close(result='ok', state='ARRIVED')
    meta = yaml.safe_load(open(os.path.join(d, 'meta.yaml')))
    assert meta['result'] == 'ok' and meta['frames'] == 20 and meta['images'] == 20 and meta['dropped'] == 0
    assert meta['measures'] == {'lux': 520} and meta['exp'] == 'TN3'
    rows = list(csv.DictReader(open(os.path.join(d, 'frames.csv'))))
    assert len(rows) == 20 and rows[3]['img'] == '000003.jpg' and rows[3]['wz'] == '3'
    assert os.path.exists(os.path.join(d, 'img', '000019.jpg')) and os.path.exists(os.path.join(d, 'ground_calib.json'))
    ev = list(csv.DictReader(open(os.path.join(d, 'events.csv'))))
    assert ev[0]['kind'] == 'info'
    assert os.path.basename(d).endswith('_TN3_S1_M2')


def test_recorder_image_rate(tmp_path):
    rec = R.RunRecorder(str(tmp_path), 'TN3', 'S1', 'M2', image_hz=10)
    for i in range(40):                                  # 40 khung @ 20 Hz = 2 s -> ~20 anh @ 10 Hz
        rec.log({'frame': i, 't': i * 0.05}, line_image())
    rec.close()
    assert 18 <= rec.images <= 21 and rec.frames == 40


def test_recorder_never_blocks(tmp_path):
    rec = R.RunRecorder(str(tmp_path), 'TN3', 'S1', 'M2', image_hz=None, queue_max=5)
    slow = rec._fw.writerow

    def slow_write(row):
        time.sleep(0.02)
        slow(row)
    rec._fw.writerow = slow_write                        # dia ghi cham
    t0 = time.perf_counter()
    for i in range(300):
        rec.log({'frame': i})
    assert time.perf_counter() - t0 < 0.1                # vong dieu khien khong bi cho
    rec.close()
    assert rec.dropped > 0 and rec.frames + rec.dropped == 300


def test_recorder_validates_experiment(tmp_path):
    with pytest.raises(ValueError):
        R.RunRecorder(str(tmp_path), 'TN3', 'E9', 'M2', check=EXCFG)
    with pytest.raises(ValueError):
        R.RunRecorder(str(tmp_path), 'TN1', 'E1', 'M3', check=EXCFG)       # TN1 chi dung M2
    with pytest.raises(ValueError):
        R.RunRecorder(str(tmp_path), 'TN9', 'E1', 'M2', check=EXCFG)


def test_parse_and_add_measures(tmp_path):
    assert R.parse_measures(['lux=520', 'load_kg=7.5', 'obj=box']) == {'lux': 520, 'load_kg': 7.5, 'obj': 'box'}
    with pytest.raises(ValueError):
        R.parse_measures(['lux'])
    d = make_run(tmp_path).close(result='ok')
    assert R.latest_run(str(tmp_path)) == d
    meta = R.add_measures(d, {'stop_error_mm': 12})
    assert meta['measures'] == {'lux': 520, 'stop_error_mm': 12}


def test_label_geometry_matches_detector():
    """Nhan click dung tam line phai cho cung lech / goc nhu detector (cung phep doi pixel -> mm)."""
    from line_vision import LineDetector, ground_scale
    for off in (-60.0, 0.0, 60.0):
        im = ground_line_image(off)
        r = LineDetector(dict(CFG['line']), GCAL).process(im)
        assert r['found'] and r['g_offset_mm'] is not None
        assert abs(r['g_offset_mm'] - off) < 8.0              # detector do dung line that
        pts = [(160 + off / float(ground_scale(GCAL, yf)), yf * 240) for yf in (0.45, 0.70)]   # click dung tam line
        lb = LL.label_from_clicks(GCAL, pts, 320, 240)
        assert abs(lb['off_mm'] - off) < 3.0 and abs(lb['off_mm'] - r['g_offset_mm']) < 8.0
        assert abs(lb['ang_deg']) < 1.0 and abs(r['g_angle']) < 2.0
    lr = LL.label_from_clicks(GCAL, [(215, 110), (215, 170)], 320, 240)
    ll = LL.label_from_clicks(GCAL, [(110, 110), (110, 170)], 320, 240)
    assert lr['ang_deg'] > 0 > ll['ang_deg']              # cot lech phai tren anh = line xoe ra ben phai
    assert LL.label_from_clicks(GCAL, [(100, 150), (200, 150)], 320, 240) is None   # 2 diem cung hang


def test_sample_frames_reproducible():
    items = [('%06d.jpg' % i, str(i)) for i in range(500)]
    a, b = LL.sample_frames(items, 80, seed=3), LL.sample_frames(items, 80, seed=3)
    assert a == b and len(a) == 80 and a == sorted(a)
    assert LL.sample_frames(items[:10], 80) == items[:10]


def test_replay_detector(tmp_path):
    from eval.replay import replay
    rec = make_run(tmp_path, copy_files=(os.path.join(PI, 'ground_calib.json'), os.path.join(PI, 'config.yaml')))
    for i in range(6):
        rec.log({'frame': i, 't': i * 0.1}, line_image(160) if i < 4 else np.full((240, 320, 3), 165, np.uint8))
    d = rec.close()
    out = replay(d)
    assert [int(x['found']) for x in out] == [1, 1, 1, 1, 0, 0]
    assert os.path.exists(os.path.join(d, 'replay_detector.csv'))
    out = replay(d, 'confidence')                     # P2: do tin cay c chay offline tren cung du lieu
    cs = [float(x['c_raw']) for x in out]
    assert min(cs[:4]) > max(cs[4:]) and os.path.exists(os.path.join(d, 'replay_confidence.csv'))
    out = replay(d, 'kalman')                         # P4: M3 ngoai vong tren cung du lieu
    assert len(out) == 6 and 'kf_d_mm' in out[0] and os.path.exists(os.path.join(d, 'replay_kalman.csv'))


def test_replay_video(tmp_path):
    """Video chuyen cu (anh goc) -> CSV do tin cay, khong can thu muc runs/."""
    import cv2
    from eval.replay import replay_video
    p = str(tmp_path / 'trip_0001_raw.avi')
    vw = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'MJPG'), 30, (320, 240))
    for i in range(9):
        vw.write(line_image(160) if i < 6 else np.full((240, 320, 3), 165, np.uint8))
    vw.release()
    out = replay_video(p, 'confidence', step=1)
    assert len(out) == 9 and [x['found'] for x in out] == [1] * 6 + [0] * 3
    assert os.path.exists(str(tmp_path / 'trip_0001_raw_confidence.csv'))


def _fake_run(base, cond, method, offs_mm, found_seq, result='ok', truth_seq=None):
    """Lan chay gia co nhan: offs_mm = lech that (nhan), detector lech them 5 mm."""
    rec = R.RunRecorder(str(base), 'TN3', cond, method, image_hz=None)
    time.sleep(1.05)                                      # ten thu muc theo giay -> khong trung
    n = len(found_seq)
    for i in range(n):
        rec.log({'frame': i, 't': i * 0.05, 'mode': 'FOLLOW', 'found': found_seq[i], 'fps': 20, 'proc_ms': 10,
                 'g_offset_mm': offs_mm[i] + 5 if found_seq[i] else '', 'wz': 100 * (i % 2), 'img': '%06d.jpg' % i})
    d = rec.close(result=result)
    with open(os.path.join(d, 'labels.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=LL.LABEL_FIELDS, extrasaction='ignore')
        w.writeheader()
        for i in range(n):
            t = truth_seq[i] if truth_seq else 1
            w.writerow({'img': '%06d.jpg' % i, 'frame': i, 'has_line': t, 'off_mm': offs_mm[i] if t else ''})
    return d


def test_run_metrics(tmp_path):
    offs = [10, -20, 40, 0, 25, -35, 5, 15, 20, -10]
    found = [1, 1, 1, 0, 0, 0, 1, 1, 1, 1]
    truth = [1, 1, 1, 1, 1, 0, 1, 1, 1, 1]
    d = _fake_run(tmp_path, 'S1', 'M2', offs, found, truth_seq=truth)
    m = A.run_metrics(d)
    assert m['frames'] == 10 and m['n_lost'] == 1 and m['lost_pct'] == pytest.approx(30.0)
    assert m['det_acc_pct'] == pytest.approx(80.0)        # 7 TP + 1 TN / 10
    assert m['det_fn_pct'] == pytest.approx(2 / 9 * 100)  # 2 FN tren 9 khung co line
    assert m['det_err_cm_mean'] == pytest.approx(0.5)     # detector lech them 5 mm
    track = [abs(o) / 10 for o, t in zip(offs, truth) if t]
    assert m['track_max_cm'] == pytest.approx(4.0)
    assert m['track_rms_cm'] == pytest.approx(np.sqrt(np.mean(np.square(track))))
    assert m['track_pct3'] == pytest.approx(100 * sum(1 for x in track if x < 3) / len(track))
    assert m['smooth_wz'] == pytest.approx(900 / 0.45)


def test_stats_ci():
    s = A.stats([1.0, 2.0, 3.0])
    assert s['mean'] == 2.0 and s['sd'] == pytest.approx(1.0) and s['ci95'] == pytest.approx(4.303 / np.sqrt(3))
    assert A.stats([])['n'] == 0 and A.stats([5.0])['sd'] is None
    assert A.fmt(A.stats([])) == A.NOT_MEASURED


def test_summary_and_progress(tmp_path):
    runs = tmp_path / 'runs'
    _fake_run(runs, 'S1', 'M2', [10] * 6, [1] * 6)
    _fake_run(runs, 'S1', 'M2', [30] * 6, [1] * 6, result='failed')
    ex = EXCFG['experiments']['TN3']
    metrics, summary = A.summarize('TN3', A.load_runs(str(runs), 'TN3'), ex)
    row = {(r['cond'], r['method']): r for r in summary}
    assert len(summary) == len(ex['conditions']) * len(ex['methods'])      # moi cau hinh deu co dong
    assert row[('S1', 'M2')]['runs'] == 2 and row[('S1', 'M2')]['track_rms_cm']['mean'] == pytest.approx(2.0)
    assert row[('S2', 'M3')]['runs'] == 0
    out = tmp_path / 'out'
    A.write_outputs('TN3', ex, metrics, summary, str(out))
    md = open(out / 'summary.md').read()
    assert A.NOT_MEASURED in md and 'S1' in md
    prog = {(e, c, m): (ok, tot) for e, c, m, ok, tot, need in A.progress(EXCFG, str(runs))}
    assert prog[('TN3', 'S1', 'M2')] == (1, 2) and prog[('TN3', 'S2', 'M1')] == (0, 0)


def test_line_follow_accepts_experiment_args():
    import line_follow
    a = line_follow.build_parser().parse_args(['--exp', 'TN3', '--cond', 'S1', '--method', 'M2',
                                               '--measure', 'lux=520', '--measure', 'load_kg=0'])
    assert a.exp == 'TN3' and a.measure == ['lux=520', 'load_kg=0'] and a.method == 'M2'
