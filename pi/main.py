#!/usr/bin/env python3
"""MAIN CONTROLLER - chuong trinh chinh duy nhat de van hanh AGV.

    python3 main.py                                  # che do tuong tac: go lenh (help de xem)
    python3 main.py run --dest ZONE_C --return-home  # chay 1 lenh roi thoat (dashboard goi kieu nay)
    python3 main.py lift up                          # nang 1 lan chuan (lift.up_s trong config.yaml)
    python3 main.py "lift up; run --dest ZONE_C; lift down"     # trinh tu nhieu buoc, buoc nao loi thi dung chuoi

Trang thai:  IDLE -> FOLLOW_LINE -> (LIFTING / LOWERING tai tram) -> IDLE
             IDLE -> LIFTING / LOWERING (lenh lift) -> IDLE
             bat ky -> STOP (lenh stop, file STOP, Ctrl+C, mat telemetry STM32, loi) -> chi ra khi go 'reset'

Chia tai nguyen (khong xung dot):
  - UART STM32: main.py mo 1 Stm32Link duy nhat, giu suot phien (co khoa .stm32.lock: chuong trinh khac khong mo duoc).
    Pi khong dung GPIO/PWM cho dong co - STM32 lo het, Pi chi gui lenh qua UART.
  - Camera + LiDAR: line_follow mo luc bat dau chuyen, dong khi ket thuc (moi luc chi 1 chuyen chay).
  - Banh va lift khong bao gio chay cung luc: lift chi chay o IDLE khi 4 banh dung yen; trong chuyen, line_follow
    tu khoa banh (vx = vy = wz = 0) suot buoc NANG_HA.
"""
import os
import queue
import shlex
import signal
import sys
import threading
import time

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

from db import AgvDB                                # noqa: E402
from lift import LiftController, LiftError          # noqa: E402

IDLE, FOLLOW_LINE, LIFTING, LOWERING, STOP = 'IDLE', 'FOLLOW_LINE', 'LIFTING', 'LOWERING', 'STOP'
STOP_FILE = os.path.join(HERE, 'STOP')
# ket thuc chuyen voi cac trang thai nay -> khong chac an toan -> chot STOP, phai 'reset'
TRIP_STOP_STATES = ('ESTOP', 'STOPPED', 'LIFT_TIMEOUT', 'CAMERA_ERROR')

HELP = """Lenh TAT (hay dung):
  pickup [loai] [tham so]            lay hang tu dong: PICKUP -> kho theo loai (mac dinh 1 = ZONE_A) -> ve HOME
  thucong [loai] [tham so]           khu thu cong: xe CHO dat hang -> go "ok" -> nang -> kho -> ve HOME
  run --cargo N --via-manual --return-home   HOME -> quay thu cong (cho, go "ok") -> kho (cho, go "lay") -> HOME
  ok                                 (luc xe dang CHO HANG) bao da dat hang xong
  tien|lui|trai|phai CM [toc do]     di thang / ngang CM cm (mac dinh 600 xung/s). VD: lui 30
  xoay DO [toc do]                   xoay tai cho (+ = trai, - = phai). VD: xoay 180
  them --no-lift vao pickup/thucong de thu lo trinh khong nang that; them --khong-ve de khong ve HOME
Lenh day du:
  run [TRAM] [tham so line_follow]   vd: run ZONE_C --return-home | run --cargo 2 | run --no-lift --dest ZONE_A
  lift up [5s|4000]                  nang (mac dinh 1 lan chuan = lift.up_s)
  lift down [5s|4000]                ha (mac dinh ve DAY)
  lift zero                          xac nhan cang dang o DAY (sau khi ha bang tay)
  lift                               xem do cao cang
  exp TN COND METHOD [k=v ...] [tham so line_follow]
                                     chay 1 lan thi nghiem + ghi log runs/...  vd: exp TN3 S1 M2 lux=520 --dest ZONE_C
  measure k=v [k=v ...]              them so do tay vao lan thi nghiem VUA chay (vd: measure stop_error_mm=12)
  progress [TN]                      tien do thi nghiem (da chay / can chay)
  pause / resume                     tam dung / chay tiep chuyen dang chay
  stop                               DUNG KHAN (chot trang thai STOP)
  reset                              thoat STOP (xoa file STOP) -> IDLE
  status | help | quit
  Nhieu lenh 1 dong: cach nhau bang ';' (lenh nao loi thi dung ca chuoi)."""


def _sigterm(signum, frame):
    raise KeyboardInterrupt


class Controller:
    def __init__(self, cfg, link=None, no_robot=False, db=None, out=print):
        self.cfg, self.no_robot, self.out = cfg, no_robot, out
        self.db = db or AgvDB(cfg['database'])
        self.telem_timeout = float(cfg.get('main', {}).get('telem_timeout_s', 0.5))
        self.q = queue.Queue()                    # lenh go vao trong luc dang ban (chi stop / pause / resume / status)
        self.state, self.detail, self.stop_reason, self.last_why = IDLE, '', None, None
        self.link = link
        if self.link is None and not no_robot:
            from stm32_link import Stm32Link
            self.link = Stm32Link(cfg['serial_port'])     # loi khoa cong -> RuntimeError (chuong trinh khac dang chay)
            t0 = time.monotonic()
            while not self.link.telem and time.monotonic() - t0 < 2.0:
                time.sleep(0.05)
            if not self.link.telem:
                self.link.close()
                raise SystemExit('Khong nhan duoc telemetry tu STM32 - kiem tra day UART / nguon STM32')
        self.lift = LiftController(self.link, cfg.get('lift', {}), self.db) if self.link else None
        if os.path.exists(STOP_FILE):
            self._set(STOP, 'con file STOP tu lan truoc')
            self.stop_reason = 'con file STOP'
        else:
            self._set(IDLE)
        if self.lift and not self.lift.known:
            self.out('CHU Y: chua biet do cao cang. Ha cang xuong DAY (bang tay neu can) roi go "lift zero".')

    # ----- trang thai -----
    def _set(self, st, detail=''):
        if st != self.state or detail != self.detail:
            self.out('[%s]%s' % (st, (' ' + detail) if detail else ''))
        self.state, self.detail = st, detail
        try:
            if st != FOLLOW_LINE:                      # trong chuyen line_follow tu cap nhat trang thai
                self.db.set_status(state=st, trip_id=None)
        except Exception:
            pass

    def telem_age(self):
        return (time.monotonic() - self.link.telem_time) if self.link else 0.0

    def stop_check(self):
        """Goi lien tuc trong chuyen / luc nang ha. Tra ly do dung hoac None (nho lai o self.last_why)."""
        why = self._why()
        if why:
            self.last_why = why
        return why

    def _why(self):
        while True:
            try:
                c = self.q.get_nowait()
            except queue.Empty:
                break
            w = c.strip().split()[0].lower() if c.strip() else ''
            if w == 'stop':
                return 'lenh stop'
            if w == 'ok' and self.state == FOLLOW_LINE:
                self.db.push_command('cargo_ok')          # line_follow --wait-cargo: da dat hang xong
                self.out('-> da bao DAT HANG XONG (xe kiem tra quanh xe trong roi moi nang)')
                continue
            if w == 'lay' and self.state == FOLLOW_LINE:
                self.db.push_command('cargo_taken')       # line_follow --via-manual: nguoi da lay hang o kho
                self.out('-> da bao DA LAY HANG (xe kiem tra quanh xe trong roi moi di tiep)')
                continue
            if w in ('pause', 'resume') and self.state == FOLLOW_LINE:
                self.db.push_command(w)            # line_follow doc hang lenh nay moi vong
                self.out('-> %s' % w)
            elif w == 'status':
                self.out(self.status_text())
            elif w:
                self.out('dang %s - chi nhan stop / ok / pause / resume / status (bo qua "%s")' % (self.state, c.strip()))
        if os.path.exists(STOP_FILE):
            return 'file STOP'
        if self.link and self.telem_age() > self.telem_timeout:
            return 'mat telemetry STM32 %.1f s' % self.telem_age()
        return None

    def enter_stop(self, reason):
        if self.link:
            try:
                self.link.stop()                       # dung banh + stepper
            except Exception:
                pass
        try:
            open(STOP_FILE, 'w').close()               # cac chuong trinh khac (dashboard, line_follow) cung thay
        except OSError:
            pass
        self.stop_reason = reason
        self.db.event('estop', 'Main Controller -> STOP: %s' % reason)
        self._set(STOP, reason)

    def status_text(self):
        s = 'trang thai %s%s' % (self.state, (' (%s)' % self.detail) if self.detail else '')
        if self.state == STOP:
            s += ' | ly do: %s' % self.stop_reason
        if self.link and self.link.telem:
            t = self.link.telem
            s += ' | STM32 OK (%.2f s truoc) | lift_pos %d%s' % (self.telem_age(), t['lift_pos'], ' BUSY' if t.get('lift_busy') else '')
        elif self.link:
            s += ' | STM32 KHONG co telemetry'
        if self.lift:
            s += ' | cang: %s' % (('%d buoc tren DAY (toi da %d)' % (self.lift.height, self.lift.max_height()))
                                  if self.lift.known else 'CHUA BIET (go "lift zero" khi cang o day)')
        return s

    # ----- lenh -----
    def cmd_run(self, toks):
        if toks and not toks[0].startswith('-'):
            toks = ['--dest', toks[0]] + toks[1:]          # 'run ZONE_C' = 'run --dest ZONE_C'
        if self.no_robot and '--no-robot' not in toks:
            toks = toks + ['--no-robot']
        import line_follow
        if self.lift and self.lift.height > int(self.cfg.get('main', {}).get('run_max_lift_steps', 200)) and '--no-lift' not in toks:
            # chuyen moi se NANG them 1 lan chuan o PICKUP -> vuot hanh trinh (chuyen 104 ket thuc khi dang nang 6400 buoc)
            self.out('tu choi: cang dang NANG %d buoc - ha ve DAY truoc ("lift down")' % self.lift.height)
            self.db.event('error', 'Main Controller tu choi run: cang dang nang %d buoc' % self.lift.height)
            return False
        self._set(FOLLOW_LINE)
        p0 = self.link.telem['lift_pos'] if self.link and self.link.telem else None

        def on_state(st, lift_act):
            if lift_act == 'LIFT_UP':
                self._set(LIFTING, 'tai tram')
            elif lift_act == 'LIFT_DOWN':
                self._set(LOWERING, 'tai tram')
            else:
                self.state, self.detail = FOLLOW_LINE, st      # che do con cua line_follow (FOLLOW_LINE, NE_THEO_QD...)

        res, self.last_why = None, None
        try:
            res = line_follow.main(toks, link=self.link, stop_check=self.stop_check, on_state=on_state)
        except SystemExit as e:                             # loi luc chuan bi (camera, LiDAR, ban do...) - xe chua chay
            if self.link:
                self.link.stop()
            self.out('khong chay duoc: %s' % e)
            self._set(IDLE)
            return False
        finally:
            if self.lift and p0 is not None and self.link.telem:
                self.lift.add_moved((self.link.telem['lift_pos'] - p0) * self.lift.dir_sign)   # nang/ha tai tram
        if res is None:                                     # --calib
            self._set(IDLE)
            return True
        st, result = res
        if st in TRIP_STOP_STATES:
            self.enter_stop(self.last_why or self.stop_check() or 'chuyen ket thuc %s' % st)
            return False
        self._set(IDLE, '' if result == 'ok' else 'chuyen truoc: %s' % st)
        return result == 'ok'

    def cmd_lift(self, toks):
        if not self.lift:
            self.out('khong co STM32 (--no-robot)')
            return False
        sub = toks[0].lower() if toks else ''
        if sub == '':
            self.out(self.status_text())
            return True
        if sub == 'zero':
            if self.link.telem and self.link.telem.get('lift_busy'):
                self.out('lift dang chay - khong dat 0 duoc')
                return False
            self.lift.set_zero()
            self.db.event('info', 'lift zero: nguoi van hanh xac nhan cang o DAY')
            self.out('da dat cang = DAY (0 buoc)')
            return True
        if sub not in ('up', 'down'):
            self.out('lift up | lift down | lift zero')
            return False
        up = sub == 'up'
        try:
            n = self.lift.parse_amount(toks[1] if len(toks) > 1 else None)
            self.lift.check(up, n if n is not None else (self.lift.standard_steps() if up else self.lift.height))
        except (LiftError, ValueError) as e:
            self.out('tu choi: %s' % e)
            return False
        self._set(LIFTING if up else LOWERING)
        try:
            r = self.lift.move(up, n, stop_check=self.stop_check, note=' '.join(toks))
        except LiftError as e:
            self.out('tu choi: %s' % e)
            self._set(IDLE)
            return False
        self.out('%s: %+d buoc, cang o %d buoc%s' % ('NANG' if up else 'HA', r['moved'], r['height'],
                                                   '' if r['ok'] else ' | LOI: %s' % r['reason']))
        if not r['ok']:
            self.enter_stop('lift: %s' % r['reason'])
            return False
        self._set(IDLE)
        return True

    def execute(self, line):
        """Chay 1 dong lenh (co the nhieu lenh cach nhau ';'). Tra True neu tat ca OK."""
        for part in [p.strip() for p in line.split(';') if p.strip()]:
            try:
                toks = shlex.split(part)
            except ValueError as e:
                self.out('lenh sai: %s' % e)
                return False
            w, rest = toks[0].lower(), toks[1:]
            if w in ('help', '?'):
                self.out(HELP)
                continue
            if w == 'status':
                self.out(self.status_text())
                continue
            if w == 'stop':
                self.enter_stop('lenh stop')
                return False
            if w == 'reset':
                if self.link and self.telem_age() > self.telem_timeout:
                    self.out('khong reset duoc: mat telemetry STM32')
                    return False
                if os.path.exists(STOP_FILE):
                    os.remove(STOP_FILE)
                self.stop_reason = None
                self.db.event('info', 'Main Controller: reset STOP -> IDLE')
                self._set(IDLE)
                continue
            if w in ('pause', 'resume'):
                self.out('khong co chuyen nao dang chay')
                continue
            if w == 'measure':
                if not self.cmd_measure(rest):
                    return False
                continue
            if w == 'progress':
                self.cmd_progress(rest)
                continue
            if w == 'exp':
                if len(rest) < 3:
                    self.out('exp TN COND METHOD [k=v ...] [tham so line_follow]   (vd: exp TN3 S1 M2 lux=520)')
                    return False
                kv = [x for x in rest[3:] if '=' in x and not x.startswith('-')]
                more = [x for x in rest[3:] if x not in kv]
                w, rest = 'run', ['--exp', rest[0], '--cond', rest[1], '--method', rest[2]] + \
                    [y for x in kv for y in ('--measure', x)] + more
            if w in ('pickup', 'thucong'):
                cargo = rest[0] if rest and rest[0].isdigit() else '1'
                more = rest[1:] if rest and rest[0].isdigit() else rest
                home = '--khong-ve' not in more
                more = [x for x in more if x != '--khong-ve']
                w, rest = 'run', ['--cargo', cargo] + (['--wait-cargo'] if toks[0].lower() == 'thucong' else []) + \
                    (['--return-home'] if home else []) + more
            if w == 'ok':
                self.out('khong co chuyen nao dang cho dat hang')
                continue
            if w in ('tien', 'lui', 'trai', 'phai', 'xoay'):
                if self.state == STOP:
                    self.out('dang STOP (%s) - go "reset" truoc' % self.stop_reason)
                    return False
                if not self.cmd_move(w, rest):
                    if len(line.split(';')) > 1:
                        self.out('dung chuoi lenh o: %s' % part)
                    return False
                continue
            if w not in ('run', 'lift'):
                self.out('lenh khong biet: %s (go help)' % w)
                return False
            if self.state == STOP and not (w == 'lift' and (not rest or rest[0] in ('zero',))):
                self.out('dang STOP (%s) - go "reset" truoc' % self.stop_reason)
                return False
            ok = self.cmd_run(rest) if w == 'run' else self.cmd_lift(rest)
            if not ok:
                if len(line.split(';')) > 1:
                    self.out('dung chuoi lenh o: %s' % part)
                return False
        return True

    def cmd_move(self, kind, toks):
        """Di chuyen ngan bang ket noi STM32 cua main (khong mo cong rieng nhu move.py). Dung khi: du quang, stop, file STOP,
        mat telemetry, qua thoi gian. LiDAR KHONG kiem tra (nhu move.py) - nguoi van hanh phai nhin."""
        import math
        if not self.link:
            self.out('khong co STM32 (--no-robot)')
            return False
        try:
            amount = float(toks[0])
            speed = int(toks[1]) if len(toks) > 1 else (800 if kind == 'xoay' else 600)
        except (IndexError, ValueError):
            self.out('%s %s [toc do]   vd: lui 30 | xoay 180' % (kind, 'DO' if kind == 'xoay' else 'CM'))
            return False
        if self.link.telem.get('lift_busy'):
            self.out('lift dang chay - khong di chuyen')
            return False
        speed = max(200, min(2000, abs(speed)))
        geo = self.cfg.get('geometry', {})
        k = math.pi * geo.get('wheel_diam_mm', 80) / geo.get('enc_cpr', 3960)          # mm / xung
        vec = {'tien': (1, 0), 'lui': (-1, 0), 'trai': (0, 1), 'phai': (0, -1)}
        e0 = list(self.link.telem['enc'])
        hp = self.link.telem['heading_deg']
        turned, done = 0.0, 0.0
        target = abs(amount) if kind == 'xoay' else abs(amount) * 10.0
        limit = (target / 30.0 if kind == 'xoay' else target / (speed * k)) * 2.0 + 3.0
        self._set('MOVE', '%s %g' % (kind, amount))
        t0, reason = time.monotonic(), None
        try:
            while True:
                why = self.stop_check()
                if why:
                    reason = why
                    break
                t = self.link.telem
                if kind == 'xoay':
                    hd = t['heading_deg']
                    turned += (hd - hp + 180.0) % 360.0 - 180.0
                    hp = hd
                    done = abs(turned)
                    if done >= target - 2.0:
                        break
                    self.link.drive(0, 0, int(speed if amount > 0 else -speed), hold=False)
                else:
                    de = [a - b for a, b in zip(t['enc'], e0)]
                    fwd, lat = sum(de) / 4.0 * k, (-de[3] + de[1] - de[0] + de[2]) / 4.0 * k
                    done = abs(fwd if kind in ('tien', 'lui') else lat)
                    if done >= target - 3.0:
                        break
                    vx, vy = vec[kind]
                    self.link.drive(int(vx * speed), int(vy * speed), 0, hold=True)
                if time.monotonic() - t0 > limit:
                    reason = 'qua %.0f s' % limit
                    break
                time.sleep(0.02)
        finally:
            self.link.drive(0, 0, 0, hold=False)
            time.sleep(0.3)
        unit = 'do' if kind == 'xoay' else 'cm'
        got = done if kind == 'xoay' else done / 10.0
        if reason:
            self.out('%s %g: DUNG giua chung (%s), da di %.1f %s' % (kind, amount, reason, got, unit))
            self.enter_stop('%s: %s' % (kind, reason))
            return False
        self.out('%s %g: xong %.1f %s' % (kind, amount, got, unit))
        self.db.event('info', 'main: %s %g -> %.1f %s' % (kind, amount, got, unit))
        self._set(IDLE)
        return True

    def _runs_dir(self):
        cfg = yaml.safe_load(open(os.path.join(HERE, 'experiments.yaml')))
        return os.path.join(HERE, cfg.get('runs_dir', 'runs')), cfg

    def cmd_measure(self, toks):
        from eval.recorder import add_measures, latest_run, parse_measures
        try:
            ms = parse_measures(toks)
        except ValueError as e:
            self.out(str(e))
            return False
        if not ms:
            self.out('measure k=v [k=v ...]')
            return False
        d = latest_run(self._runs_dir()[0])
        if d is None:
            self.out('chua co lan thi nghiem nao')
            return False
        meta = add_measures(d, ms)
        self.out('%s: %s' % (os.path.basename(d), ', '.join('%s=%s' % kv for kv in meta['measures'].items())))
        return True

    def cmd_progress(self, toks):
        from eval.analyze import progress
        runs_dir, cfg = self._runs_dir()
        cur = None
        for exp, c, me, ok, tot, need in progress(cfg, runs_dir):
            if toks and exp not in toks:
                continue
            if exp != cur:
                cur = exp
                self.out('%s - %s' % (exp, cfg['experiments'][exp].get('name', '')))
            self.out('  %-8s %-3s [%s] %d/%d ok%s' % (c, me, '#' * min(ok, need) + '.' * max(0, need - ok), ok, need,
                                                      ('  (+%d loi/dung)' % (tot - ok)) if tot > ok else ''))

    def idle_check(self):
        """Goi dinh ky khi IDLE: phat hien file STOP / mat STM32."""
        if self.state == STOP:
            return
        if os.path.exists(STOP_FILE):
            self.enter_stop('file STOP')
        elif self.link and self.telem_age() > self.telem_timeout:
            self.enter_stop('mat telemetry STM32 %.1f s' % self.telem_age())

    def close(self):
        if self.link:
            self.link.close()                       # close() = STOP truoc roi dong cong + nha khoa


def _stdin_reader(lines, ctl, busy):
    """Doc ban phim. Dang chay lenh dai (run / lift) -> dong go vao chuyen thang cho ctl.q (stop / pause / resume / status)."""
    for ln in sys.stdin:
        ln = ln.rstrip('\n')
        (ctl.q if busy.is_set() else lines).put(ln)
    lines.put(None)


def main():
    argv = sys.argv[1:]
    no_robot = '--no-robot' in argv[:1]
    if no_robot:
        argv = argv[1:]
    signal.signal(signal.SIGTERM, _sigterm)
    cfg = yaml.safe_load(open(os.path.join(HERE, 'config.yaml')))
    try:
        ctl = Controller(cfg, no_robot=no_robot, out=lambda s: print(s, flush=True))
    except RuntimeError as e:
        raise SystemExit(str(e))
    try:
        if argv:                                     # 1 lenh roi thoat
            ok = ctl.execute(argv[0] if len(argv) == 1 else ' '.join(shlex.quote(a) for a in argv))
            sys.exit(0 if ok and ctl.state == IDLE else 1)
        print('AGV Main Controller. Go "help" de xem lenh, "stop" = dung khan.', flush=True)
        print(ctl.status_text(), flush=True)
        lines, busy = queue.Queue(), threading.Event()
        threading.Thread(target=_stdin_reader, args=(lines, ctl, busy), daemon=True).start()
        prompt_shown = False
        while True:
            if not prompt_shown:
                print('agv> ', end='', flush=True)
                prompt_shown = True
            try:
                ln = lines.get(timeout=0.1)
            except queue.Empty:
                ctl.idle_check()
                continue
            except KeyboardInterrupt:
                print('\nthoat (Ctrl+C luc ranh)', flush=True)
                break
            prompt_shown = False
            if ln is None or ln.strip().lower() in ('quit', 'exit'):
                break
            if not ln.strip():
                continue
            busy.set()
            try:
                ctl.execute(ln)
            except KeyboardInterrupt:
                ctl.enter_stop('Ctrl+C')
            except Exception as e:                   # loi bat ngo: dung xe, chot STOP, chuong trinh van song
                ctl.enter_stop('loi %s: %s' % (type(e).__name__, e))
            finally:
                busy.clear()
            if ctl.stop_check() and ctl.state != STOP:   # 'stop' go dung luc lenh vua xong -> van dung
                ctl.enter_stop(ctl.last_why)
    except KeyboardInterrupt:
        ctl.enter_stop('Ctrl+C')
    except Exception as e:
        ctl.enter_stop('loi %s: %s' % (type(e).__name__, e))
        raise
    finally:
        ctl.close()


if __name__ == '__main__':
    main()
