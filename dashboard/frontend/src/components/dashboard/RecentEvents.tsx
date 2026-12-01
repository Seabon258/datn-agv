import { ArrowRight, ScrollText } from 'lucide-react'
import { AnimatePresence, motion } from 'framer-motion'
import { Link } from 'react-router-dom'
import { Card, CardHeader, Dot, Empty } from '@/components/ui'
import { useRobot } from '@/hooks/useRobot'
import { cn, eventLabel, fmtTime, severityTone } from '@/utils/format'

export function RecentEvents({ className, limit = 6 }: { className?: string; limit?: number }) {
  const { events, backendUp } = useRobot()
  const list = events.slice(0, limit)
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<ScrollText />} title="Sự kiện gần đây"
        right={<Link to="/history" className="flex items-center gap-1 font-semibold text-primary hover:underline">Xem tất cả <ArrowRight className="h-3.5 w-3.5" /></Link>} />
      {!list.length ? (
        <Empty title={backendUp ? 'Chưa có sự kiện' : 'Mất kết nối backend'} className="flex-1" />
      ) : (
        <ul className="flex-1 space-y-0.5 overflow-hidden px-3 pb-3">
          <AnimatePresence initial={false}>
            {list.map((e) => (
              <motion.li key={e.id ?? `${e.ts}${e.type}`} layout initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}
                className="flex items-start gap-3 rounded-lg px-2 py-1.5 hover:bg-card2">
                <Dot tone={e.type.startsWith('MISSION_COMPLETED') || e.type === 'LIFT_DONE' || e.type === 'COMMAND_ACCEPTED' ? 'success' : severityTone(e.severity)} className="mt-1.5" />
                <span className="w-[62px] flex-none pt-px text-[12.5px] text-ink-muted tabular">{fmtTime(e.ts)}</span>
                <span className="min-w-0 text-[13px] leading-snug text-ink">
                  <b className="font-semibold">{eventLabel(e.type)}</b>
                  {e.message && <span className="text-ink-muted"> — {e.message}</span>}
                </span>
              </motion.li>
            ))}
          </AnimatePresence>
        </ul>
      )}
    </Card>
  )
}
