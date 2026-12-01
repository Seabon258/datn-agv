"""pytest dashboard: ingest dung/sai schema, luu SQLite, loc theo thoi gian, quyen lenh, WebSocket, metrics."""
import json
import time

from conftest import H, login


def _flush():
    from app.ingest import store
    store.flush()


def test_ingest_ok_and_saved(client):
    t = time.time()
    r = client.post('/api/ingest', json=[
        {'type': 'status', 'ts': t, 'data': {'state': 'FOLLOW_LINE', 'vx': 0.2, 'lateral_error_cm': 1.0}},
        {'type': 'telemetry', 'ts': t, 'data': {'state': 'FOLLOW_LINE', 'vx': 0.2, 'lateral_error_cm': 2.0, 'rpm': [50, 50, 50, 50], 'cpu_temp': 55.0, 'fps_line': 24}},
        {'type': 'event', 'ts': t, 'data': {'type': 'OBSTACLE_STOP', 'severity': 'WARNING', 'message': 'vat 30 cm', 'extra': {'latency_ms': 200}}},
        {'type': 'order', 'ts': t, 'data': {'order_id': 'T1', 'status': 'PICKING', 'cargo_type': 1, 'zone': 'ZONE_A'}},
        {'type': 'order', 'ts': t + 30, 'data': {'order_id': 'T1', 'status': 'DONE'}},
        {'type': 'lift', 'ts': t, 'data': {'action': 'LIFT_UP', 'steps': 4000, 'duration_s': 5.2}}], headers=H)
    assert r.status_code == 200 and r.json()['accepted'] == 6
    _flush()
    assert client.get('/api/status').json()['data']['state'] == 'FOLLOW_LINE'
    assert len(client.get('/api/telemetry', params={'from': t - 1}).json()) >= 1
    o = client.get('/api/orders/T1').json()
    assert o['order']['status'] == 'DONE' and abs(o['order']['duration_s'] - 30) < 0.5 and len(o['steps']) == 2


def test_ingest_bad_schema_and_token(client):
    assert client.post('/api/ingest', json={'type': 'status', 'data': {}}).status_code == 401
    assert client.post('/api/ingest', json={'type': 'event', 'data': {'type': 'KHONG_CO'}}, headers=H).status_code == 422
    assert client.post('/api/ingest', json={'type': 'order', 'data': {'order_id': 'X', 'cargo_type': 9}}, headers=H).status_code == 422
    assert client.post('/api/ingest', json={'type': 'abc', 'data': {}}, headers=H).status_code == 422
    # goi tron: 1 dung 1 sai -> nhan phan dung, bao loi phan sai
    r = client.post('/api/ingest', json=[{'type': 'status', 'data': {'state': 'X'}}, {'type': 'event', 'data': {}}], headers=H)
    assert r.status_code == 200 and r.json()['accepted'] == 1 and len(r.json()['errors']) == 1


def test_time_filter(client):
    old = time.time() - 3600
    client.post('/api/ingest', json={'type': 'event', 'ts': old, 'data': {'type': 'INFO', 'message': 'cu'}}, headers=H)
    _flush()
    recent = client.get('/api/events', params={'from': time.time() - 60}).json()
    assert all(e['ts'] >= time.time() - 61 for e in recent)
    assert any(e['message'] == 'cu' for e in client.get('/api/events', params={'from': old - 1, 'to': old + 1}).json())


def test_command_permissions_and_roundtrip(client):
    assert client.post('/api/commands', json={'command': 'STOP'}).status_code == 401          # chua dang nhap
    login(client)
    assert client.post('/api/commands', json={'command': 'BAY_LEN'}).status_code == 422       # lenh sai
    c = client.post('/api/commands', json={'command': 'START', 'params': {'cargo_type': 2}}).json()
    assert c['status'] == 'PENDING'
    nxt = client.get('/api/commands/next', headers=H).json()                                   # xe lay lenh
    assert nxt['id'] == c['id'] and nxt['params']['cargo_type'] == 2
    assert client.get('/api/commands/next').status_code == 401                                 # xe phai co token
    r = client.post('/api/commands/%d/result' % c['id'], json={'status': 'REJECTED', 'message': 'dang vat can'}, headers=H).json()
    assert r['status'] == 'REJECTED' and r['ack_ts'] >= r['ts']
    client.post('/api/logout')
    assert client.post('/api/commands', json={'command': 'STOP'}).status_code == 401


def test_admin_only_users(client):
    login(client, 'op1')
    assert client.get('/api/users').status_code == 403
    login(client, 'ad1')
    assert client.get('/api/users').status_code == 200
    client.post('/api/logout')


def test_websocket_receives_status(client):
    with client.websocket_connect('/ws/live') as ws:
        hello = json.loads(ws.receive_text())
        assert hello['kind'] == 'hello' and 'seq' in hello
        from app.live import hub
        hub._last_status.clear()
        client.post('/api/ingest', json={'type': 'status', 'data': {'state': 'WS_TEST'}}, headers=H)
        for _ in range(5):
            m = json.loads(ws.receive_text())
            if m['kind'] == 'status':
                assert m['data']['data']['state'] == 'WS_TEST' and m['seq'] > hello['seq']
                break
        else:
            raise AssertionError('khong nhan duoc status qua WebSocket')


def test_metrics_from_sample(client):
    login(client)
    client.post('/api/measurements/stop', json={'station': 'ZONE_A', 'error_mm': 8})
    client.post('/api/measurements/stop', json={'station': 'ZONE_A', 'error_mm': -4})
    m = client.get('/api/metrics/summary').json()
    assert m['stop_error_mm']['n'] == 2 and abs(m['stop_error_mm']['mean'] - 6.0) < 1e-6
    assert m['obstacle_stop_latency_ms']['mean'] == 200.0
    assert m['orders']['done'] >= 1
    ev = client.get('/api/metrics/evaluation').json()
    assert any(r['code'] == 'C2' and r['value'] == 6.0 for r in ev)
    assert client.get('/api/export/events.csv').text.startswith('id,')
    client.post('/api/logout')


def test_stale_status_marks_offline(client):
    from app.ingest import store
    from app.config import settings
    store.latest[settings.robot_id]['recv'] = time.time() - 10
    assert client.get('/api/status').json()['online'] is False


def test_firebase_disabled_backend_ok(client):
    s = client.get('/api/system').json()
    assert s['firebase']['enabled'] is False


def test_firebase_bad_key_does_not_crash(tmp_path, monkeypatch):
    from app.firebase_sync import FirebaseSync
    from app.config import settings
    monkeypatch.setattr(settings, 'firebase_enabled', True)
    bad = tmp_path / 'key.json'
    bad.write_text('{"khong": "phai key"}')
    monkeypatch.setattr(settings, 'firebase_key_path', bad)
    monkeypatch.setattr(settings, 'firebase_db_url', 'https://x.firebaseio.com')
    f = FirebaseSync()
    f.start()
    assert f.enabled is False and 'LOI' in f.state
    f.on_status('agv01', {'state': 'X'}, time.time())              # khong co ket noi -> khong lam gi, khong loi
    for _ in range(2000):
        f.enabled = True
        f._enqueue('set', 'a', 1)
    assert f.q.qsize() <= f.q.maxsize and f.dropped > 0            # queue co gioi han
