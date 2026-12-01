"""Cau hinh dashboard: doc tu bien moi truong / file .env (khong dua secret vao code hay git).

Moi gia tri deu co mac dinh de chay ngay ca khi chua co .env (che do dev, Firebase TAT)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent          # thu muc dashboard/
load_dotenv(BASE_DIR / '.env')


def _b(name, default):
    return os.getenv(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def _p(name, default):
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (BASE_DIR / p)


@dataclass
class Settings:
    robot_id: str = os.getenv('ROBOT_ID', 'agv01')
    db_path: Path = _p('DASH_DB_PATH', 'data/agv_dashboard.db')
    ingest_token: str = os.getenv('INGEST_TOKEN', 'dev-ingest-token')        # token noi bo xe <-> backend
    session_secret: str = os.getenv('SESSION_SECRET', 'dev-session-secret-change-me')
    session_timeout_min: int = int(os.getenv('SESSION_TIMEOUT_MIN', '120'))
    telemetry_retention_days: int = int(os.getenv('TELEMETRY_RETENTION_DAYS', '30'))
    telemetry_log_hz: float = float(os.getenv('TELEMETRY_LOG_HZ', '5'))
    stale_s: float = float(os.getenv('STALE_S', '2.0'))                      # du lieu cu hon -> MAT KET NOI
    live_hz: float = float(os.getenv('LIVE_HZ', '4'))                        # tan so day WebSocket
    station_map: Path = _p('STATION_MAP_PATH', '../pi/station_map.yaml')
    report_dir: Path = _p('REPORT_DIR', 'report_assets')
    photo_dir: Path = _p('PHOTO_DIR', 'data/photos')
    camera_jpg: Path = _p('CAMERA_JPG', '../pi/cam.jpg')                      # anh camera xe ghi (line_follow.py), tren Pi: ~/agv/cam.jpg
    camera_max_age_s: float = float(os.getenv('CAMERA_MAX_AGE_S', '3'))      # anh cu hon -> coi nhu camera offline (khong hien anh cu)
    firebase_enabled: bool = _b('FIREBASE_ENABLED', False)
    firebase_key_path: Path = _p('FIREBASE_KEY_PATH', 'secrets/firebase-key.json')
    firebase_db_url: str = os.getenv('FIREBASE_DB_URL', '')
    firebase_queue_max: int = int(os.getenv('FIREBASE_QUEUE_MAX', '500'))
    command_ttl_s: float = float(os.getenv('COMMAND_TTL_S', '30'))           # lenh xe khong lay trong 30 s -> het han
    version: str = '1.0.0'
    allow_localhost_ingest_without_token: bool = _b('INGEST_LOCALHOST_NO_TOKEN', False)
    extra: dict = field(default_factory=dict)


settings = Settings()
