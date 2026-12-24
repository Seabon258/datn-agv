// Kieu du lieu khop backend FastAPI (dashboard/app) va docs/ingest_schema.md.
// Moi truong cam bien deu tuy chon: xe khong gui = khong co cam bien / chua do -> giao dien hien "N/A".

export type Severity = 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'
export type ObstacleZone = 'CLEAR' | 'SLOW' | 'STOP'

/** Goi status ma xe gui (pi/reporter.py -> POST /api/ingest type=status). */
export interface RobotStatusData {
  state?: string
  mission?: string | null
  order_id?: string | null
  trip_id?: number | null
  station?: string | null
  target_station?: string | null
  loaded?: boolean
  cargo_type?: number | null
  vx?: number | null
  vy?: number | null
  wz?: number | null
  lateral_error_cm?: number | null
  line_found?: boolean
  line_confidence?: number | null
  last_marker?: number | null
  obstacle_min_m?: number | null
  obstacle_zone?: ObstacleZone | null
  ultrasonic_mm?: number[] | null
  lift_state?: string | null
  lift_pos?: number | null
  estop?: boolean
  stm32_link?: boolean
  stm32_mode?: string | null
  stm32_faults?: string[]
  battery_v?: number | null
  fps_line?: number | null
  fps_cargo?: number | null
  cpu_pct?: number | null
  ram_pct?: number | null
  cpu_temp?: number | null
  heading_deg?: number | null
  x_m?: number | null
  y_m?: number | null
  distance_m?: number | null
  rpm?: number[] | null
  run_key?: string
  version?: string
}

/** GET /api/status, va tin WebSocket kind=status. */
export interface RobotStatus {
  robot_id: string
  online: boolean
  age_s: number | null
  ts?: number
  data: RobotStatusData
}

export interface RobotEvent {
  id: number
  ts: number
  robot_id?: string
  type: string
  severity: Severity
  message: string
  trip_id?: number | null
  order_id?: string | null
  data_json?: string | null
}

export type OrderStatus = 'PENDING' | 'PICKING' | 'DELIVERING' | 'DONE' | 'FAILED' | 'CANCELLED'

export interface Order {
  order_id: string
  robot_id?: string
  status: OrderStatus | string
  qr_code?: string | null
  cargo_type?: number | null
  zone?: string | null
  trip_id?: number | null
  photo_path?: string | null
  created_ts: number
  picked_ts?: number | null
  delivered_ts?: number | null
  duration_s?: number | null
  note?: string | null
}

export interface OrderStep {
  id: number
  order_id: string
  ts: number
  step: string
  detail?: string | null
}

export interface LiftLogRow {
  id: number
  ts: number
  action: string
  steps?: number | null
  duration_s?: number | null
  ok: boolean | number
  pos_after?: number | null
  note?: string | null
  trip_id?: number | null
}

export interface TelemetryRow {
  ts: number
  state?: string | null
  vx?: number | null
  vy?: number | null
  wz?: number | null
  lateral_error_cm?: number | null
  rpm_fl?: number | null
  rpm_fr?: number | null
  rpm_rl?: number | null
  rpm_rr?: number | null
  obstacle_min_m?: number | null
  cpu_temp?: number | null
  fps_line?: number | null
  battery_v?: number | null
  lift_pos?: number | null
  x_m?: number | null
  y_m?: number | null
  trip_id?: number | null
}

export interface Station {
  id: number
  name: string
  action: string
  note?: string
  cargo_type?: number
}

export interface LayoutNode {
  x: number
  y: number
  junction?: boolean
}

export interface StationsResponse {
  stations: Station[]
  cargo_routing: Record<string, string>
  layout: { nodes?: Record<string, LayoutNode>; edges?: [string, string][] }
  error?: string | null
}

export type CommandName = 'START' | 'PAUSE' | 'RESUME' | 'STOP' | 'GO_HOME' | 'LIFT_UP' | 'LIFT_DOWN' | 'LIFT_HOME' | 'RESET_ERROR' | 'CARGO_LOADED' | 'CARGO_UNLOADED' | 'TELEOP_START' | 'TELEOP_STOP'
export type CommandStatus = 'PENDING' | 'SENT' | 'ACCEPTED' | 'REJECTED' | 'DONE' | 'EXPIRED'

export interface CommandRecord {
  id: number
  robot_id?: string
  ts: number
  username: string
  command: CommandName
  params_json?: string
  status: CommandStatus
  result_msg?: string | null
  sent_ts?: number | null
  ack_ts?: number | null
  source?: string
}

export interface Stat {
  n: number
  mean: number
  std: number
  min: number
  max: number
  pct_under_3cm?: number
}

export interface MetricsSummary {
  since: number
  until: number
  stop_error_mm: Stat | null
  obstacle_stop_latency_ms: Stat | null
  line_error_cm: Stat | null
  fps_line: Stat | null
  fps_cargo: Stat | null
  cpu_temp_c: Stat | null
  qr_success_pct: { n: number; pct: number } | null
  command_latency_ms: Stat | null
  orders: { total: number; done: number; failed: number; success_pct: number | null; duration_s: Stat | null } | null
  lift: { n: number; ok: number; duration_s: Stat | null } | null
  events_by_severity: Record<string, number>
  firebase?: FirebaseInfo
}

export interface EvaluationRow {
  code: string
  name: string
  metric: string
  unit: string
  target: number | null
  compare: string
  value: number | null
  verdict: string
  note?: string
}

export interface FirebaseInfo {
  enabled: boolean
  state?: string
  queue?: number
  queue_max?: number
  sent?: number
  dropped?: number
  errors?: number
  last_ok?: number | null
  last_error?: string | null
  db_url?: string | null
}

export interface SystemInfo {
  version: string
  robot_id: string
  firebase: FirebaseInfo
  backend: { cpu_pct: number; rss_mb: number; host_cpu_pct: number; host_temp_c: number | null }
  store: { queue: number; written: number; dropped: number }
  ws_clients: number
  db_path: string
  db_size_mb: number
  stale_s: number
  retention_days: number
}

export interface User {
  username: string
  role: 'admin' | 'operator' | string
}

/** Tin WebSocket /ws/live. */
export interface LiveMessage {
  seq: number
  ts: number
  kind: 'hello' | 'status' | 'event' | 'order' | 'command' | string
  data: unknown
}

/** Nguon du lieu hien tren giao dien: that / gia lap / khong co. */
export type DataSource = 'REAL' | 'SIMULATED' | 'NOT_AVAILABLE'

// ---------------------------------------------------------------- so do kho (station_map.yaml cua xe)
export type Dir = 'left' | 'straight' | 'right'
export interface MapStation {
  id: number; name: string; action: 'HOME' | 'LIFT_UP' | 'LIFT_DOWN' | 'STOP' | string
  cargo_type?: number; stop_offset_mm?: number; dock_stop_mm?: number; before?: 'UTURN'; after_back_mm?: number; note?: string
  [k: string]: unknown
}
export interface MapPreStation { id: number; station_id: number; pre_distance_m?: number; [k: string]: unknown }
export interface MapTurn { id: number; name?: string; direction: 'left' | 'right' | 'uturn'; [k: string]: unknown }
export interface MapJunction {
  id: number; name: string; routes?: Record<string, Dir>; reverse_by?: string; routes_reverse?: Record<string, Dir>; note?: string
  [k: string]: unknown
}
export interface MapMisc { id: number; name?: string; note?: string; [k: string]: unknown }
export interface StationMap {
  schema_version: number; dictionary?: string
  stations: MapStation[]; pre_station?: MapPreStation[]; speed?: MapMisc[]; turns?: MapTurn[]
  junctions?: MapJunction[]; rules?: MapMisc[]; cargo_routing?: Record<string, string>
  placement?: { marker_size_m?: number; side_of_line?: string; offset_from_line_m?: number; min_spacing_m?: number; finish?: string }
  [k: string]: unknown
}
export interface MapCheck { problems: string[]; warnings: string[]; checker: string; yaml: string; free_ids: Record<string, number[]> }
export interface MapResponse extends MapCheck {
  map: StationMap; mtime: number; path: string; robot_busy: boolean; can_edit: boolean
}

// ---------------------------------------------------------------- Camera 2 (Pi Camera Module 3 + YOLOv8n)
export interface Cam2Det { cls: string; cls_id: number; conf: number; box: [number, number, number, number] }
export interface Cam2Qr { text: string; cargo_type: number | null; ts: number }
export interface Cam2Line { found: boolean; off_mm?: number; ang_deg?: number; conf?: number; n?: number; rms_mm?: number; ts?: number }
export interface Cam2Info {
  online: boolean; ts?: number; age_s?: number; n_person?: number; dets?: Cam2Det[]; fps?: number; infer_ms?: number; model?: string
  trip_id?: number | null; recording?: boolean; qr?: Cam2Qr | null; line?: Cam2Line | null
}
