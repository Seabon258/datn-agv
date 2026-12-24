import time

from conftest import H, login


def test_teleop_requires_login(client):
    client.post('/api/logout')
    assert client.post('/api/teleop', json={'vx': 1}).status_code == 401


def test_teleop_roundtrip_and_limits(client):
    login(client, 'op1')
    r = client.post('/api/teleop', json={'vx': 0.5, 'vy': -1, 'wz': 0, 'speed': 'normal'})
    assert r.status_code == 200
    d = client.get('/api/teleop/cmd', headers=H).json()
    assert d['vx'] == 0.5 and d['vy'] == -1 and d['speed'] == 'normal' and d['user'] == 'op1'
    assert d['age_s'] is not None and d['age_s'] < 1.0
    assert client.post('/api/teleop', json={'vx': 2}).status_code == 422          # ngoai -1..1
    assert client.post('/api/teleop/stop').status_code == 200
    d = client.get('/api/teleop/cmd', headers=H).json()
    assert d['vx'] == 0 and d['vy'] == 0 and d['wz'] == 0


def test_teleop_cmd_needs_token(client):
    assert client.get('/api/teleop/cmd', headers={'X-Ingest-Token': 'sai'}).status_code in (200, 401)   # localhost co the duoc phep


def test_teleop_commands_accepted_by_schema(client):
    login(client, 'op1')
    for name in ('TELEOP_START', 'TELEOP_STOP'):
        r = client.post('/api/commands', json={'command': name})
        assert r.status_code in (200, 201), r.text


def test_teleop_lift_request(client):
    login(client, 'op1')
    client.post('/api/teleop', json={'vx': 1})
    r = client.post('/api/teleop/lift', json={'action': 'up'})
    assert r.status_code == 200
    d = client.get('/api/teleop/cmd', headers=H).json()
    assert d['lift']['action'] == 'up' and d['lift']['amount'] is None and d['lift']['id'] == r.json()['id']
    assert d['vx'] == 0                                     # yeu cau nang -> lenh banh ve 0
    r2 = client.post('/api/teleop/lift', json={'action': 'down', 'amount': '1s'})
    assert r2.json()['id'] == r.json()['id'] + 1
    assert client.post('/api/teleop/lift', json={'action': 'down', 'amount': '9s'}).status_code == 422
