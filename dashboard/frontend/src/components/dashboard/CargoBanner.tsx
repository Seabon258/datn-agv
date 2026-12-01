// Khu THU CONG: xe dang CHO DAT HANG -> nut to "Da dat hang xong" ngay tren Tong quan (2026-12-01)
import { Package } from 'lucide-react'
import { Button, Confirm } from '@/components/ui'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import { cn } from '@/utils/format'

export function CargoBanner({ className }: { className?: string }) {
  const { status, robotOnline } = useRobot()
  const { send, busy } = useCommand()
  if (!robotOnline || status?.data?.state !== 'CHO_HANG') return null
  return (
    <div className={cn('flex flex-wrap items-center gap-4 rounded-xl border-2 border-primary/50 bg-primary-soft px-5 py-4', className)}>
      <Package className="h-9 w-9 flex-none text-primary" />
      <div className="min-w-0 flex-1">
        <div className="text-[17px] font-bold text-primary">Xe đang chờ đặt hàng (khu thủ công)</div>
        <div className="text-sm text-ink-muted">Đặt hàng đúng tâm tấm nâng, mọi người đứng ra xa xe, rồi bấm nút bên phải.</div>
      </div>
      <Confirm title="Đã đặt hàng xong?" confirmText="Đã đặt xong"
        description={<>Hàng đã nằm đúng tâm tấm nâng và <b>mọi người đã đứng ra xa xe</b>? Xe kiểm tra xung quanh bằng LiDAR (phía sau xe LiDAR không thấy), rồi <b>NÂNG</b> và <b>CHẠY</b>.</>}
        onConfirm={() => send('CARGO_LOADED')}
        trigger={<Button variant="primary" size="lg" className="h-12 px-6 text-base" loading={busy === 'CARGO_LOADED'}><Package className="h-5 w-5" /> Đã đặt hàng xong</Button>} />
    </div>
  )
}
