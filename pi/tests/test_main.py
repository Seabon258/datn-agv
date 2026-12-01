"""Test Main Controller (main.py) + LiftController (lift.py) voi STM32 gia - khong can xe."""
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lift as L      # noqa: E402
import main as M      # noqa: E402


class FakeLink:
    """STM32 gia: telemetry 50 Hz, stepper chay that theo thoi gian, STOP dung ca lift."""

    def __init__(self):
        self.telem = {'lift_pos': 0, 'lift_busy': False, 'speed': [0, 0, 0, 0], 'enc': [0, 0, 0, 0]}
        self.telem_time = time.monotonic()
        self.alive, self.stops, self.moves = True, 0, []
        self._target, self._sps, self._run = None, 0, True
        self._lk = threading.Lock()
        self._th = threading.Thread(target=self._loop, daemon=True)
        self._th.start()

    def _loop(self):
        last = time.monotonic()
        while self._run:
            time.sleep(0.01)
            now = time.monotonic()
            with self._lk:
                tg = self._target
                if tg is not None:
                    p = self.telem['lift_pos']
                    step = max(1, int(self._sps * (now - last)))
                    p = min(tg, p + step) if tg > p else max(tg, p - step)
                    self.telem = dict(self.telem, lift_pos=p, lift_busy=p != tg)
                    if p == tg:
                        self._target = None
            last = now
            if self.alive:
                self.telem_time = now

    def lift_move(self, steps, sps):
        self.moves.append(steps)
        with self._lk:
            self._target, self._sps = self.telem['lift_pos'] + steps, sps
            self.telem = dict(self.telem, lift_busy=True)

    def stop(self):
        self.stops += 1
        with self._lk:
            self._target = None
            self.telem = dict(self.telem, lift_busy=False)

    def drive(self, *a, **k):
        pass

    def close(self):
        self._run = False


class FakeDB:
    def __init__(self):
        self.events, self.cmds = [], []

    def event(self, kind, detail='', trip_id=None):
        self.events.append((kind, detail))

    def set_status(self, **k):
        pass

    def push_command(self, c):
        self.cmds.append(c)

    def log_lift(self, *a, **k):
        pass


CFG = {'database': ':memory:', 'serial_port': None, 'main': {'telem_timeout_s': 0.5},
       'lift': {'dir_sign': -1, 'up_s': 0.5, 'speed_sps': 4000, 'steps_per_mm': 800}}     # 2000 buoc / lan, 0.5 s


@pytest.fixture
def ctl(tmp_path, monkeypatch):
    monkeypatch.setattr(M, 'STOP_FILE', str(tmp_path / 'STOP'))
    monkeypatch.setattr(L, 'STATE_FILE', str(tmp_path / 'lift_state.json'))
    link = FakeLink()
    out = []
    c = M.Controller(CFG, link=link, db=FakeDB(), out=out.append)
    c.lift.state_file = str(tmp_path / 'lift_state.json')
    c.outlog = out
    yield c
    link.close()


def test_start_idle_and_lift_unknown_refused(ctl):
    assert ctl.state == M.IDLE
    assert not ctl.lift.known
    assert ctl.execute('lift up') is False            # chua 'lift zero' -> khong biet do cao -> tu choi
    assert ctl.link.moves == []


def test_lift_up_down_cycle(ctl):
    assert ctl.execute('lift zero')
    assert ctl.execute('lift up')
    assert ctl.state == M.IDLE and ctl.lift.height == 2000
    assert ctl.link.moves == [-2000]                  # dir_sign -1: lenh am = LEN
    assert ctl.execute('lift down')                   # mac dinh: ve DAY
    assert ctl.lift.height == 0 and ctl.link.moves[-1] == 2000


def test_lift_limits(ctl):
    ctl.execute('lift zero')
    assert ctl.execute('lift down') is False          # da o DAY
    assert ctl.execute('lift up 0.6s') is False       # 2400 > toi da 2000
    assert ctl.execute('lift up 1000')
    assert ctl.execute('lift down 1500') is False     # xuong duoi DAY
    assert ctl.link.moves == [-1000]


def test_lift_refused_while_wheels_moving(ctl):
    ctl.execute('lift zero')
    ctl.link.telem = dict(ctl.link.telem, speed=[500, 500, 500, 500])
    assert ctl.execute('lift up') is False
    assert ctl.link.moves == [] and ctl.state == M.IDLE


def test_height_persisted(ctl, tmp_path):
    ctl.execute('lift zero')
    ctl.execute('lift up 800')
    c2 = L.LiftController(ctl.link, CFG['lift'], state_file=str(tmp_path / 'lift_state.json'))
    assert c2.known and c2.height == 800


def test_stop_during_lift_latches(ctl):
    ctl.execute('lift zero')
    threading.Timer(0.15, lambda: ctl.q.put('stop')).start()
    assert ctl.execute('lift up') is False
    assert ctl.state == M.STOP and os.path.exists(M.STOP_FILE)
    assert 0 < ctl.lift.height < 2000                 # dung giua chung, do cao lay theo so buoc that
    assert ctl.execute('lift up') is False            # STOP chot: phai reset
    assert ctl.execute('reset') and ctl.state == M.IDLE and not os.path.exists(M.STOP_FILE)
    assert ctl.execute('lift down')
    assert ctl.lift.height == 0


def test_stop_file_and_telemetry_loss(ctl):
    open(M.STOP_FILE, 'w').close()
    ctl.idle_check()
    assert ctl.state == M.STOP
    os.remove(M.STOP_FILE)
    ctl.execute('reset')
    ctl.link.alive = False
    time.sleep(0.7)
    ctl.idle_check()
    assert ctl.state == M.STOP and 'telemetry' in ctl.stop_reason
    assert ctl.execute('reset') is False              # STM32 van mat -> khong reset


def test_sequence_stops_on_error(ctl):
    ctl.execute('lift zero')
    assert ctl.execute('lift up; lift up; lift down') is False     # lenh 2 vuot gioi han -> dung chuoi, khong ha
    assert ctl.lift.height == 2000 and len(ctl.link.moves) == 1


def test_run_maps_trip_result(ctl, monkeypatch):
    import line_follow
    seen = []

    def fake_trip(argv, link=None, stop_check=None, on_state=None):
        seen.append(argv)
        on_state('FOLLOW_LINE', None)
        on_state('NANG_HA', 'LIFT_UP')
        assert ctl.state == M.LIFTING
        link.lift_move(-2000, 4000)                    # line_follow nang tai tram
        time.sleep(0.7)
        return ('MISSION_DONE', 'ok')
    monkeypatch.setattr(line_follow, 'main', fake_trip)
    ctl.execute('lift zero')
    assert ctl.execute('run ZONE_C --return-home')
    assert seen[0][:2] == ['--dest', 'ZONE_C'] and ctl.state == M.IDLE
    assert ctl.lift.height == 2000                    # do cao cap nhat theo lift_pos sau chuyen
    ctl.lift.height = 0                               # (chuyen moi bi tu choi neu cang chua ve day)

    monkeypatch.setattr(line_follow, 'main', lambda *a, **k: ('LINE_LOST', 'failed'))
    assert ctl.execute('run ZONE_A') is False and ctl.state == M.IDLE
    monkeypatch.setattr(line_follow, 'main', lambda *a, **k: ('ESTOP', 'aborted'))
    assert ctl.execute('run ZONE_A') is False and ctl.state == M.STOP


def test_run_exception_is_caught_by_caller(ctl, monkeypatch):
    import line_follow

    def boom(*a, **k):
        raise SystemExit('Khong mo duoc camera')
    monkeypatch.setattr(line_follow, 'main', boom)
    assert ctl.execute('run ZONE_A') is False
    assert ctl.state == M.IDLE and ctl.link.stops >= 1


def test_exp_command_builds_run_args(ctl, monkeypatch):
    import line_follow
    seen = []
    monkeypatch.setattr(line_follow, 'main', lambda argv, **k: (seen.append(argv), ('ARRIVED', 'ok'))[1])
    assert ctl.execute('exp TN3 S1 M2 lux=520 load_kg=0 --dest ZONE_C')
    assert seen[0] == ['--exp', 'TN3', '--cond', 'S1', '--method', 'M2', '--measure', 'lux=520',
                       '--measure', 'load_kg=0', '--dest', 'ZONE_C']
    assert ctl.execute('exp TN3 S1') is False             # thieu phuong phap


class MoveLink(FakeLink):
    """STM32 gia co banh: drive(vx, vy, wz) -> encoder + heading chay theo thoi gian (mecanum)."""

    def __init__(self):
        super().__init__()
        self.telem = dict(self.telem, heading_deg=0.0)
        self.cmd, self.cmd_t = (0, 0, 0), 0.0
        threading.Thread(target=self._wheels, daemon=True).start()

    def drive(self, vx, vy, wz, hold=True):
        self.cmd, self.cmd_t = (vx, vy, wz), time.monotonic()

    def _wheels(self):
        last = time.monotonic()
        while self._run:
            time.sleep(0.01)
            now = time.monotonic()
            dt, last = now - last, now
            vx, vy, wz = self.cmd if now - self.cmd_t < 0.25 else (0, 0, 0)
            fl, rl, rr, fr = vx - vy - wz, vx + vy - wz, vx - vy + wz, vx + vy + wz
            e = self.telem['enc']
            h = (self.telem['heading_deg'] + wz * dt * 0.02 + 180) % 360 - 180      # ~16 do/s o wz 800
            self.telem = dict(self.telem, enc=[e[0] + rr * dt, e[1] + rl * dt, e[2] + fr * dt, e[3] + fl * dt], heading_deg=h)


@pytest.fixture
def mctl(tmp_path, monkeypatch):
    monkeypatch.setattr(M, 'STOP_FILE', str(tmp_path / 'STOP'))
    monkeypatch.setattr(L, 'STATE_FILE', str(tmp_path / 'lift_state.json'))
    link = MoveLink()
    out = []
    c = M.Controller(dict(CFG, geometry={'wheel_diam_mm': 80, 'enc_cpr': 3960}), link=link, db=FakeDB(), out=out.append)
    c.outlog = out
    yield c
    link.close()


def test_shortcut_moves(mctl):
    assert mctl.execute('lui 3 1500')
    assert any('lui 3: xong' in x for x in mctl.outlog) and mctl.state == M.IDLE
    assert mctl.execute('xoay -20 1600')
    assert any('xoay -20: xong' in x for x in mctl.outlog)
    assert mctl.execute('tien') is False                 # thieu so cm


def test_shortcut_pickup_and_manual_map_to_run(ctl, monkeypatch):
    import line_follow
    seen = []
    monkeypatch.setattr(line_follow, 'main', lambda argv, **k: (seen.append(argv), ('MISSION_DONE', 'ok'))[1])
    assert ctl.execute('pickup')
    assert ctl.execute('thucong 2 --no-lift --khong-ve')
    assert seen[0] == ['--cargo', '1', '--return-home']
    assert seen[1] == ['--cargo', '2', '--wait-cargo', '--no-lift']


def test_ok_during_trip_pushes_cargo_ok(ctl):
    ctl.state = M.FOLLOW_LINE
    ctl.q.put('ok')
    assert ctl.stop_check() is None and ctl.db.cmds == ['cargo_ok']


def test_run_refused_when_lift_raised(ctl, monkeypatch):
    import line_follow
    monkeypatch.setattr(line_follow, 'main', lambda *a, **k: ('MISSION_DONE', 'ok'))
    ctl.execute('lift zero')
    ctl.lift.height = 6400
    assert ctl.execute('pickup') is False and any('ha ve DAY' in x for x in ctl.outlog)
    assert ctl.execute('pickup --no-lift')            # thu lo trinh khong nang van cho chay
