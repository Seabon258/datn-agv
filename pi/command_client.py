#!/usr/bin/env python3
"""Nhan lenh tu dashboard (GET /api/commands/next) va thuc hien QUA CHUONG TRINH XE - xe tu quyet dinh an toan.

Chay thuong truc tren Pi (systemd user service agv-commands). Khi xe ranh: gui trang thai IDLE + suc khoe 1 Hz
(dashboard biet xe con song). Khi line_follow.py dang chay: line_follow tu gui trang thai, client nay chi chuyen lenh.

Lenh va luat tu choi (REJECTED):
  START {cargo_type 1-4, no_lift, return_home, source}  : tu choi neu dang chay nhiem vu / co file STOP chua xoa / doc QR (chua ho tro)
        source 'pickup' (mac dinh): ghe khu lay hang tu dong | 'manual': KHU THU CONG - ban do co tram WAIT_CARGO (xuong ca)
        -> xe CHAY toi quay thu cong, cho dat hang (khong nang), toi kho cho lay hang; khong co tram do / at_counter -> xe
        dung SAN o quay cho dat hang (--wait-cargo, cach cu: nang roi chay)
  CARGO_LOADED                                  : nguoi da dat hang len xe (khu thu cong) -> xe tu kiem tra quanh xe roi chay
  CARGO_UNLOADED                                : nguoi da lay hang khoi xe o kho (hang tren than xe) -> xe kiem tra roi di tiep
  TELEOP_START / TELEOP_STOP                    : bat / tat lai tay tu web (teleop_web.py); bat bi tu choi khi dang chay chuong trinh khac
  STOP                                          : tao file STOP (line_follow dung ngay)          -> luon nhan
  PAUSE / RESUME                                : gui qua hang lenh noi bo cho line_follow       -> tu choi neu khong chay
  GO_HOME                                       : tu choi neu dang chay nhiem vu khac
  LIFT_UP / LIFT_DOWN                           : CHI khi xe dung yen (khong co line_follow) - interlock
  LIFT_HOME                                     : tu choi (chua lap cong tac day -> khong ve goc an toan duoc)
  RESET_ERROR                                   : xoa file STOP                                  -> tu choi neu dang chay
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
from db import AgvDB                     # noqa: E402  (hang lenh noi bo cu: pause/resume/estop cho line_follow)
from reporter import Reporter            # noqa: E402

CFG = yaml.safe_load(open('config.yaml'))
DC = CFG.get('dashboard', {})


def running():
    out = subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True).stdout.splitlines()
    progs = ('main.py', 'line_follow.py', 'teleop_web.py', 'lift_test.py', 'lift_endurance.py', 'move.py', 'demo_moves.py', 'teleop.py')
    # cong cu da chuyen vao tools/ (2026-12-01): so ten file, khong so ca duong dan
    return any(l.startswith('python3') and any(os.path.basename(a) in progs for a in l.split()[1:3]) for l in out)


def manual_station():
    """Tram khu THU CONG (action WAIT_CARGO) trong station_map.yaml, khong co -> None."""
    try:
        d = yaml.safe_load(open('station_map.yaml')) or {}
        return next((s['name'] for s in d.get('stations') or [] if s.get('action') == 'WAIT_CARGO'), None)
    except (OSError, yaml.YAMLError, KeyError, TypeError):
        return None


class Client:
    def __init__(self):
        self.rep = Reporter.from_config(CFG)
        self.base = DC.get('url', 'http://127.0.0.1:8000').rstrip('/')
        self.token = self.rep.token
        self.db = AgvDB(CFG['database'])
        self.proc = None
        self.teleop = None

    def _req(self, path, body=None, method='GET'):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json', 'X-Ingest-Token': self.token})
        with urllib.request.urlopen(req, timeout=2.0) as r:
            return json.loads(r.read() or b'null')

    def result(self, cmd_id, ok, msg):
        try:
            self._req('/api/commands/%d/result' % cmd_id, {'status': 'ACCEPTED' if ok else 'REJECTED', 'message': msg}, 'POST')
        except (urllib.error.URLError, OSError):
            pass
        self.rep.report_event('COMMAND_ACCEPTED' if ok else 'COMMAND_REJECTED', msg, 'INFO' if ok else 'WARNING')

    def launch(self, args, what):
        if os.path.exists('STOP'):
            os.remove('STOP')
        log = open('follow.log', 'w')
        self.proc = subprocess.Popen(['python3', '-u', 'main.py', 'run'] + args, stdout=log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, start_new_session=True, cwd=HERE)
        self.db.event('mission', 'lenh tu dashboard: %s (%s)' % (what, ' '.join(args)))

    def lift(self, up):
        # main.py tu kiem tra: do cao toi da, khong ha duoi DAY, banh dung yen (tu choi thi ghi vao lift.log)
        subprocess.Popen(['python3', '-u', 'main.py', 'lift', 'up' if up else 'down'], stdout=open('lift.log', 'w'),
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, cwd=HERE)

    def handle(self, c):
        name, p, busy = c['command'], c.get('params') or {}, running()
        if name == 'STOP':
            open('STOP', 'w').close()
            self.db.push_command('estop')
            return True, 'Da gui DUNG (file STOP) - xe dung ngay'
        if name == 'TELEOP_STOP':
            if self.teleop and self.teleop.poll() is None:
                self.teleop.terminate()                 # teleop_web dung banh, nha cong roi thoat
                return True, 'Da tat lai tay'
            if subprocess.run(['pkill', '-TERM', '-f', 'teleop_web.py']).returncode == 0:   # command_client vua khoi dong lai
                return True, 'Da tat lai tay'
            return True, 'Lai tay khong chay'
        if name == 'CARGO_LOADED':
            if not busy:
                return False, 'Xe khong chay nhiem vu nao (chua START nguon thu cong)'
            self.db.push_command('cargo_ok')
            return True, 'Da bao co hang - xe kiem tra quanh xe trong roi moi chay'
        if name == 'CARGO_UNLOADED':
            if not busy:
                return False, 'Xe khong chay nhiem vu nao'
            self.db.push_command('cargo_taken')
            return True, 'Da bao lay hang xong - xe kiem tra quanh xe trong roi di tiep'
        if name in ('PAUSE', 'RESUME'):
            if not busy:
                return False, 'Xe khong chay nhiem vu nao'
            self.db.push_command(name.lower())
            return True, 'Da chuyen lenh %s cho chuong trinh xe' % name
        if name == 'RESET_ERROR':
            if busy:
                return False, 'Dang chay - dung truoc khi xoa loi'
            if os.path.exists('STOP'):
                os.remove('STOP')
            return True, 'Da xoa trang thai DUNG'
        if busy:
            return False, 'Xe dang ban (dang chay chuong trinh khac)'
        if os.path.exists('STOP'):
            return False, 'Con file STOP (vua dung khan) - bam RESET_ERROR truoc'
        if name == 'START':
            if p.get('read_qr') and not p.get('cargo_type'):
                return False, 'Xe chua co camera doc QR - chon loai hang 1-4'
            ct = int(p.get('cargo_type', 0))
            if ct not in (1, 2, 3, 4):
                return False, 'Loai hang phai 1-4'
            args = ['--cargo', str(ct), '--max-s', str(int(p.get('max_s', 600)))]
            manual = p.get('source') == 'manual'
            via = manual and not p.get('at_counter') and manual_station() is not None
            if via:
                args.append('--via-manual')            # chay toi quay thu cong, cho dat hang len than xe (khong nang)
            elif manual:
                args.append('--wait-cargo')            # xe dung san o quay: khong ghe PICKUP, cho nguoi bam "Da dat hang xong"
            if p.get('no_lift'):
                args.append('--no-lift')
            if p.get('return_home'):
                args.append('--return-home')
            self.launch(args, 'START loai %d%s' % (ct, ' (khu thu cong)' if manual else ''))
            if via:
                return True, 'Khu thu cong: xe CHAY toi quay %s, cho dat hang (loai %d) roi bam "Da dat hang xong"' % (manual_station(), ct)
            return True, ('Khu thu cong: xe CHO dat hang (loai %d) - dat xong bam "Da dat hang xong"' % ct) if manual \
                else 'Bat dau nhiem vu loai %d' % ct
        if name == 'TELEOP_START':
            self.teleop = subprocess.Popen(['python3', '-u', 'teleop_web.py'], stdout=open('teleop.log', 'w'), stderr=subprocess.STDOUT,
                                           stdin=subprocess.DEVNULL, start_new_session=True, cwd=HERE)
            time.sleep(1.5)
            if self.teleop.poll() is not None:
                tail = open('teleop.log').read().strip().splitlines()[-1:] or ['?']
                return False, 'Khong bat duoc lai tay: %s' % tail[0][:150]
            self.db.event('mission', 'lenh tu dashboard: BAT LAI TAY')
            return True, 'Da bat lai tay - giu phim de chay, nha phim xe dung'
        if name == 'GO_HOME':
            self.launch(['--dest', 'HOME', '--no-pickup', '--max-s', '300'], 'GO_HOME')
            return True, 'Dang ve HOME'
        if name in ('LIFT_UP', 'LIFT_DOWN'):
            self.lift(name == 'LIFT_UP')
            return True, '%s (%s)' % (name, 'theo thoi gian up_s' if CFG.get('lift', {}).get('up_s') else 'theo up_mm')
        if name == 'LIFT_HOME':
            return False, 'Chua lap cong tac day - khong ve goc an toan duoc'
        return False, 'Lenh khong ho tro: %s' % name

    def run(self):
        print('command_client: %s (token %s)' % (self.base, 'CO' if self.token else 'KHONG CO - xem dashboard.token_file'), flush=True)
        last_hb = 0.0
        while True:
            try:
                c = self._req('/api/commands/next')
                if c and c.get('command'):
                    ok, msg = self.handle(c)
                    print('%s %s -> %s: %s' % (time.strftime('%H:%M:%S'), c['command'], 'NHAN' if ok else 'TU CHOI', msg), flush=True)
                    self.result(c['id'], ok, msg)
                    continue
            except (urllib.error.URLError, OSError, ValueError):
                time.sleep(2.0)                     # backend tat: cho, khong anh huong xe
            if time.time() - last_hb > 1.0 and not running():
                last_hb = time.time()
                self.rep.report_status(state='IDLE', estop=os.path.exists('STOP'), version='command_client')
            time.sleep(0.3)


if __name__ == '__main__':
    try:
        Client().run()
    except KeyboardInterrupt:
        pass
