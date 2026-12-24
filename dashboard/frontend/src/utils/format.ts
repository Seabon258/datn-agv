import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const cn = (...a: ClassValue[]) => twMerge(clsx(a))

export const NA = 'N/A'

export function fmtTime(ts?: number | null) {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function fmtDateTime(ts?: number | null) {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString('vi-VN', { hour12: false })
}

export function fmtDuration(s?: number | null) {
  if (s == null || !isFinite(s)) return '—'
  s = Math.max(0, Math.round(s))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`
}

export function fmtNum(v: number | null | undefined, digits = 1, unit = '') {
  if (v == null || !isFinite(v)) return NA
  return v.toFixed(digits) + (unit ? ' ' + unit : '')
}

export function ago(s?: number | null) {
  if (s == null) return ''
  if (s < 90) return `${Math.round(s)} giây trước`
  if (s < 5400) return `${Math.round(s / 60)} phút trước`
  if (s < 172800) return `${Math.round(s / 3600)} giờ trước`
  return `${Math.round(s / 86400)} ngày trước`
}

export type Tone = 'success' | 'warning' | 'danger' | 'info' | 'primary' | 'muted'

/** Trang thai may trang thai cua xe -> nhan tieng Viet. */
const STATE_VI: Record<string, string> = {
  IDLE: 'Sẵn sàng', FOLLOW_LINE: 'Bám line', START: 'Xuất phát', VAT_CAN: 'Gặp vật cản', NE_THEO_QD: 'Né vật cản',
  NHAP_LAI_LINE: 'Nhập lại line', BAM_BO_NHO: 'Bám đường đã nhớ', NHIN_QUANH: 'Tìm line', NE_CONG: 'Né cong', NE_NGANG: 'Né ngang',
  VUOT_QUA: 'Vượt vật', VE_TUYEN: 'Về tuyến', TIM_LAI_LINE: 'Tìm lại line', DUNG_CHO: 'Dừng chờ', TOI_TRAM: 'Tới trạm',
  VAO_TRAM: 'Vào trạm', NANG_HA: 'Nâng / hạ', CAN_NGANG: 'Căn ngang', CUOI_LINE: 'Cuối line', CHAY_THEM: 'Tới góc cua',
  TOI_NGA_CUA: 'Tới ngã rẽ', XOAY_NGA_CUA: 'Xoay ở góc', SEARCH: 'Tìm line', LIFTING: 'Đang nâng', LOWERING: 'Đang hạ',
  STOP: 'Dừng khẩn', ESTOP: 'Dừng khẩn', PAUSED: 'Tạm dừng', ARRIVED: 'Đã tới đích', MISSION_DONE: 'Hoàn thành',
  LINE_LOST: 'Mất line', ERROR: 'Lỗi', CHO_HANG: 'Chờ đặt hàng', CHO_LAY_HANG: 'Chờ lấy hàng', LAI_TAY: 'Lái tay', LUI_RA: 'Lùi ra',
}
export const stateLabel = (s?: string | null) => (s ? STATE_VI[s] || s.replace(/_/g, ' ') : '—')

/** Gom trang thai chi tiet thanh 4 muc tong quat nhu yeu cau: RUNNING / IDLE / STOPPED / ERROR. */
export function robotPhase(state?: string | null, estop?: boolean, online = true): { phase: string; tone: Tone } {
  if (!online) return { phase: 'OFFLINE', tone: 'muted' }
  if (estop || /^(E?STOP)$/.test(state || '')) return { phase: 'STOPPED', tone: 'danger' }
  if (/ERROR|FAIL|LOST|TIMEOUT/.test(state || '')) return { phase: 'ERROR', tone: 'danger' }
  if (!state || state === 'IDLE') return { phase: 'IDLE', tone: 'info' }
  if (/PAUSED|VAT_CAN|DUNG_CHO|CHO_HANG|CHO_LAY_HANG|WAIT|BLOCK/.test(state)) return { phase: 'WAITING', tone: 'warning' }
  return { phase: 'RUNNING', tone: 'success' }
}

export function severityTone(sev?: string): Tone {
  return sev === 'CRITICAL' || sev === 'ERROR' ? 'danger' : sev === 'WARNING' ? 'warning' : 'info'
}

export const EVENT_VI: Record<string, string> = {
  LINE_LOST: 'Mất line', LINE_FOUND: 'Thấy lại line', ARUCO_DETECTED: 'Đọc ArUco', STATION_REACHED: 'Tới trạm',
  OBSTACLE_STOP: 'Dừng vì vật cản', OBSTACLE_CLEAR: 'Hết vật cản', OBSTACLE_DETOUR: 'Né vật cản', QR_DECODED: 'Đọc QR',
  QR_FAILED: 'Đọc QR lỗi', LIFT_DONE: 'Nâng / hạ xong', LIFT_ERROR: 'Lỗi nâng hạ', ESTOP: 'Dừng khẩn',
  STM32_LINK_LOST: 'Mất kết nối STM32', CAMERA_OFFLINE: 'Mất camera', MISSION_STARTED: 'Bắt đầu nhiệm vụ',
  MISSION_COMPLETED: 'Hoàn thành nhiệm vụ', MISSION_FAILED: 'Nhiệm vụ lỗi', COMMAND_ACCEPTED: 'Xe nhận lệnh',
  COMMAND_REJECTED: 'Xe từ chối lệnh', COMMAND_DONE: 'Lệnh xong', LOW_BATTERY: 'Pin yếu', INFO: 'Thông tin', WARNING: 'Cảnh báo', ERROR: 'Lỗi',
}
export const eventLabel = (t: string) => EVENT_VI[t] || t.replace(/_/g, ' ')

export const ORDER_VI: Record<string, string> = {
  PENDING: 'Chờ', PICKING: 'Lấy hàng', DELIVERING: 'Đang giao', DONE: 'Hoàn thành', FAILED: 'Lỗi', CANCELLED: 'Đã hủy',
}
export const orderTone = (s: string): Tone =>
  s === 'DONE' ? 'success' : s === 'FAILED' ? 'danger' : s === 'CANCELLED' ? 'muted' : s === 'PENDING' ? 'warning' : 'primary'
