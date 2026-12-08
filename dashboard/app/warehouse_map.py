"""So do kho = bang ma ArUco (station_map.yaml cua xe) chinh sua tu dashboard.

Moi kho bo tri khac nhau -> nguoi quan ly tu khai bao tren web:
  - tram (HOME / lay hang / giao hang theo loai hang), ma bao truoc tram (= ID tram + 10)
  - nga ba / nga tu (ID 35-39): toi tram dich nao thi re TRAI / di THANG / re PHAI
  - ma re co dinh (30-34); ma toc do / luat khu vuc duoc GIU NGUYEN (chi hien thi)

An toan:
  - Kiem tra bang CHINH bo kiem tra cua xe (pi/route_map.py, file dat canh station_map.yaml) -> web khong
    luu duoc bang ma ma xe se tu choi chay.
  - Chi admin duoc luu; tu choi luu khi xe dang chay chuyen (xe doc bang ma luc BAT DAU moi chuyen).
  - Truoc khi ghi: sao luu station_map.yaml.bak_web_<thoi gian>; ghi nguyen tu (file tam + os.replace).
  - base_mtime: file bi sua tay tren Pi sau khi trang web mo -> tu choi (409), khong ghi de.
"""
import copy
import importlib.util
import os
import tempfile
import time
from pathlib import Path

import yaml

from .config import settings

KIND_RANGES = {'station': (0, 9), 'pre_station': (10, 19), 'speed': (20, 29), 'turn': (30, 34),
               'junction': (35, 39), 'rule': (40, 49)}
SECTIONS = ('stations', 'pre_station', 'speed', 'turns', 'junctions', 'rules')
BACKUP_PREFIX = '.bak_web_'
MAX_BACKUPS = 20

HEADER = """# =============================================================================
# BANG MA ARUCO CHO TUYEN AGV (schema_version 2) - GHI TU DASHBOARD (trang "So do kho")
# Lan luu: {when} boi {user}. Ban truoc: {backup}
# Dictionary DICT_4X4_50 (ID 0-49), moi ID chi dan o MOT vi tri tren tuyen.
#   0-9 tram | 10-19 bao truoc tram (= ID tram + 10) | 20-29 toc do | 30-34 re | 35-39 nga re | 40-49 luat
# Xe doc file nay luc BAT DAU moi chuyen. Sua tay van duoc (dashboard kiem tra lai truoc khi ghi de).
# =============================================================================
"""


class MapError(Exception):
    def __init__(self, status, msg, problems=None):
        super().__init__(msg)
        self.status = status
        self.msg = msg
        self.problems = problems or []


def map_path() -> Path:
    return Path(settings.station_map)


def _route_map_cls():
    """RouteMap cua xe (pi/route_map.py canh station_map.yaml). Khong co -> None (chi kiem tra co ban)."""
    p = map_path().parent / 'route_map.py'
    if not p.exists():
        return None
    spec = importlib.util.spec_from_file_location('_agv_route_map', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.RouteMap


def load():
    p = map_path()
    if not p.exists():
        raise MapError(404, 'Khong thay bang ma %s' % p)
    text = p.read_text(encoding='utf-8')
    d = yaml.safe_load(text) or {}
    return d, text, p.stat().st_mtime


def _id_list(d):
    out = []
    for sec in SECTIONS:
        for e in d.get(sec) or []:
            if isinstance(e, dict) and 'id' in e:
                out.append((sec, e))
    return out


def basic_problems(d):
    """Loi co ban (dung khi khong co route_map.py) + loi dinh dang ma bo kiem tra cua xe co the bo sot."""
    probs = []
    if d.get('schema_version') != 2:
        probs.append('schema_version phai la 2')
    seen = {}
    for sec, e in _id_list(d):
        try:
            i = int(e['id'])
        except (TypeError, ValueError):
            probs.append('%s: ID "%s" khong phai so' % (sec, e.get('id')))
            continue
        if i in seen:
            probs.append('ID %d bi trung (%s va %s)' % (i, seen[i], sec))
        seen[i] = sec
    names = [s.get('name') for s in d.get('stations') or []]
    for n in names:
        if not n or not str(n).strip():
            probs.append('co tram chua dat ten')
        elif names.count(n) > 1:
            probs.append('ten tram "%s" bi trung' % n)
    for j in d.get('junctions') or []:
        if not str(j.get('name') or '').strip():
            probs.append('nga re %s chua dat ten' % j.get('id'))
    return sorted(set(probs))


def warnings(d):
    """Khong sai nhung nen xem lai (xe van chay duoc)."""
    w = []
    st = {int(s['id']): s for s in d.get('stations') or [] if 'id' in s}
    names = {s.get('name') for s in st.values()}
    pre = {int(p['station_id']) for p in d.get('pre_station') or [] if 'station_id' in p}
    for i, s in st.items():
        if i not in pre:
            w.append('Tram %s (ID %d) chua co ma bao truoc (ID %d): xe chi giam toc khi thay chinh ma tram' % (s.get('name'), i, i + 10))
    if 'PICKUP' not in names:
        w.append('Chua co tram ten PICKUP: nhiem vu theo loai hang se khong ghe lay hang')
    if 'HOME' not in names:
        w.append('Chua co tram ten HOME: lenh --return-home se khong ve duoc')
    dests = {n for n in names if n}
    for j in d.get('junctions') or []:
        routes = j.get('routes') or {}
        if 'default' not in routes:
            miss = sorted(dests - set(routes))
            if miss:
                w.append('Nga re %s (ID %s): chua chon huong cho %s -> xe se DI THANG' % (j.get('name'), j.get('id'), ', '.join(miss)))
    routing = d.get('cargo_routing') or {}
    for s in st.values():
        if s.get('action') == 'LIFT_DOWN' and s.get('name') not in routing.values():
            w.append('Khu giao %s chua gan loai hang nao (cargo_routing)' % s.get('name'))
    return w


def check(d):
    """-> (problems, warnings, checker). problems rong = xe se chap nhan bang ma nay."""
    probs = basic_problems(d)
    checker = 'basic'
    cls = _route_map_cls()
    if cls is not None and not probs:
        checker = 'route_map.py'
        fd, tmp = tempfile.mkstemp(suffix='.yaml')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                yaml.safe_dump(d, f, allow_unicode=True, sort_keys=False)
            cls(tmp)
        except ValueError as ex:
            lines = [ln.strip().lstrip('- ').strip() for ln in str(ex).splitlines()[1:]]
            probs = [ln for ln in lines if ln] or [str(ex)]
        except Exception as ex:                                  # loi bat ngo trong bo kiem tra: KHONG cho luu
            probs = ['Bo kiem tra cua xe bao loi: %s' % ex]
        finally:
            os.unlink(tmp)
    return probs, (warnings(d) if not probs else []), checker


def _flow(e):
    return yaml.safe_dump(e, allow_unicode=True, sort_keys=False, default_flow_style=True, width=10000).strip()


def dump(d):
    """YAML de doc: moi muc 1 dong (nhu file goc), nga re viet nhieu dong."""
    out = []
    order = ['schema_version', 'dictionary', 'stations', 'pre_station', 'speed', 'turns', 'junctions', 'rules',
             'cargo_routing', 'placement']
    keys = order + [k for k in d if k not in order]
    for k in keys:
        if k not in d:
            continue
        v = d[k]
        if k in SECTIONS and k != 'junctions':
            out.append('%s:' % k)
            out.extend('  - %s' % _flow(e) for e in (v or []))
            if not v:
                out[-1] = '%s: []' % k
        elif k == 'junctions':
            if not v:
                out.append('junctions: []')
                continue
            out.append('junctions:')
            for j in v:
                lines = yaml.safe_dump([j], allow_unicode=True, sort_keys=False, default_flow_style=None,
                                       width=10000).rstrip().splitlines()
                out.extend('  ' + ln for ln in lines)
        else:
            out.append(yaml.safe_dump({k: v}, allow_unicode=True, sort_keys=False, default_flow_style=False,
                                      width=10000).rstrip())
        out.append('')
    return '\n'.join(out)


def robot_busy(status):
    """Xe dang chay chuyen (online + co trip_id) -> khong cho luu."""
    data = (status or {}).get('data') or {}
    return bool(status and status.get('online') and data.get('trip_id') is not None)


def _clean(d):
    d = copy.deepcopy(d)
    for sec in SECTIONS:
        if d.get(sec) is None:
            continue
        clean = []
        for e in d[sec]:
            e = {k: v for k, v in e.items() if v is not None and v != ''}
            if 'id' in e:
                try:
                    e['id'] = int(e['id'])
                except (TypeError, ValueError):
                    pass
            clean.append(e)
        d[sec] = sorted(clean, key=lambda e: e.get('id', 99) if isinstance(e.get('id'), int) else 99)
    for j in d.get('junctions') or []:
        for key in ('routes', 'routes_reverse'):
            r = {k: v for k, v in (j.get(key) or {}).items() if v}
            if r:
                j[key] = r
            else:
                j.pop(key, None)
    if d.get('cargo_routing') is not None:
        d['cargo_routing'] = {int(k): v for k, v in d['cargo_routing'].items() if v}
    return d


def save(d, user, base_mtime, status):
    d = _clean(d)
    p = map_path()
    if robot_busy(status):
        raise MapError(409, 'Xe dang chay chuyen - luu sau khi xe xong chuyen (xe doc bang ma luc bat dau chuyen)')
    if p.exists() and base_mtime is not None and abs(p.stat().st_mtime - float(base_mtime)) > 1e-3:
        raise MapError(409, 'Bang ma tren xe vua bi sua o noi khac - tai lai trang roi sua lai')
    probs, warns, checker = check(d)
    if probs:
        raise MapError(422, 'Bang ma co loi, chua luu', probs)
    ts = time.strftime('%Y%m%d_%H%M%S')
    backup = None
    if p.exists():
        backup = p.with_name(p.name + BACKUP_PREFIX + ts)
        backup.write_bytes(p.read_bytes())
        _prune_backups(p)
    text = HEADER.format(when=time.strftime('%Y-%m-%d %H:%M:%S'), user=user,
                         backup=backup.name if backup else '(khong co)') + dump(d)
    yaml.safe_load(text)                                          # tu kiem: YAML ghi ra doc lai duoc
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix='.station_map.', suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(text)
    os.replace(tmp, p)
    return {'ok': True, 'backup': backup.name if backup else None, 'warnings': warns, 'checker': checker,
            'mtime': p.stat().st_mtime}


def backups():
    p = map_path()
    out = []
    for b in sorted(p.parent.glob(p.name + BACKUP_PREFIX + '*'), reverse=True):
        out.append({'name': b.name, 'mtime': b.stat().st_mtime, 'size': b.stat().st_size})
    return out


def _prune_backups(p):
    bs = sorted(p.parent.glob(p.name + BACKUP_PREFIX + '*'))
    for b in bs[:-MAX_BACKUPS]:
        b.unlink()


def read_backup(name):
    p = map_path()
    if '/' in name or not name.startswith(p.name + BACKUP_PREFIX):
        raise MapError(400, 'Ten ban sao luu khong hop le')
    b = p.parent / name
    if not b.exists():
        raise MapError(404, 'Khong thay ban sao luu %s' % name)
    return yaml.safe_load(b.read_text(encoding='utf-8')) or {}


def free_ids(d):
    used = {int(e['id']) for _, e in _id_list(d) if str(e.get('id')).lstrip('-').isdigit()}
    return {k: [i for i in range(a, b + 1) if i not in used] for k, (a, b) in KIND_RANGES.items()}
