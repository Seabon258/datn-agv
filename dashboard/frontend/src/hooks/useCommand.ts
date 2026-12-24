// Gui lenh toi xe qua backend va bao KET QUA THAT (ACCEPTED / REJECTED / EXPIRED / chua xac nhan).
import { useCallback, useState } from 'react'
import { ApiError, sendAndWait } from '@/services/api'
import { useToast } from '@/components/common/Toast'
import type { CommandName } from '@/types/robot'

const NAME: Record<CommandName, string> = {
  START: 'Bắt đầu nhiệm vụ', PAUSE: 'Tạm dừng', RESUME: 'Chạy tiếp', STOP: 'DỪNG', GO_HOME: 'Về HOME',
  LIFT_UP: 'Nâng hàng', LIFT_DOWN: 'Hạ hàng', LIFT_HOME: 'Về gốc lift', RESET_ERROR: 'Xóa lỗi', CARGO_LOADED: 'Đã đặt hàng xong', CARGO_UNLOADED: 'Đã lấy hàng', TELEOP_START: 'Bật lái tay', TELEOP_STOP: 'Tắt lái tay',
}

export function useCommand() {
  const toast = useToast()
  const [busy, setBusy] = useState<CommandName | null>(null)
  const send = useCallback(async (cmd: CommandName, params: Record<string, unknown> = {}) => {
    setBusy(cmd)
    try {
      const r = await sendAndWait(cmd, params)
      const msg = r.result_msg || undefined
      if (r.status === 'ACCEPTED' || r.status === 'DONE') toast({ tone: 'success', title: `${NAME[cmd]}: xe đã nhận lệnh`, msg })
      else if (r.status === 'REJECTED') toast({ tone: 'danger', title: `${NAME[cmd]}: xe TỪ CHỐI`, msg })
      else if (r.status === 'EXPIRED') toast({ tone: 'danger', title: `${NAME[cmd]}: lệnh hết hạn`, msg: 'Chương trình nhận lệnh trên xe không phản hồi' })
      else toast({ tone: 'warning', title: `${NAME[cmd]}: chưa có xác nhận từ xe`, msg: 'Lệnh đã gửi nhưng xe chưa trả lời — KHÔNG coi là đã thực hiện' })
      return r
    } catch (e) {
      const m = e instanceof ApiError ? (e.status === 401 ? 'Phiên đăng nhập hết hạn — đăng nhập lại' : e.message) : String(e)
      toast({ tone: 'danger', title: `${NAME[cmd]}: không gửi được`, msg: m })
      return null
    } finally {
      setBusy(null)
    }
  }, [toast])
  return { send, busy }
}
