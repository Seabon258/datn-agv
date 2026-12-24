// Khu THU CONG: xe dang CHO DAT HANG (o quay) / CHO LAY HANG (o kho, hang tren than xe) -> nut to ngay tren Tong quan
import { Package, PackageCheck } from 'lucide-react'
import { Button, Confirm } from '@/components/ui'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import { cn } from '@/utils/format'

export function CargoBanner({ className }: { className?: string }) {
  const { status, robotOnline } = useRobot()
  const { send, busy } = useCommand()
  const s = status?.data?.state
  if (!robotOnline || (s !== 'CHO_HANG' && s !== 'CHO_LAY_HANG')) return null
  const unload = s === 'CHO_LAY_HANG'
  const where = status?.data?.target_station ? ` (${status.data.target_station})` : ''
  return (
    <div className={cn('flex flex-wrap items-center gap-4 rounded-xl border-2 border-primary/50 bg-primary-soft px-5 py-4', className)}>
      {unload ? <PackageCheck className="h-9 w-9 flex-none text-primary" /> : <Package className="h-9 w-9 flex-none text-primary" />}
      <div className="min-w-0 flex-1">
        <div className="text-[17px] font-bold text-primary">{unload ? `Xe đã tới kho${where} — chờ lấy hàng` : `Xe đang chờ đặt hàng${where}`}</div>
        <div className="text-sm text-ink-muted">{unload
          ? 'Lấy hàng khỏi xe, mọi người đứng ra xa xe, rồi bấm nút bên phải.'
          : 'Đặt hàng lên xe (đúng giữa thân xe), mọi người đứng ra xa xe, rồi bấm nút bên phải.'}</div>
      </div>
      {unload ? (
        <Confirm title="Đã lấy hàng khỏi xe?" confirmText="Đã lấy hàng"
          description={<>Hàng đã được lấy khỏi xe và <b>mọi người đã đứng ra xa xe</b>? Xe kiểm tra xung quanh bằng LiDAR (phía sau xe LiDAR không thấy), rồi <b>LÙI</b> ra và <b>CHẠY</b> tiếp.</>}
          onConfirm={() => send('CARGO_UNLOADED')}
          trigger={<Button variant="primary" size="lg" className="h-12 px-6 text-base" loading={busy === 'CARGO_UNLOADED'}><PackageCheck className="h-5 w-5" /> Đã lấy hàng</Button>} />
      ) : (
        <Confirm title="Đã đặt hàng xong?" confirmText="Đã đặt xong"
          description={<>Hàng đã nằm chắc trên xe và <b>mọi người đã đứng ra xa xe</b>? Xe kiểm tra xung quanh bằng LiDAR (phía sau xe LiDAR không thấy), rồi <b>CHẠY</b>.</>}
          onConfirm={() => send('CARGO_LOADED')}
          trigger={<Button variant="primary" size="lg" className="h-12 px-6 text-base" loading={busy === 'CARGO_LOADED'}><Package className="h-5 w-5" /> Đã đặt hàng xong</Button>} />
      )}
    </div>
  )
}
