#!/usr/bin/env python3
"""Do rung IMU (MPU6050) khi NANG/HA: ghi acc/gyro 50 Hz, so voi luc dung yen.
    python3 imu_lift.py               # chi do nen 3 s, KHONG chay gi
    python3 imu_lift.py 5s            # nen 3 s -> nang 5 s -> nghi 2 s -> ha 5 s (qua main.py Controller, co gioi han + STOP)
Ghi logs/imu_lift_<thoi gian>.csv. Firmware: acc +-2 g (16384 LSB/g), gyro +-500 do/s (65.5 LSB/(do/s))."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))  # tools/ -> dung module o pi/
import math
import os
import sys
import threading
import time

import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
sys.path.insert(0, HERE)
import main as M     # noqa: E402

ACC_LSB, GYRO_LSB = 16384.0, 65.5
cfg = yaml.safe_load(open('config.yaml'))
ctl = M.Controller(cfg, out=lambda s: print(s, flush=True))
rows, phase, run = [], ['NEN'], [True]
last_ms = [None]


def rec():
    while run[0]:
        t = ctl.link.telem
        if t and t['ms'] != last_ms[0]:
            last_ms[0] = t['ms']
            rows.append((time.monotonic(), phase[0], *t['acc'], *t['gyro'], t['heading_deg'], t['lift_pos']))
        time.sleep(0.005)


def stats(ph):
    r = [x for x in rows if x[1] == ph]
    if len(r) < 5:
        return None
    out = {'n': len(r)}
    for i, k in enumerate(('ax', 'ay', 'az')):
        v = [x[2 + i] / ACC_LSB * 1000 for x in r]          # mg
        m = sum(v) / len(v)
        out[k] = (m, math.sqrt(sum((a - m) ** 2 for a in v) / len(v)), max(v) - min(v))
    for i, k in enumerate(('gx', 'gy', 'gz')):
        v = [x[5 + i] / GYRO_LSB for x in r]                 # do/s
        m = sum(v) / len(v)
        out[k] = (m, math.sqrt(sum((a - m) ** 2 for a in v) / len(v)), max(abs(a) for a in v))
    h = [x[8] for x in r]
    out['heading'] = (h[0], h[-1])
    return out


th = threading.Thread(target=rec, daemon=True)
th.start()
arg = sys.argv[1] if len(sys.argv) > 1 else None
try:
    time.sleep(3.0)
    if arg:
        phase[0] = 'NANG'
        ok = ctl.execute('lift up %s' % arg)
        phase[0] = 'NGHI'
        time.sleep(2.0)
        if ok:
            phase[0] = 'HA'
            ctl.execute('lift down %s' % arg)
            phase[0] = 'SAU'
            time.sleep(1.0)
finally:
    run[0] = False
    th.join()
    ctl.close()
os.makedirs('logs', exist_ok=True)
fn = os.path.join('logs', 'imu_lift_%s.csv' % time.strftime('%Y%m%d_%H%M%S'))
with open(fn, 'w') as f:
    f.write('t,phase,ax,ay,az,gx,gy,gz,heading_deg,lift_pos\n')
    for x in rows:
        f.write('%.3f,%s,%d,%d,%d,%d,%d,%d,%.2f,%d\n' % ((x[0] - rows[0][0],) + x[1:]))
print('ghi %s (%d mau)' % (fn, len(rows)))
print('%-5s %4s | %-26s %-26s %-26s | %-20s %-20s %-20s | huong' % ('pha', 'n', 'ax mg TB/do lech/dinh-dinh', 'ay', 'az', 'gx do/s TB/lech/max', 'gy', 'gz'))
for ph in ('NEN', 'NANG', 'NGHI', 'HA', 'SAU'):
    s = stats(ph)
    if s:
        print('%-5s %4d | %s | %s | %s' % (ph, s['n'],
              ' '.join('%7.1f/%5.1f/%5.1f' % s[k] for k in ('ax', 'ay', 'az')),
              ' '.join('%+6.2f/%5.2f/%5.2f' % s[k] for k in ('gx', 'gy', 'gz')),
              '%+.2f -> %+.2f' % s['heading']))
