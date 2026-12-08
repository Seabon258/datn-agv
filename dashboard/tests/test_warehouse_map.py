"""So do kho (/api/map): doc, kiem tra bang bo kiem tra cua xe, luu co sao luu, tu choi khi khong an toan."""
import copy
import time

import yaml

from app import warehouse_map
from tests.conftest import H, login


def _get(c):
    r = c.get('/api/map')
    assert r.status_code == 200, r.text
    return r.json()


def test_map_requires_login(client):
    client.post('/api/logout')
    assert client.get('/api/map').status_code == 401


def test_read_current_map_is_valid(client):
    login(client)
    j = _get(client)
    assert j['problems'] == []
    assert j['checker'] == 'route_map.py'
    assert any(s['name'] == 'PICKUP' for s in j['map']['stations'])
    assert 35 not in j['free_ids']['junction'] and 37 in j['free_ids']['junction']
    assert j['can_edit'] is False                     # operator


def test_operator_cannot_save(client):
    login(client)
    j = _get(client)
    r = client.put('/api/map', json={'map': j['map'], 'base_mtime': j['mtime']})
    assert r.status_code == 403


def test_check_catches_errors_like_the_car(client):
    login(client)
    m = copy.deepcopy(_get(client)['map'])
    m['junctions'][0]['routes']['KHO_X'] = 'left'          # tram khong ton tai
    m['stations'].append({'id': 1, 'name': 'TRUNG', 'action': 'LIFT_DOWN'})   # ID trung
    j = client.post('/api/map/check', json={'map': m}).json()
    assert any('trung' in p for p in j['problems'])
    m['stations'].pop()
    j = client.post('/api/map/check', json={'map': m}).json()
    assert any('KHO_X' in p for p in j['problems'])


def test_admin_save_new_junction_and_backup(client):
    login(client, 'ad1')
    j = _get(client)
    assert j['can_edit'] is True
    m = copy.deepcopy(j['map'])
    m['junctions'].append({'id': 37, 'name': 'J3', 'routes': {'PICKUP': 'right', 'ZONE_A': 'left', 'HOME': 'straight'}})
    r = client.put('/api/map', json={'map': m, 'base_mtime': j['mtime']})
    assert r.status_code == 200, r.text
    assert r.json()['backup'].startswith('station_map.yaml.bak_web_')
    text = warehouse_map.map_path().read_text(encoding='utf-8')
    d = yaml.safe_load(text)
    j3 = [x for x in d['junctions'] if x['id'] == 37][0]
    assert j3['routes'] == {'PICKUP': 'right', 'ZONE_A': 'left', 'HOME': 'straight'}
    assert d['speed'] == j['map']['speed'] and d['rules'] == j['map']['rules']    # phan khong sua giu nguyen
    assert d['cargo_routing'] == {1: 'ZONE_A', 2: 'ZONE_B', 3: 'ZONE_C', 4: 'ZONE_D'}
    # xe van doc duoc bang ma vua ghi
    warehouse_map._route_map_cls()(str(warehouse_map.map_path()))
    names = [b['name'] for b in client.get('/api/map/backups').json()]
    assert r.json()['backup'] in names
    old = client.get('/api/map/backups/' + names[0]).json()['map']
    assert all(x['id'] != 37 for x in old['junctions'])


def test_save_rejects_invalid_and_stale(client):
    login(client, 'ad1')
    j = _get(client)
    bad = copy.deepcopy(j['map'])
    bad['cargo_routing'][5] = 'KHONG_CO'
    r = client.put('/api/map', json={'map': bad, 'base_mtime': j['mtime']})
    assert r.status_code == 422 and r.json()['detail']['problems']
    r = client.put('/api/map', json={'map': j['map'], 'base_mtime': j['mtime'] - 100})
    assert r.status_code == 409


def test_save_refused_while_robot_running(client):
    login(client, 'ad1')
    j = _get(client)
    r = client.post('/api/ingest', headers=H, json={'type': 'status', 'ts': time.time(),
                                                    'data': {'state': 'FOLLOW', 'trip_id': 999}})
    assert r.status_code == 200, r.text
    try:
        assert _get(client)['robot_busy'] is True
        r = client.put('/api/map', json={'map': j['map'], 'base_mtime': j['mtime']})
        assert r.status_code == 409 and 'dang chay' in r.json()['detail']
    finally:
        client.post('/api/ingest', headers=H, json={'type': 'status', 'ts': time.time(),
                                                    'data': {'state': 'IDLE', 'trip_id': None}})


def test_backup_name_is_checked(client):
    login(client, 'ad1')
    assert client.get('/api/map/backups/..%2Fconfig.yaml').status_code in (400, 404)
    assert client.get('/api/map/backups/config.yaml').status_code == 400
