#!/usr/bin/env python3
"""Chay 4 banh lien tuc o 1 toc do (mac dinh 4000 xung/s) de theo doi nhiet DRV8871 / dong co.

    cd ~/agv && python3 tools/wheel_endurance.py [--speed 4000] [--minutes 10]

!!! KE XE LEN: 4 BANH KHONG CHAM DAT. Khi ke banh dong co chay KHONG TAI -> dong nho, ket qua khong dai dien luc co tai.
Ghi runs/wheel_endurance_<thoi gian>/log.csv moi giay: t, toc do 4 banh, pin, co STM32.
Tu dung khi: 1 banh < 70 % toc do dat lien tuc > 2 s (DRV qua nhiet tu ngat / ket banh), mat telemetry > 0,3 s,
co file STOP, Ctrl+C. Moi phut in 1 dong de nguoi do nhiet DRV ghi kem.
"""
import argparse
import csv
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import yaml  # noqa: E402

from stm32_link import Stm32Link  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--speed', type=int, default=4000)
    ap.add_argument('--minutes', type=float, default=10)
    a = ap.parse_args()
    cfg = yaml.safe_load(open('config.yaml'))
    out = os.path.join('runs', 'wheel_endurance_' + time.strftime('%Y%m%d_%H%M%S'))
    os.makedirs(out)
    lock = threading.Lock()
    acc = {'n': 0, 'sum': [0.0] * 4}

    def on_telem(t):
        with lock:
            acc['n'] += 1
            for i in range(4):
                acc['sum'][i] += t['speed'][i]

    link = Stm32Link(cfg['serial_port'], on_telem=on_telem)
    f = open(os.path.join(out, 'log.csv'), 'w', newline='')
    w = csv.writer(f)
    w.writerow(['t_s', 'v_M1', 'v_M2', 'v_M3', 'v_M4', 'batt_v', 'timeout_flag', 'n_samples'])
    reason = 'xong'
    try:
        t_wait = time.monotonic()
        while link.telem is None:
            if time.monotonic() - t_wait > 2.0:
                raise RuntimeError('khong co telemetry STM32')
            time.sleep(0.05)
        if link.telem.get('lift_busy'):
            raise RuntimeError('lift dang chay')
        t0 = time.monotonic()
        t_sec, t_min = t0, t0
        low_since = [None] * 4
        print('chay %d xung/s trong %.1f phut (Ctrl+C de dung)' % (a.speed, a.minutes), flush=True)
        while time.monotonic() - t0 < a.minutes * 60:
            link.set_speed([a.speed] * 4)
            if os.path.exists('STOP'):
                reason = 'co file STOP'
                break
            if time.monotonic() - link.telem_time > 0.3:
                reason = 'mat telemetry > 0,3 s'
                break
            now = time.monotonic()
            if now - t_sec >= 1.0:
                with lock:
                    n = max(1, acc['n'])
                    v = [s / n for s in acc['sum']]
                    acc['n'], acc['sum'] = 0, [0.0] * 4
                tt = link.telem
                w.writerow([round(now - t0, 1)] + [round(x) for x in v] + [tt['batt_v'], int(tt['timeout']), n])
                f.flush()
                if now - t0 > 3.0:                       # bo qua luc tang toc
                    for i in range(4):
                        if v[i] < 0.7 * a.speed:
                            low_since[i] = low_since[i] or now
                        else:
                            low_since[i] = None
                    bad = [i + 1 for i in range(4) if low_since[i] and now - low_since[i] > 2.0]
                    if bad:
                        reason = 'banh M%s < 70%% toc do dat > 2 s (qua nhiet DRV / ket banh?)' % bad
                        break
                if now - t_min >= 60.0:
                    t_min = now
                    print('phut %d: toc do M1..M4 = %s | pin %.2f V  -> DO NHIET DRV BAY GIO' % (
                        round((now - t0) / 60), [round(x) for x in v], tt['batt_v']), flush=True)
                t_sec = now
            time.sleep(0.05)
    except KeyboardInterrupt:
        reason = 'Ctrl+C'
    finally:
        try:
            link.set_speed([0, 0, 0, 0])
            time.sleep(0.2)
            link.stop()
        finally:
            link.close()
            f.close()
        print('DUNG: %s | ghi %s' % (reason, out), flush=True)


if __name__ == '__main__':
    main()
