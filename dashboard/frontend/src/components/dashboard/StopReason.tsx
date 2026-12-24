// "VI SAO XE DANG DUNG" (2026-12-01): giai thich bang tieng Viet + cach xu ly, ngay tren Tong quan.
// Chi hien khi co chuyen can nguoi van hanh biet: mat ket noi, dung khan, dang cho vat can, loi / chuyen vua roi loi.
import { AlertTriangle, ArrowDownToLine, OctagonX, RotateCcw, WifiOff } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import type { RobotEvent } from '@/types/robot'
import { cn, fmtTime } from '@/utils/format'

/** Ma ket thuc chuyen (line_follow) -> cau de hieu + cach xu ly. */
const END_CODES: Record<string, [string, string]> = {
  DOCK_BLOCKED: ['Có vật chặn ngay trước mũi xe trong trạm', 'Dọn vật trong trạm, hoặc kiểm tra mã trạm có dán đúng chỗ không.'],
  DOCK_LINE_LOST: ['Mất line lúc vào trạm, đi thẳng mãi không thấy mã trạm', 'Kiểm tra line và mã trạm ở lối vào trạm.'],
  LIFT_INCOMPLETE: ['Nâng / hạ dừng giữa chừng, chưa đủ bước', 'Kiểm tra hàng và càng; bấm Hạ để đưa càng về đáy rồi chạy lại.'],
  LIFT_TIMEOUT: ['Nâng / hạ quá lâu chưa xong', 'Kiểm tra càng có bị kẹt không; bấm Hạ rồi chạy lại.'],
  ROTATION_BLOCKED: ['Có vật sát xe nên không xoay được', 'Dọn vật quanh xe (bán kính ~40 cm) rồi chạy lại.'],
  BLOCKED_TIMEOUT: ['Vật cản chắn đường quá 60 giây', 'Dọn vật / người khỏi đường đi rồi chạy lại.'],
  DETOUR_TIMEOUT: ['Né vật quá lâu không xong', 'Dọn vật khỏi đường đi, đặt xe lại lên line.'],
  LINE_LOST: ['Mất line, tìm không thấy', 'Đặt xe lại lên line rồi chạy lại.'],
  REACQUIRE_FAILED: ['Né xong không tìm lại được line', 'Đặt xe lại lên line rồi chạy lại.'],
  NO_LINE_AT_START: ['Lúc xuất phát không thấy line dưới xe', 'Đặt xe đúng lên line ở HOME, mũi hướng lên ngã 3.'],
  TURN_FAILED: ['Xoay ở ngã rẽ không thấy line mới', 'Kiểm tra line ở ngã rẽ; đặt xe lại lên line.'],
  END_NOT_TARGET: ['Hết line nhưng chưa tới trạm đích', 'Kiểm tra mã ngã rẽ / mã trạm trên đường đi.'],
  CARGO_TIMEOUT: ['Chờ đặt hàng quá lâu, đơn bị hủy', 'Tạo lại nhiệm vụ khu thủ công.'],
  CAMERA_ERROR: ['Mất hình camera', 'Kiểm tra dây camera USB.'],
  TIMEOUT: ['Chuyến chạy quá thời gian cho phép', 'Xem Lịch sử để biết xe kẹt ở đâu.'],
  ESTOP: ['Đã bấm dừng khẩn', 'Kiểm tra an toàn rồi bấm Xóa lỗi để chạy lại.'],
}

/** Goi y theo noi dung su kien (tin nhan cua xe khong dau). */
function hintFor(msg: string): string {
  const m = msg.toLowerCase()
  if (/vat can|vat chan|vat sat|vat thang/.test(m)) return 'Dọn vật / người khỏi đường đi — hết vật xe tự chạy tiếp.'
  if (/cang dang nang|ha ve day/.test(m)) return 'Càng đang nâng: bấm Hạ rồi chạy lại.'
  if (/xoay/.test(m)) return 'Dọn vật quanh xe để xe xoay được.'
  if (/line/.test(m)) return 'Đặt xe lại lên line.'
  if (/lift|nang|ha /.test(m)) return 'Kiểm tra hàng và càng nâng.'
  return 'Xem chi tiết ở trang Lịch sử.'
}

/** "VAT CAN o 11 gio, cach mui xe 21 mm (LiDAR) -> dung cho" -> cau gon co dau. */
export function friendly(msg: string): string {
  const v = msg.match(/VAT CAN o ([\d ]+gio(?: 30)?), cach mui xe (\d+) mm/i)
  if (v) return `Có vật ở hướng ${v[1].replace('gio', 'giờ')}, cách mũi xe ${(+v[2] / 10).toFixed(0)} cm`
  return msg.replace(/ -> /g, ' → ')
}

function latest(events: RobotEvent[], pred: (e: RobotEvent) => boolean) {
  return events.find(pred)          // events: moi nhat truoc
}

interface Info { tone: 'danger' | 'warning' | 'muted'; icon: ReactNode; title: string; detail?: string; hint?: string; ts?: number; action?: ReactNode }

export function StopReason({ className }: { className?: string }) {
  const { status, robotOnline, events, backendUp } = useRobot()
  const { send, busy } = useCommand()
  const d = status?.data ?? {}
  const state = d.state || ''
  const moving = /FOLLOW|TOI_|VAO_|XOAY|BAM_|NE_|NHAP|CAN_NGANG|CHAY_THEM|LUI_RA|NANG_HA|SEARCH|TIM_/.test(state)
  const liftUp = robotOnline && d.lift_pos != null && Math.abs(d.lift_pos) > 200 && !moving
  const resetBtn = <Button size="sm" variant="primary" loading={busy === 'RESET_ERROR'} onClick={() => send('RESET_ERROR')}><RotateCcw className="h-4 w-4" /> Xóa lỗi</Button>
  const lowerBtn = <Button size="sm" loading={busy === 'LIFT_DOWN'} onClick={() => send('LIFT_DOWN')}><ArrowDownToLine className="h-4 w-4" /> Hạ càng</Button>

  let info: Info | null = null
  if (!backendUp) info = null                                       // thanh tren cung da bao mat backend
  else if (!robotOnline) info = { tone: 'muted', icon: <WifiOff />, title: 'Mất kết nối với xe', hint: 'Kiểm tra Pi đã bật và Wi-Fi; xe vẫn tự chạy nếu đang có chuyến.' }
  else if (state === 'CHO_HANG' || state === 'CHO_LAY_HANG') info = null   // CargoBanner lo
  else if (d.estop) info = { tone: 'danger', icon: <OctagonX />, title: 'Xe đang DỪNG KHẨN', hint: 'Kiểm tra xung quanh an toàn rồi bấm Xóa lỗi để chạy lại.', action: resetBtn }
  else if (/VAT_CAN|BLOCK|DUNG_CHO/.test(state)) {
    const e = latest(events, (x) => x.type === 'OBSTACLE_STOP' || x.type === 'WARNING')
    info = { tone: 'warning', icon: <AlertTriangle />, title: 'Xe đang dừng chờ vì vật cản', detail: e ? friendly(e.message) : undefined, ts: e?.ts, hint: 'Dọn vật / người khỏi đường đi — hết vật xe tự chạy tiếp.' }
  } else {
    // chuyen vua roi ket thuc LOI (trong 30 phut) ma chua co chuyen moi
    const last = latest(events, (x) => ['MISSION_STARTED', 'MISSION_COMPLETED', 'MISSION_FAILED'].includes(x.type))
    if (last?.type === 'MISSION_FAILED' && Date.now() / 1000 - last.ts < 1800 && !moving) {
      const code = (last.message.match(/: ([A-Z_]+)\s*$/) || [])[1] || ''
      const known = END_CODES[code]
      const err = latest(events, (x) => (x.type === 'ERROR' || x.type === 'WARNING') && x.ts <= last.ts && last.ts - x.ts < 120)
      info = { tone: 'danger', icon: <AlertTriangle />, title: `Chuyến vừa rồi dừng: ${known ? known[0] : code || 'lỗi'}`,
               detail: err ? friendly(err.message) : undefined, ts: last.ts,
               hint: known ? known[1] : err ? hintFor(err.message) : 'Xem chi tiết ở trang Lịch sử.', action: liftUp ? lowerBtn : undefined }
    }
  }
  if (!info) return null
  const box = { danger: 'border-danger/40 bg-danger-soft', warning: 'border-warning/40 bg-warning-soft', muted: 'border-border2 bg-card2' }[info.tone]
  const ic = { danger: 'text-danger', warning: 'text-warning', muted: 'text-ink-muted' }[info.tone]
  return (
    <div className={cn('flex flex-wrap items-center gap-4 rounded-xl border px-5 py-4', box, className)} role="status">
      <span className={cn('flex-none [&>svg]:h-8 [&>svg]:w-8', ic)}>{info.icon}</span>
      <div className="min-w-0 flex-1">
        <div className={cn('text-[16px] font-bold', ic)}>{info.title}</div>
        {info.detail && <div className="mt-0.5 text-sm text-ink">{info.detail}{info.ts ? <span className="ml-2 text-xs text-ink-dim tabular">{fmtTime(info.ts)}</span> : null}</div>}
        {info.hint && <div className="mt-0.5 text-sm text-ink-muted">👉 {info.hint}</div>}
      </div>
      {info.action && <div className="flex-none">{info.action}</div>}
    </div>
  )
}
