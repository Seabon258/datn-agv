"""Chia camera bam line giua CHUYEN CHAY (line_follow.py) va XEM TRUOC luc ranh (cam_preview.py).

- Ai dung camera phai giu flock tren .camera.lock (OS tu nha khi chuong trinh chet -> khong ket).
- Chuyen chay LUON uu tien: ghi .camera.request (pid) -> cam_preview thay thi nha camera + khoa trong ~0.2 s
  -> chuyen chay lay khoa, xoa request, mo camera. Het chuyen: nha khoa -> preview duoc mo lai (neu co nguoi xem).
- request cu (chuong trinh chet luc dang cho) tu het han sau REQUEST_TTL_S.
"""
import fcntl
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REQUEST_TTL_S = 15.0


def _paths(base=None):
    b = base or HERE
    return os.path.join(b, '.camera.lock'), os.path.join(b, '.camera.request')


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def try_lock(base=None):
    """Lay khoa camera ngay (khong cho). Tra file (giu de giu khoa) hoac None."""
    lock, _ = _paths(base)
    f = open(lock, 'a+')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except BlockingIOError:
        f.close()
        return None


def release(f):
    if f is not None:
        try:
            f.close()                     # dong file = nha flock
        except OSError:
            pass


def trip_requested(base=None):
    """cam_preview goi: co chuyen chay dang xin camera khong?"""
    _, req = _paths(base)
    try:
        st = os.stat(req)
        pid = int(open(req).read().strip() or 0)
    except (OSError, ValueError):
        return False
    return time.time() - st.st_mtime < REQUEST_TTL_S and _pid_alive(pid) and pid != os.getpid()


def acquire_for_trip(timeout=4.0, base=None):
    """line_follow goi truoc khi mo camera: xin preview nha camera roi lay khoa. Het gio -> RuntimeError."""
    _, req = _paths(base)
    with open(req, 'w') as f:
        f.write(str(os.getpid()))
    t0 = time.monotonic()
    try:
        while True:
            f = try_lock(base)
            if f is not None:
                return f
            if time.monotonic() - t0 > timeout:
                raise RuntimeError('camera dang bi chuong trinh khac giu (cam_view.py? chuyen khac?) qua %.0f s' % timeout)
            time.sleep(0.05)
    finally:
        try:
            if open(req).read().strip() == str(os.getpid()):
                os.remove(req)            # da lay duoc khoa (hoac bo cuoc): preview khong can nhuong nua
        except OSError:
            pass
