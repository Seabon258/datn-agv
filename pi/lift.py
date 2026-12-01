#!/usr/bin/env python3
"""Dieu khien NANG / HA (TMC2209 + vit me) cho Main Controller (main.py). Logic giong lift_test.py da chay that.

- Nang / ha theo SO BUOC tuong doi (chua co cong tac day -> chua homing). Chieu that: lift.dir_sign trong config.yaml.
- Do cao hien tai (buoc, 0 = DAY) luu o lift_state.json de lan chay sau con biet. Day dat bang tay -> 'lift zero'.
- Gioi han: khong nang qua max_height_steps, khong ha xuong duoi 0 (khong co cong tac -> dam day / tuot vit me).
- Interlock: chi chay khi 4 banh dung yen. Dung giua chung: stop_check() tra ly do -> gui STOP (firmware dung ca lift).
"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, 'lift_state.json')
WHEEL_STILL_CPS = 80          # |toc do banh| < nguong nay (xung/s) = xe dung yen (giong nguong do tre dung trong line_follow)


class LiftError(Exception):
    pass


class LiftController:
    def __init__(self, link, lift_cfg, db=None, state_file=STATE_FILE):
        self.link, self.cfg, self.db, self.state_file = link, lift_cfg, db, state_file
        self.dir_sign = int(lift_cfg.get('dir_sign', 1))
        self.sps = int(lift_cfg.get('speed_sps', 800))
        self.height = 0                     # buoc tinh tu DAY (+ = len)
        self.known = False                  # False = chua biet do cao that (chua co lift_state.json)
        try:
            st = json.load(open(state_file))
            self.height, self.known = int(st.get('height_steps', 0)), True
        except (OSError, ValueError):
            pass

    # ----- thong so -----
    def standard_steps(self):
        """So buoc 1 lan nang hang chuan: up_s * speed_sps (dang dung) hoac up_mm * steps_per_mm."""
        c = self.cfg
        if c.get('up_s'):
            return int(round(c['up_s'] * self.sps))
        if c.get('up_mm'):
            return int(round(c['up_mm'] * c.get('steps_per_mm', 800)))
        raise LiftError('lift.up_s / up_mm trong config.yaml chua dat')

    def max_height(self):
        return int(self.cfg.get('max_height_steps') or self.standard_steps())

    def parse_amount(self, txt):
        """'5s' = 5 giay o speed_sps, '4000' = 4000 buoc, None = mac dinh."""
        if txt is None:
            return None
        txt = str(txt).strip().lower()
        if txt.endswith('s'):
            return int(round(float(txt[:-1]) * self.sps))
        return int(txt)

    # ----- trang thai -----
    def save(self):
        tmp = self.state_file + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'height_steps': self.height, 'ts': time.time()}, f)
        os.replace(tmp, self.state_file)
        self.known = True

    def set_zero(self):
        """Nguoi van hanh xac nhan cang dang o DAY."""
        self.height = 0
        self.save()

    def add_moved(self, steps_up):
        """Cap nhat do cao sau khi line_follow tu nang/ha tai tram."""
        if steps_up:
            self.height += int(steps_up)
            self.save()

    # ----- chay -----
    def check(self, up, n):
        if not up and n == 0 and self.height == 0 and self.known:
            raise LiftError('cang da o DAY')
        if n is None or n <= 0:
            raise LiftError('so buoc phai > 0')
        if not self.known:
            raise LiftError('chua biet do cao cang (chua co lift_state.json) - ha cang xuong DAY bang tay roi go "lift zero"')
        if up and self.height + n > self.max_height():
            raise LiftError('nang them %d buoc se vuot gioi han %d buoc (dang o %d) - chua co cong tac tren'
                            % (n, self.max_height(), self.height))
        if not up and n > self.height:
            raise LiftError('ha %d buoc se xuong duoi DAY (dang o %d buoc) - chua co cong tac day' % (n, self.height))

    def wheels_still(self):
        t = self.link.telem or {}
        sp = t.get('speed') or [0, 0, 0, 0]
        return max(abs(x) for x in sp) < WHEEL_STILL_CPS

    def move(self, up, n=None, stop_check=None, note=''):
        """Nang (up=True) / ha n buoc. n=None: nang = 1 lan chuan, ha = ve DAY. Chan cho toi khi xong.
        Tra ve dict(ok, moved, reason). Loi tham so / interlock -> LiftError (chua chay gi)."""
        link = self.link
        if n is None:
            n = self.standard_steps() if up else self.height
        self.check(up, n)
        if not link.telem:
            raise LiftError('khong co telemetry STM32')
        if not self.wheels_still():
            raise LiftError('xe dang chay - chi nang/ha khi 4 banh dung yen')
        if link.telem.get('lift_busy'):
            raise LiftError('lift dang chay lenh khac')
        link.stop()                         # xoa lenh banh dang lap (tranh STOP tu dong cua Stm32Link giua luc nang)
        time.sleep(0.1)
        p0 = link.telem['lift_pos']
        t0 = time.monotonic()
        link.lift_move((n if up else -n) * self.dir_sign, self.sps)
        limit = n / float(self.sps) * 1.5 + 3
        seen_busy, reason = False, None
        try:
            while time.monotonic() - t0 < limit:
                time.sleep(0.05)
                t = link.telem
                seen_busy = seen_busy or bool(t.get('lift_busy'))
                why = stop_check() if stop_check else None
                if why:
                    reason = why
                    break
                arrived = (t['lift_pos'] - p0) * self.dir_sign == (n if up else -n)
                if not t.get('lift_busy') and (seen_busy or arrived or time.monotonic() - t0 > 1.0):
                    break                   # arrived: quang ngan xong truoc lan doc telemetry dau (khong kip thay BUSY)
            else:
                reason = 'qua %.0f s chua xong' % limit
        finally:
            if reason or link.telem.get('lift_busy'):
                link.stop()                 # firmware STOP = dung ca stepper
            time.sleep(0.3)
            moved = (link.telem['lift_pos'] - p0) * self.dir_sign      # + = da di LEN
            self.add_moved(moved)
        if not seen_busy and not reason and moved == 0:
            reason = 'firmware khong bao lift chay (nguon 12 V? cham cong tac?)'
        ok = reason is None and abs(moved) == n
        if reason is None and not ok:
            reason = 'chay %d / %d buoc' % (abs(moved), n)
        if self.db:
            try:
                self.db.log_lift('UP' if up else 'DOWN', steps=abs(moved), sps=self.sps, duration_s=round(time.monotonic() - t0, 2),
                                 ok=ok, pos_after=link.telem['lift_pos'], note=('main.py %s %s' % (note, reason or '')).strip())
            except Exception:
                pass
        return {'ok': ok, 'moved': moved, 'reason': reason, 'height': self.height}
