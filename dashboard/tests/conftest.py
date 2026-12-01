import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
_tmp = tempfile.mkdtemp()
os.environ['DASH_DB_PATH'] = os.path.join(_tmp, 'test.db')
os.environ['FIREBASE_ENABLED'] = 'false'
os.environ['REPORT_DIR'] = os.path.join(_tmp, 'report')
# co dinh bi mat cho test: load_dotenv khong ghi de bien da co -> test khong phu thuoc .env that tren Pi
os.environ['INGEST_TOKEN'] = 'dev-ingest-token'
os.environ['SESSION_SECRET'] = 'test-session-secret'
os.environ['CAMERA_JPG'] = os.path.join(_tmp, 'cam.jpg')


@pytest.fixture(scope='session')
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app import db
    db.init_engine()
    from app import auth
    auth.create_user('op1', 'secret123', 'operator')
    auth.create_user('ad1', 'secret123', 'admin')
    with TestClient(app) as c:
        yield c


H = {'X-Ingest-Token': 'dev-ingest-token'}


def login(c, user='op1'):
    r = c.post('/api/login', json={'username': user, 'password': 'secret123'})
    assert r.status_code == 200
    return r
