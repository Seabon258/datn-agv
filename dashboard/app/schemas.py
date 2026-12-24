"""Schema goi du lieu xe -> backend (POST /api/ingest). Mo ta chi tiet: docs/ingest_schema.md"""
from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator

SEVERITIES = ('INFO', 'WARNING', 'ERROR', 'CRITICAL')
EVENT_TYPES = (
    'LINE_LOST', 'LINE_FOUND', 'ARUCO_DETECTED', 'STATION_REACHED', 'OBSTACLE_STOP', 'OBSTACLE_CLEAR',
    'OBSTACLE_DETOUR', 'QR_DECODED', 'QR_FAILED', 'LIFT_DONE', 'LIFT_ERROR', 'ESTOP', 'STM32_LINK_LOST',
    'CAMERA_OFFLINE', 'MISSION_STARTED', 'MISSION_COMPLETED', 'MISSION_FAILED', 'COMMAND_ACCEPTED',
    'COMMAND_REJECTED', 'COMMAND_DONE', 'LOW_BATTERY', 'INFO', 'WARNING', 'ERROR',
)
ORDER_STATUS = ('PENDING', 'PICKING', 'DELIVERING', 'DONE', 'FAILED', 'CANCELLED')


class StatusData(BaseModel):
    """Trang thai tuc thoi (2-5 Hz). Moi truong deu tuy chon: xe khong co cam bien nao thi bo truong do."""
    state: Optional[str] = None
    mission: Optional[str] = None
    order_id: Optional[str] = None
    trip_id: Optional[int] = None
    station: Optional[str] = None
    target_station: Optional[str] = None
    loaded: Optional[bool] = None
    cargo_type: Optional[int] = None
    vx: Optional[float] = None                    # m/s
    vy: Optional[float] = None
    wz: Optional[float] = None                    # rad/s
    lateral_error_cm: Optional[float] = None
    line_found: Optional[bool] = None
    line_confidence: Optional[float] = None
    last_marker: Optional[int] = None
    obstacle_min_m: Optional[float] = None
    obstacle_zone: Optional[str] = None
    ultrasonic_mm: Optional[List[Optional[float]]] = None
    lift_state: Optional[str] = None
    lift_pos: Optional[int] = None
    estop: Optional[bool] = None
    stm32_link: Optional[bool] = None
    stm32_mode: Optional[str] = None
    stm32_faults: Optional[List[str]] = None
    battery_v: Optional[float] = None
    fps_line: Optional[float] = None
    fps_cargo: Optional[float] = None
    cpu_pct: Optional[float] = None
    ram_pct: Optional[float] = None
    cpu_temp: Optional[float] = None
    heading_deg: Optional[float] = None
    x_m: Optional[float] = None
    y_m: Optional[float] = None
    distance_m: Optional[float] = None
    run_key: Optional[str] = None
    version: Optional[str] = None

    model_config = {'extra': 'allow'}


class TelemetryData(BaseModel):
    state: Optional[str] = None
    trip_id: Optional[int] = None
    vx: Optional[float] = None
    vy: Optional[float] = None
    wz: Optional[float] = None
    lateral_error_cm: Optional[float] = None
    rpm: Optional[List[Optional[float]]] = Field(default=None, description='[FL, FR, RL, RR] vong/phut')
    obstacle_min_m: Optional[float] = None
    ultrasonic_mm: Optional[List[Optional[float]]] = None
    cpu_temp: Optional[float] = None
    fps_line: Optional[float] = None
    fps_cargo: Optional[float] = None
    battery_v: Optional[float] = None
    lift_pos: Optional[int] = None
    x_m: Optional[float] = None
    y_m: Optional[float] = None


class EventData(BaseModel):
    type: str
    severity: str = 'INFO'
    message: str = ''
    trip_id: Optional[int] = None
    order_id: Optional[str] = None
    extra: dict = Field(default_factory=dict)

    @field_validator('type')
    @classmethod
    def _type(cls, v):
        v = v.strip().upper()
        if v not in EVENT_TYPES:
            raise ValueError('type khong hop le: %s' % v)
        return v

    @field_validator('severity')
    @classmethod
    def _sev(cls, v):
        v = v.strip().upper()
        if v not in SEVERITIES:
            raise ValueError('severity phai la %s' % '/'.join(SEVERITIES))
        return v


class OrderData(BaseModel):
    order_id: str
    status: str = 'PENDING'
    qr_code: Optional[str] = None
    cargo_type: Optional[int] = Field(default=None, ge=1, le=4)
    zone: Optional[str] = None
    trip_id: Optional[int] = None
    photo_path: Optional[str] = None
    step: Optional[str] = None                    # ghi them 1 moc vao order_steps (vd "PICKED")
    detail: str = ''
    note: Optional[str] = None

    @field_validator('status')
    @classmethod
    def _st(cls, v):
        v = v.strip().upper()
        if v not in ORDER_STATUS:
            raise ValueError('status phai la %s' % '/'.join(ORDER_STATUS))
        return v


class LiftData(BaseModel):
    action: str
    steps: Optional[int] = None
    duration_s: Optional[float] = None
    ok: bool = True
    pos_after: Optional[int] = None
    note: str = ''
    trip_id: Optional[int] = None


class IngestPacket(BaseModel):
    type: Literal['status', 'telemetry', 'event', 'order', 'lift']
    ts: Optional[float] = None                    # epoch giay; bo trong -> backend dung gio nhan
    robot_id: Optional[str] = None
    data: dict

    def parsed(self):
        return {'status': StatusData, 'telemetry': TelemetryData, 'event': EventData,
                'order': OrderData, 'lift': LiftData}[self.type].model_validate(self.data)


IngestBody = Union[IngestPacket, List[IngestPacket]]


class CommandIn(BaseModel):
    command: Literal['START', 'PAUSE', 'RESUME', 'STOP', 'GO_HOME', 'LIFT_UP', 'LIFT_DOWN', 'LIFT_HOME', 'RESET_ERROR', 'CARGO_LOADED', 'CARGO_UNLOADED', 'TELEOP_START', 'TELEOP_STOP']
    # START: {cargo_type: 1-4} hoac {read_qr: true}; no_lift, return_home, source: 'pickup' | 'manual' (khu thu cong)
    params: dict = Field(default_factory=dict)


class TeleopIn(BaseModel):
    """Lai tay tu web: muc toc do -1..1 theo tung truc (xe tu nhan voi toc do toi da trong config teleop:)."""
    vx: float = Field(0.0, ge=-1, le=1)      # + toi
    vy: float = Field(0.0, ge=-1, le=1)      # + sang trai
    wz: float = Field(0.0, ge=-1, le=1)      # + xoay trai
    speed: Literal['slow', 'normal', 'fast'] = 'slow'


class TeleopLiftIn(BaseModel):
    action: Literal['up', 'down']
    amount: Optional[Literal['1s']] = None      # None: nang = 1 lan chuan (lift.up_s), ha = ve DAY; '1s' = chinh tinh


class CommandResult(BaseModel):
    status: Literal['ACCEPTED', 'REJECTED', 'DONE']
    message: str = ''


class StopMeasurementIn(BaseModel):
    station: str
    error_mm: float = Field(ge=-500, le=500)
    note: str = ''


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6)
    role: Literal['operator', 'admin'] = 'operator'


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6)
