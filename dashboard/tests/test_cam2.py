"""Camera 2 (YOLO): doc anh + ket qua tu file canh cam.jpg; cu / thieu -> offline; cham file demand."""
import json
import os
import time

from app.config import settings


def test_cam2_offline_then_online(client):
    d = settings.camera_jpg.parent
    for f in ('cam2.jpg', 'cam2.json'):
        try:
            os.remove(d / f)
        except OSError:
            pass
    assert client.get('/api/cam2.jpg').status_code == 404
    assert (d / 'cam2.jpg.demand').exists()                 # da bao co nguoi xem
    assert client.get('/api/cam2').json() == {'online': False}
    (d / 'cam2.jpg').write_bytes(b'\xff\xd8fakejpg')
    (d / 'cam2.json').write_text(json.dumps({'ts': time.time(), 'n_person': 1, 'dets': [], 'fps': 4.2, 'infer_ms': 150}))
    r = client.get('/api/cam2.jpg')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg'
    j = client.get('/api/cam2').json()
    assert j['online'] is True and j['n_person'] == 1
    (d / 'cam2.json').write_text(json.dumps({'ts': time.time() - 60, 'n_person': 1}))
    assert client.get('/api/cam2').json()['online'] is False
