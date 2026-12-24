// REST client cho FastAPI (dashboard/app/main.py). Moi goi API nam o day, component khong goi fetch truc tiep.
import type {
  CommandName, CommandRecord, EvaluationRow, LiftLogRow, MetricsSummary, Order, OrderStep, RobotEvent, RobotStatus,
  Cam2Info, MapCheck, MapResponse, StationMap, StationsResponse, SystemInfo, TelemetryRow, User,
} from '@/types/robot'

/** Goc API: VITE_API_BASE_URL (vd http://192.168.29.51:8000) hoac rong = cung may chu voi trang. */
export const API_BASE: string = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  /** detail goc cua FastAPI (vd {message, problems} khi luu so do kho loi). */
  detail?: unknown
  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(API_BASE + path, {
      credentials: 'include',
      ...init,
      headers: { ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...(init?.headers || {}) },
    })
  } catch {
    throw new ApiError(0, 'Không kết nối được backend')
  }
  if (!res.ok) {
    let msg = res.statusText
    let detail: unknown
    try {
      const j = await res.json()
      detail = j.detail
      msg = typeof j.detail === 'string' ? j.detail
        : typeof j.detail?.message === 'string' ? j.detail.message : JSON.stringify(j.detail ?? j)
    } catch { /* body khong phai JSON */ }
    throw new ApiError(res.status, msg, detail)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const qs = (p: Record<string, string | number | undefined | null>) => {
  const e = Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '')
  return e.length ? '?' + e.map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&') : ''
}

export const api = {
  // ---- tai khoan
  me: () => request<User>('/api/me'),
  login: (username: string, password: string) =>
    request<User>('/api/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  logout: () => request<{ ok: boolean }>('/api/logout', { method: 'POST' }),
  users: () => request<{ username: string; role: string; created_ts: number }[]>('/api/users'),

  // ---- doc du lieu
  status: () => request<RobotStatus>('/api/status'),
  events: (p: { limit?: number; severity?: string; min_severity?: string; type?: string; from?: number; to?: number } = {}) =>
    request<RobotEvent[]>('/api/events' + qs(p)),
  telemetry: (p: { from?: number; to?: number; fields?: string; trip_id?: number; limit?: number } = {}) =>
    request<TelemetryRow[]>('/api/telemetry' + qs(p)),
  orders: (p: { status?: string; zone?: string; limit?: number } = {}) => request<Order[]>('/api/orders' + qs(p)),
  order: (id: string) =>
    request<{ order: Order; steps: OrderStep[]; events: RobotEvent[] }>('/api/orders/' + encodeURIComponent(id)),
  lift: (limit = 200) => request<LiftLogRow[]>('/api/lift' + qs({ limit })),
  stations: () => request<StationsResponse>('/api/stations'),
  metrics: (p: { from?: number; to?: number } = {}) => request<MetricsSummary>('/api/metrics/summary' + qs(p)),
  evaluation: (p: { from?: number; to?: number } = {}) => request<EvaluationRow[]>('/api/metrics/evaluation' + qs(p)),
  system: () => request<SystemInfo>('/api/system'),
  cam2: () => request<Cam2Info>('/api/cam2'),
  teleop: (c: { vx: number; vy: number; wz: number; speed: 'slow' | 'normal' | 'fast' }) =>
    request<{ ok: boolean; seq: number }>('/api/teleop', { method: 'POST', body: JSON.stringify(c) }),
  teleopLift: (action: 'up' | 'down', amount?: '1s') =>
    request<{ ok: boolean; id: number }>('/api/teleop/lift', { method: 'POST', body: JSON.stringify({ action, amount: amount ?? null }) }),
  teleopStop: () => request<{ ok: boolean }>('/api/teleop/stop', { method: 'POST' }),
  poweroff: () => request<{ ok: boolean; delay_s: number }>('/api/system/poweroff', { method: 'POST' }),

  // ---- so do kho (bang ma ArUco cua xe; luu: chi admin, xe khong chay chuyen)
  map: () => request<MapResponse>('/api/map'),
  checkMap: (map: StationMap) => request<MapCheck>('/api/map/check', { method: 'POST', body: JSON.stringify({ map }) }),
  saveMap: (map: StationMap, base_mtime: number) =>
    request<{ ok: boolean; backup: string | null; warnings: string[]; mtime: number }>('/api/map', { method: 'PUT', body: JSON.stringify({ map, base_mtime }) }),
  mapBackups: () => request<{ name: string; mtime: number; size: number }[]>('/api/map/backups'),
  mapBackup: (name: string) => request<{ map: StationMap }>('/api/map/backups/' + encodeURIComponent(name)),

  // ---- lenh (YEU CAU toi xe: xe tu kiem tra an toan, tra ACCEPTED / REJECTED)
  sendCommand: (command: CommandName, params: Record<string, unknown> = {}) =>
    request<CommandRecord>('/api/commands', { method: 'POST', body: JSON.stringify({ command, params }) }),
  command: (id: number) => request<CommandRecord>('/api/commands/' + id),
  commands: (limit = 50) => request<CommandRecord[]>('/api/commands' + qs({ limit })),

  // ---- duong dan file
  exportCsvUrl: (name: string, from?: number, to?: number) => API_BASE + '/api/export/' + name + '.csv' + qs({ from, to }),
  photoUrl: (path: string) => API_BASE + '/photos/' + encodeURIComponent(path.split('/').pop() || path),
  cameraUrl: () => API_BASE + '/api/camera.jpg',
  cam2Url: () => API_BASE + '/api/cam2.jpg',
}

/** Gui lenh roi CHO xe xac nhan (ACCEPTED / REJECTED / DONE / EXPIRED). Khong bao gio coi la thanh cong khi chua co xac nhan. */
export async function sendAndWait(command: CommandName, params: Record<string, unknown> = {}, timeoutMs = 8000) {
  const rec = await api.sendCommand(command, params)
  const t0 = Date.now()
  let cur = rec
  while (Date.now() - t0 < timeoutMs) {
    if (['ACCEPTED', 'REJECTED', 'DONE', 'EXPIRED'].includes(cur.status)) return cur
    await new Promise((r) => setTimeout(r, 400))
    cur = await api.command(rec.id)
  }
  return cur // van PENDING / SENT: giao dien phai hien "chua xac nhan"
}
