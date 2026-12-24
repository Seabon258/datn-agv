import time

from conftest import H, login


def test_poweroff_requires_admin(client):
    client.post('/api/logout')
    assert client.post('/api/system/poweroff').status_code == 401
    login(client, 'op1')
    assert client.post('/api/system/poweroff').status_code == 403


def test_poweroff_refused_while_robot_running(client):
    login(client, 'ad1')
    client.post('/api/ingest', headers=H, json={'type': 'status', 'ts': time.time(),
                                                'data': {'state': 'FOLLOW', 'trip_id': 999}})
    try:
        r = client.post('/api/system/poweroff')
        assert r.status_code == 409 and 'dang chay' in r.json()['detail']
    finally:
        client.post('/api/ingest', headers=H, json={'type': 'status', 'ts': time.time(),
                                                    'data': {'state': 'IDLE', 'trip_id': None}})


def test_poweroff_admin_ok(client):
    from app import main
    assert main.POWEROFF_CMD == ['true']          # conftest: khong tat may that
    login(client, 'ad1')
    r = client.post('/api/system/poweroff')
    assert r.status_code == 200 and r.json()['ok'] is True
