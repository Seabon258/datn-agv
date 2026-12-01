import { Check, Flag, X } from 'lucide-react'
import { motion } from 'framer-motion'
import { Card, CardHeader, Empty } from '@/components/ui'
import { missionSteps, useStations } from '@/hooks/useMission'
import { useRobot } from '@/hooks/useRobot'
import { cn, robotPhase } from '@/utils/format'

export function MissionProgress({ className }: { className?: string }) {
  const { status, robotOnline } = useRobot()
  const { data } = useStations()
  const d = status?.data ?? {}
  const failed = robotPhase(d.state, d.estop, robotOnline).tone === 'danger'
  const steps = robotOnline ? missionSteps(d, data, failed) : []
  const done = steps.filter((s) => s.state === 'done').length
  const pct = steps.length ? Math.round((100 * done) / steps.length) : 0
  const id = d.order_id || (d.trip_id != null ? `#${String(d.trip_id).padStart(3, '0')}` : null)

  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<Flag />} title="Tiến trình nhiệm vụ" />
      {!steps.length ? (
        <Empty icon={<Flag />} title={robotOnline ? 'Không có nhiệm vụ đang chạy' : 'Xe offline'} hint="Tạo nhiệm vụ ở trang Nhiệm vụ" className="flex-1" />
      ) : (
        <div className="flex flex-1 flex-col px-4 pb-4">
          <div className="mb-3 text-[15px] text-ink-muted">Đang thực hiện: <b className="text-success">{id ?? '—'}</b></div>
          <ol className="relative flex-1 space-y-1">
            {steps.map((s, i) => (
              <li key={s.key} className={cn('relative flex items-center gap-3 rounded-lg px-2 py-1.5', s.state === 'active' && 'bg-primary-soft')}>
                {i < steps.length - 1 && <span className={cn('absolute left-[19px] top-8 h-[calc(100%-14px)] w-px', s.state === 'done' ? 'bg-success/60' : 'bg-border2')} />}
                <span className={cn('relative z-10 grid h-[22px] w-[22px] flex-none place-items-center rounded-full border-2',
                  s.state === 'done' && 'border-success bg-success text-white',
                  s.state === 'active' && 'border-primary bg-primary/20',
                  s.state === 'pending' && 'border-border2 bg-card',
                  s.state === 'failed' && 'border-danger bg-danger text-white')}>
                  {s.state === 'done' && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                  {s.state === 'failed' && <X className="h-3.5 w-3.5" strokeWidth={3} />}
                  {s.state === 'active' && <span className="h-2 w-2 animate-pulse rounded-full bg-primary" />}
                </span>
                <span className={cn('text-[13.5px]', s.state === 'pending' ? 'text-ink-muted' : s.state === 'active' ? 'font-semibold text-primary' : s.state === 'failed' ? 'font-semibold text-danger' : 'text-ink')}>{s.label}</span>
              </li>
            ))}
          </ol>
          <div className="mt-3 flex items-center gap-3">
            <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-card2">
              <motion.div className={cn('h-full rounded-full', failed ? 'bg-danger' : 'bg-primary')} initial={false} animate={{ width: `${pct}%` }} transition={{ duration: 0.6 }} />
            </div>
            <span className="w-11 text-right text-[15px] font-bold tabular">{pct}%</span>
          </div>
        </div>
      )}
    </Card>
  )
}
