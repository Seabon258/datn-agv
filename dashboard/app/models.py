"""Bang SQLite (SQLModel). Thoi gian luu dang epoch giay (float, UTC)."""
from typing import Optional

from sqlmodel import Field, SQLModel


class Robot(SQLModel, table=True):
    robot_id: str = Field(primary_key=True)
    name: str = ''
    last_seen: Optional[float] = None
    last_status_json: str = '{}'                  # trang thai gan nhat (khoi phuc khi backend khoi dong lai)


class Run(SQLModel, table=True):                  # moi lan bat he thong tren xe (theo run_id xe gui len)
    id: Optional[int] = Field(default=None, primary_key=True)
    robot_id: str = Field(index=True)
    run_key: str = Field(index=True)              # vd thoi diem khoi dong chuong trinh tren xe
    start_ts: float
    last_ts: float
    version: str = ''


class Telemetry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    robot_id: str = Field(index=True)
    ts: float = Field(index=True)
    trip_id: Optional[int] = Field(default=None, index=True)
    state: Optional[str] = None
    vx: Optional[float] = None
    vy: Optional[float] = None
    wz: Optional[float] = None
    lateral_error_cm: Optional[float] = None
    rpm_fl: Optional[float] = None
    rpm_fr: Optional[float] = None
    rpm_rl: Optional[float] = None
    rpm_rr: Optional[float] = None
    obstacle_min_m: Optional[float] = None
    us1_mm: Optional[float] = None                # sieu am (xe hien KHONG co -> NULL)
    us2_mm: Optional[float] = None
    us3_mm: Optional[float] = None
    cpu_temp: Optional[float] = None
    fps_line: Optional[float] = None
    fps_cargo: Optional[float] = None
    battery_v: Optional[float] = None
    lift_pos: Optional[int] = None
    x_m: Optional[float] = None
    y_m: Optional[float] = None


class Event(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    robot_id: str = Field(index=True)
    ts: float = Field(index=True)
    type: str = Field(index=True)                 # LINE_LOST, OBSTACLE_STOP, ...
    severity: str = Field(default='INFO', index=True)   # INFO | WARNING | ERROR | CRITICAL
    message: str = ''
    trip_id: Optional[int] = Field(default=None, index=True)
    order_id: Optional[str] = Field(default=None, index=True)
    data_json: str = '{}'


class Order(SQLModel, table=True):
    order_id: str = Field(primary_key=True)
    robot_id: str = Field(index=True)
    qr_code: Optional[str] = None
    cargo_type: Optional[int] = None
    zone: Optional[str] = Field(default=None, index=True)
    status: str = Field(default='PENDING', index=True)   # PENDING PICKING DELIVERING DONE FAILED CANCELLED
    created_ts: float = Field(index=True)
    picked_ts: Optional[float] = None
    delivered_ts: Optional[float] = None
    duration_s: Optional[float] = None
    trip_id: Optional[int] = None
    photo_path: Optional[str] = None              # DUONG DAN anh thung (khong luu anh trong DB)
    note: str = ''


class OrderStep(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: str = Field(index=True)
    ts: float
    step: str
    detail: str = ''


class LiftLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    robot_id: str = Field(index=True)
    ts: float = Field(index=True)
    action: str                                   # LIFT_UP | LIFT_DOWN | LIFT_HOME | TEST_UP | TEST_DOWN
    steps: Optional[int] = None
    duration_s: Optional[float] = None
    ok: bool = True
    pos_after: Optional[int] = None
    note: str = ''
    trip_id: Optional[int] = None


class StopMeasurement(SQLModel, table=True):     # sai so dung NHAP TAY (thuoc) sau moi lan dung tram
    id: Optional[int] = Field(default=None, primary_key=True)
    ts: float = Field(index=True)
    station: str
    error_mm: float
    note: str = ''
    username: str = ''


class Command(SQLModel, table=True):             # audit lenh tu web
    id: Optional[int] = Field(default=None, primary_key=True)
    robot_id: str = Field(index=True)
    ts: float = Field(index=True)
    username: str = ''
    command: str
    params_json: str = '{}'
    status: str = Field(default='PENDING', index=True)   # PENDING SENT ACCEPTED REJECTED DONE EXPIRED
    result_msg: str = ''
    sent_ts: Optional[float] = None
    ack_ts: Optional[float] = None
    source: str = 'web'                           # web | firebase


class User(SQLModel, table=True):
    username: str = Field(primary_key=True)
    password_hash: str
    role: str = 'operator'                        # operator | admin
    created_ts: float = 0.0


class MetricsSnapshot(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    ts: float = Field(index=True)
    name: str = Field(index=True)
    value: Optional[float] = None
    unit: str = ''
    note: str = ''
