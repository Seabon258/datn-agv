// Bang dieu khien. Moi nut chi bat khi CO lenh backend tuong ung + xe online + khong co loi nghiem trong.
// Lenh di chuyen tay (MOVE) CHUA co trong backend (schemas.CommandIn) -> nut khoa, ghi ro, khong gia lap.
import { ArrowDownToLine, ArrowUpToLine, Gamepad2, Play, RotateCcw, Square } from 'lucide-react'
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Card, CardHeader, Confirm } from '@/components/ui'
import { DESIGN } from '@/config'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import { cn, robotPhase } from '@/utils/format'

export const MOVE_SUPPORTED = false   // doi thanh true khi backend + xe co lenh MOVE (vx, vy, wz) co interlock

export function useControlGate() {
  const { robotOnline, backendUp, status } = useRobot()
  const d = status?.data ?? {}
  const phase = robotPhase(d.state, d.estop, robotOnline)
  const moving = phase.phase === 'RUNNING' || phase.phase === 'WAITING'
  const reason = !backendUp ? 'Mất kết nối backend' : !robotOnline ? 'Xe offline' : d.estop ? 'Đang dừng khẩn — xóa lỗi trước' : phase.tone === 'danger' ? 'Xe đang lỗi' : null
  return { canCommand: !reason, reason, moving, d }
}

interface PadProps extends ButtonHTMLAttributes<HTMLButtonElement> { icon: ReactNode; label: string; tone?: 'secondary' | 'danger' | 'primary' }
export const Pad = forwardRef<HTMLButtonElement, PadProps>(({ icon, label, tone = 'secondary', className, ...p }, ref) => (
  <Button ref={ref} variant={tone === 'danger' ? 'outlineDanger' : tone === 'primary' ? 'primary' : 'secondary'}
    className={cn('h-14 flex-col gap-0.5 px-1 text-[11px] font-semibold', className)} {...p}>
    {icon}{label}
  </Button>
))
Pad.displayName = 'Pad'

export function QuickControl({ className }: { className?: string; full?: boolean }) {
  // GON (2026-12-01): bo nut lai tay (chua ho tro). Giu: Dung, Xoa loi (mo khoa sau khi dung), Nang, Ha, tao nhiem vu
  const { canCommand, reason, moving } = useControlGate()
  const { backendUp, status } = useRobot()
  const { send, busy } = useCommand()
  const nav = useNavigate()
  const liftBlocked = !canCommand || moving
  const liftTitle = !canCommand ? reason ?? '' : moving ? 'Không nâng/hạ khi xe đang chạy' : ''
  const stopped = !!status?.data?.estop
  const lim = DESIGN.verifiedLiftKg

  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<Gamepad2 />} title="Điều khiển nhanh" />
      <div className="flex flex-1 flex-col gap-2.5 px-4 pb-4">
        <div className="grid grid-cols-2 gap-2">
          <Confirm danger title="Dừng xe?" description="Gửi lệnh STOP: xe dừng và chốt trạng thái dừng." confirmText="Dừng"
            onConfirm={() => send('STOP')} trigger={<Pad icon={<Square className="h-4 w-4 fill-current" />} label="Dừng" tone="danger" disabled={!backendUp} />} />
          <Pad icon={<RotateCcw className="h-4 w-4" />} label="Xóa lỗi" disabled={!backendUp || moving || !stopped || !!busy}
            title={stopped ? 'Mở khóa sau khi dừng để chạy lại' : 'Xe không ở trạng thái dừng'} onClick={() => send('RESET_ERROR')} />
          <Confirm title="Nâng hàng?" confirmText="Nâng"
            description={<>Xe chỉ nâng khi 4 bánh đứng yên. {lim == null ? <b className="text-warning">Tải nâng tối đa CHƯA được kiểm chứng — chỉ nâng tải nhẹ.</b> : <b className="text-warning">Chỉ nâng tối đa {lim} kg.</b>}</>}
            onConfirm={() => send('LIFT_UP')}
            trigger={<Pad icon={<ArrowUpToLine className="h-4 w-4" />} label="Nâng" disabled={liftBlocked || !!busy} title={liftTitle} />} />
          <Confirm title="Hạ hàng?" confirmText="Hạ" description="Hạ càng về đáy (theo số bước đã nâng)." onConfirm={() => send('LIFT_DOWN')}
            trigger={<Pad icon={<ArrowDownToLine className="h-4 w-4" />} label="Hạ" disabled={liftBlocked || !!busy} title={liftTitle} />} />
        </div>
        <div className="text-center text-xs text-ink-dim">{reason ?? (moving ? 'Xe đang chạy' : 'Sẵn sàng')}</div>
        <Button variant="primary" className="mt-auto h-11" onClick={() => nav('/mission')}><Play className="h-4 w-4" /> Tạo nhiệm vụ</Button>
      </div>
    </Card>
  )
}
