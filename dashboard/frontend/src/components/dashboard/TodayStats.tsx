// Thong ke HOM NAY (2026-12-01): so chuyen thanh cong / loi, thoi gian trung binh. Khong co du lieu -> "chua co" (khong bia so)
import { BarChart3 } from 'lucide-react'
import { Card, CardHeader } from '@/components/ui'
import { usePoll } from '@/hooks/useRobot'
import { api } from '@/services/api'
import { cn, fmtDuration } from '@/utils/format'

function Num({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-lg bg-card2 px-3 py-2.5">
      <div className="text-xs font-medium text-ink-muted">{label}</div>
      <div className={cn('mt-0.5 text-2xl font-bold tabular', tone ?? 'text-ink')}>{value}</div>
    </div>
  )
}

export function TodayStats({ className }: { className?: string }) {
  const today = new Date(new Date().setHours(0, 0, 0, 0)).getTime() / 1000
  const { data: m, error } = usePoll(() => api.metrics({ from: today }), 15000)
  const o = m?.orders
  const other = o ? Math.max(0, o.total - o.done - o.failed) : 0
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<BarChart3 />} title="Hôm nay" />
      <div className="grid flex-1 grid-cols-2 content-start gap-2 px-4 pb-4">
        <Num label="Tổng chuyến" value={o ? String(o.total) : '—'} />
        <Num label="Thành công" value={o ? String(o.done) : '—'} tone="text-success" />
        <Num label="Lỗi / hủy" value={o ? String(o.failed + other) : '—'} tone={o && o.failed + other ? 'text-danger' : undefined} />
        <Num label="TB / chuyến" value={o?.duration_s ? fmtDuration(o.duration_s.mean) : 'chưa có'} />
        {o?.success_pct != null && <div className="col-span-2 text-center text-xs text-ink-muted">Tỉ lệ thành công: <b className="text-ink">{Math.round(o.success_pct)}%</b></div>}
        {error && <div className="col-span-2 text-center text-xs text-danger">Không tải được thống kê</div>}
      </div>
    </Card>
  )
}
