import { BarChart3, CheckCircle2, Clock3, Gauge, Route } from 'lucide-react'
import { Card, CardHeader } from '@/components/ui'
import { RadialStat } from '@/components/charts/RadialStat'
import { usePoll, useRobot } from '@/hooks/useRobot'
import { api } from '@/services/api'
import { cn, fmtDuration } from '@/utils/format'

/** RUN_KEY cua xe = 'YYYYmmdd-HHMMSS' (luc khoi dong chuong trinh) -> epoch giay. */
export function runStart(key?: string): number | null {
  const m = key?.match(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/)
  if (!m) return null
  return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime() / 1000
}

export function SystemStats({ className }: { className?: string }) {
  const { status, robotOnline, now } = useRobot()
  const d = status?.data ?? {}
  const today = new Date(new Date().setHours(0, 0, 0, 0)).getTime() / 1000
  const { data: m } = usePoll(() => api.metrics({ from: today }), 15000)
  const speed = robotOnline && d.vx != null ? Math.hypot(d.vx, d.vy ?? 0) : null
  const dist = robotOnline ? d.distance_m ?? null : null
  const rs = robotOnline ? runStart(d.run_key) : null
  const runtime = rs ? now / 1000 - rs : null
  const orders = m?.orders
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<BarChart3 />} title="System Statistics" right={<span>hôm nay</span>} />
      <div className="grid flex-1 grid-cols-4 items-start gap-1 px-2 pb-4 pt-2">
        <RadialStat value={speed} max={0.4} color="#2684FF" icon={<Gauge />} label="Speed" text={speed != null ? `${speed.toFixed(2)} m/s` : 'N/A'} sub={<span className="text-ink-dim">hiện tại</span>} />
        <RadialStat value={dist} max={Math.max(5, Math.ceil((dist ?? 0) / 5) * 5)} color="#22C983" icon={<Route />} label="Distance"
          text={dist != null ? `${dist.toFixed(1)} m` : 'N/A'} sub={<span className="text-ink-dim">chuyến này</span>} />
        <RadialStat value={runtime != null ? runtime % 3600 : null} max={3600} color="#8B7CF6" icon={<Clock3 />} label="Runtime"
          text={runtime != null ? fmtDuration(runtime) : 'N/A'} sub={<span className="text-ink-dim">phiên</span>} />
        <RadialStat value={orders ? orders.done : null} max={Math.max(1, orders?.total ?? 1)} color="#22C983" icon={<CheckCircle2 />} label="Tasks"
          text={orders ? orders.total : 0}
          sub={orders ? <span className="text-success">✓ {orders.done} xong</span> : <span className="text-ink-dim">chưa có</span>} />
      </div>
    </Card>
  )
}
