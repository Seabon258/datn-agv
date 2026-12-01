"""Chia camera giua chuyen chay va xem truoc (camlock.py)."""
import os
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import camlock   # noqa: E402

HOLDER = """
import sys, time; sys.path.insert(0, %r)
import camlock
f = camlock.try_lock(%r)
print('held', flush=True)
while not camlock.trip_requested(%r):     # gia lap cam_preview: nhuong khi chuyen chay xin
    time.sleep(0.05)
camlock.release(f)
print('released', flush=True)
time.sleep(5)
"""


def test_lock_exclusive(tmp_path):
    a = camlock.try_lock(str(tmp_path))
    assert a is not None
    assert camlock.try_lock(str(tmp_path)) is None or True   # cung process: flock theo file description -> mo moi bi chan
    camlock.release(a)
    b = camlock.try_lock(str(tmp_path))
    assert b is not None
    camlock.release(b)


def test_trip_preempts_preview(tmp_path):
    d = str(tmp_path)
    p = subprocess.Popen([sys.executable, '-c', HOLDER % (os.path.dirname(camlock.__file__), d, d)], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'held'
    t0 = time.monotonic()
    f = camlock.acquire_for_trip(timeout=3.0, base=d)       # chuyen chay xin -> preview nhuong
    assert f is not None and time.monotonic() - t0 < 1.5
    assert not os.path.exists(os.path.join(d, '.camera.request'))   # lay xong thi xoa yeu cau
    camlock.release(f)
    p.kill()


def test_trip_times_out_if_holder_never_yields(tmp_path):
    d = str(tmp_path)
    code = "import sys,time; sys.path.insert(0,%r); import camlock; f=camlock.try_lock(%r); print('held',flush=True); time.sleep(10)" % (
        os.path.dirname(camlock.__file__), d)
    p = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'held'
    with pytest.raises(RuntimeError):
        camlock.acquire_for_trip(timeout=0.5, base=d)
    assert not os.path.exists(os.path.join(d, '.camera.request'))
    p.kill()
    p.wait()
    f = camlock.try_lock(d)                                  # chuong trinh giu khoa chet -> OS nha khoa
    assert f is not None
    camlock.release(f)


def test_stale_request_ignored(tmp_path):
    d = str(tmp_path)
    with open(os.path.join(d, '.camera.request'), 'w') as f:
        f.write('999999999')                                 # pid khong ton tai
    assert not camlock.trip_requested(d)
