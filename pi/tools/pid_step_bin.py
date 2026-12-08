#!/usr/bin/env python3
"""TN1 - Dap ung bac thang van toc 4 banh (PID firmware), dung giao thuc NHI PHAN (stm32_link) tren Pi.

    cd ~/agv && python3 tools/pid_step_bin.py [--levels 1000,2500,4000] [--reps 3] [--hold 2.5] [--rest 1.5]

!!! KE XE LEN: 4 BANH KHONG CHAM DAT. Banh quay toi 4000 xung/s (~26 cm/s neu cham dat).
Ghi: runs/pid_step_<thoi gian>/samples.csv (t, muc, lan, sp, v_M1..v_M4) + summary.csv.
Chi so moi banh, moi lan: t90 (s, tu luc ra lenh toi 90 % muc), vot lo (%), sai so xac lap (% trung binh 0,8 s cuoi),
do rung (SD 0,8 s cuoi, xung/s). Luu y: firmware tang toc do DAT dan 2500 xung/s^2 (WHEEL_ACCEL_CPS2) -> "bac thang"
thuc chat la doc: 4000 xung/s can toi thieu 1,6 s; t90 bao gom ca doc nay.
An toan: luon gui dung khi xong / loi / Ctrl+C / mat telemetry > 0,3 s / co file STOP.
"""
import argparse
import csv
import os
import statistics as st
import sys
import threading
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import yaml  # noqa: E402

from stm32_link import Stm32Link  # noqa: E402

NAMES = ['M1 sau phai (RR)', 'M2 sau trai (RL)', 'M3 truoc phai (FR)', 'M4 truoc trai (FL)']


class Rec:
    def __init__(self):
        self.lock = threading.Lock()
        self.buf = []          # (t_monotonic, speed[4])

    def on_telem(self, t):
        with self.lock:
            self.buf.append((time.monotonic(), list(t['speed'])))

    def since(self, t0):
        with self.lock:
            return [x for x in self.buf if x[0] >= t0]


def metrics(samples, t_cmd, sp, hold):
    out = []
    for w in range(4):
        ts = [s[0] - t_cmd for s in samples]
        vs = [s[1][w] for s in samples]
        t90 = next((t for t, v in zip(ts, vs) if v >= 0.9 * sp), None)
        vmax = max(vs) if vs else 0
        tail = [v for t, v in zip(ts, vs) if t >= hold - 0.8]
        mean = st.mean(tail) if tail else 0
        out.append({'t90_s': round(t90, 3) if t90 is not None else None,
                    'overshoot_pct': round(max(0.0, (vmax - sp) / sp * 100), 1),
                    'ss_err_pct': round((mean - sp) / sp * 100, 2),
                    'ripple_sd': round(st.pstdev(tail), 1) if len(tail) > 1 else None})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--levels', default='1000,2500,4000')
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--hold', type=float, default=2.5)
    ap.add_argument('--rest', type=float, default=1.5)
    a = ap.parse_args()
    levels = [int(x) for x in a.levels.split(',')]
    cfg = yaml.safe_load(open('config.yaml'))
    out_dir = os.path.join('runs', 'pid_step_' + time.strftime('%Y%m%d_%H%M%S'))
    os.makedirs(out_dir)
    rec = Rec()
    link = Stm32Link(cfg['serial_port'], on_telem=rec.on_telem)
    rows, summ = [], []
    try:
        t_wait = time.monotonic()
        while link.telem is None:
            if time.monotonic() - t_wait > 2.0:
                raise RuntimeError('khong co telemetry STM32')
            time.sleep(0.05)
        if link.telem.get('lift_busy'):
            raise RuntimeError('lift dang chay')

        def guard():
            if os.path.exists('STOP'):
                raise RuntimeError('co file STOP')
            if time.monotonic() - link.telem_time > 0.3:
                raise RuntimeError('mat telemetry > 0,3 s')

        for sp in levels:
            for rep in range(1, a.reps + 1):
                t_cmd = time.monotonic()
                while time.monotonic() - t_cmd < a.hold:
                    link.set_speed([sp] * 4)
                    guard()
                    time.sleep(0.05)
                smp = rec.since(t_cmd)
                link.set_speed([0, 0, 0, 0])
                for s in smp:
                    rows.append([round(s[0] - t_cmd, 3), sp, rep, sp] + s[1])
                for w, m in enumerate(metrics(smp, t_cmd, sp, a.hold)):
                    summ.append(dict(level=sp, rep=rep, wheel=NAMES[w], n=len(smp), **m))
                    print('%5d lan %d %-20s t90 %-6s vot lo %5.1f %% sai so xl %+6.2f %% rung %s' % (
                        sp, rep, NAMES[w], m['t90_s'], m['overshoot_pct'], m['ss_err_pct'], m['ripple_sd']))
                t_rest = time.monotonic()
                while time.monotonic() - t_rest < a.rest:
                    link.set_speed([0, 0, 0, 0])
                    guard()
                    time.sleep(0.05)
    finally:
        try:
            link.set_speed([0, 0, 0, 0])
            time.sleep(0.2)
            link.stop()
        finally:
            link.close()
        with open(os.path.join(out_dir, 'samples.csv'), 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['t_s', 'level', 'rep', 'sp', 'v_M1', 'v_M2', 'v_M3', 'v_M4'])
            w.writerows(rows)
        if summ:
            with open(os.path.join(out_dir, 'summary.csv'), 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(summ[0].keys()))
                w.writeheader()
                w.writerows(summ)
        print('ghi:', out_dir)


if __name__ == '__main__':
    main()
