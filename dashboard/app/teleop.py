"""Lai tay tu web (ban phim): backend CHI GIU LENH MOI NHAT trong RAM, khong ghi DB (khong lam cham gi).

Trinh duyet POST /api/teleop ~10 Hz khi dang bat lai tay (ca khi dung yen: gui 0). Chuong trinh xe pi/teleop_web.py
(chi chay khi nguoi dung bam "Bat lai tay" -> lenh TELEOP_START) doc GET /api/teleop/cmd ~20 Hz:
lenh cu hon teleop_web.max_age_s (0.3 s) -> XE DUNG. Mat mang / dong tab / chuyen tab -> khong co lenh moi -> xe dung.
"""
import threading
import time

_lock = threading.Lock()
_cmd = {'vx': 0.0, 'vy': 0.0, 'wz': 0.0, 'speed': 'slow', 'ts': 0.0, 'user': None, 'seq': 0,
        'lift': None}       # yeu cau nang/ha: {'id', 'action': up|down, 'amount': None|'1s', 'ts', 'user'} - xe tu kiem tra


def set_cmd(vx, vy, wz, speed, user):
    with _lock:
        _cmd.update(vx=float(vx), vy=float(vy), wz=float(wz), speed=speed, ts=time.time(), user=user, seq=_cmd['seq'] + 1)
        return dict(_cmd)


def stop(user=None):
    with _lock:
        _cmd.update(vx=0.0, vy=0.0, wz=0.0, ts=time.time(), user=user, seq=_cmd['seq'] + 1)


def request_lift(action, amount, user):
    with _lock:
        lid = ((_cmd['lift'] or {}).get('id') or 0) + 1
        _cmd['lift'] = {'id': lid, 'action': action, 'amount': amount, 'ts': time.time(), 'user': user}
        _cmd.update(vx=0.0, vy=0.0, wz=0.0, ts=time.time())       # nang/ha: banh phai dung
        return lid


def get():
    with _lock:
        d = dict(_cmd)
    d['age_s'] = round(time.time() - d['ts'], 3) if d['ts'] else None
    return d
