import { ArrowDownUp, CircleCheck, CircleX, MapPin, PauseCircle, PowerOff } from 'lucide-react'
import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { Card, toneText } from '@/components/ui'
import { useRobot } from '@/hooks/useRobot'
import { cn, robotPhase, stateLabel, type Tone } from '@/utils/format'

function Stat({ icon, iconTone, label, value, valueTone, sub, children }: {
  icon: ReactNode; iconTone: Tone; label: string; value: ReactNode; valueTone?: Tone; sub?: ReactNode; children?: ReactNode
}) {
  const bg: Record<Tone, string> = {
    success: 'bg-success/15 text-success', warning: 'bg-warning/15 text-warning', danger: 'bg-danger/15 text-danger',
    info: 'bg-info/15 text-info', primary: 'bg-primary/15 text-primary', muted: 'bg-card2 text-ink-dim',
  }
  return (
    <Card className="flex min-h-[112px] items-center gap-4 px-5 py-4">
      <div className={cn('grid h-14 w-14 flex-none place-items-center rounded-2xl [&>svg]:h-8 [&>svg]:w-8', bg[iconTone])}>{icon}</div>
      <div className="min-w-0 flex-1">
        <div className="text-[13px] font-medium text-ink-muted">{label}</div>
        <motion.div key={String(value)} initial={{ opacity: 0.4 }} animate={{ opacity: 1 }}
          className={cn('truncate text-[25px] font-extrabold leading-tight tabular', valueTone ? toneText[valueTone] : 'text-ink')}>{value}</motion.div>
        {sub && <div className="truncate text-xs text-ink-muted">{sub}</div>}
        {children}
      </div>
    </Card>
  )
}

export function StatusCards() {
  const { status, robotOnline } = useRobot()
  const d = status?.data ?? {}
  const { phase, tone } = robotPhase(d.state, d.estop, robotOnline)
  const phaseIcon = { RUNNING: <CircleCheck />, IDLE: <PauseCircle />, WAITING: <PauseCircle />, STOPPED: <CircleX />, ERROR: <CircleX />, OFFLINE: <PowerOff /> }[phase]

  const loc = robotOnline ? (d.station || (d.target_station ? `→ ${d.target_station}` : null)) : null
  const liftBusy = d.lift_state === 'BUSY' || /NANG_HA|LIFTING|LOWERING/.test(d.state || '')
  const liftErr = /LIFT_TIMEOUT|LIFT_ERROR/.test(d.state || '')

  return (
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-3">
      <Stat icon={phaseIcon} iconTone={tone} label="Trạng thái xe" value={phase} valueTone={tone}
        sub={<>Chế độ: <b className={robotOnline ? 'text-success' : 'text-ink-dim'}>{robotOnline ? 'AUTO' : '—'}</b>{robotOnline && d.state ? <> · {stateLabel(d.state)}</> : null}</>} />
      <Stat icon={<MapPin />} iconTone="primary" label="Vị trí" value={loc ?? (robotOnline ? 'Trên tuyến' : 'N/A')}
        sub={robotOnline ? <>{stateLabel(d.state)}{d.last_marker != null ? ` · ArUco #${d.last_marker}` : ''}</> : 'Không có dữ liệu vị trí'} />
      {/* O Pin da bo (14/12/2026): mach do pin PA6 doc sai (~1,4 V voi ac quy 12 V) - khong hien so khong dung */}
      <Stat icon={<ArrowDownUp />} iconTone={liftErr ? 'danger' : liftBusy ? 'warning' : robotOnline ? 'success' : 'muted'} label="Càng nâng"
        value={robotOnline && d.lift_pos != null ? <>{Math.abs(d.lift_pos)}<span className="ml-1 text-sm font-medium text-ink-muted">bước</span></> : 'N/A'}
        valueTone={robotOnline && d.lift_pos != null ? undefined : 'muted'}
        sub={<><b className={liftErr ? 'text-danger' : liftBusy ? 'text-warning' : 'text-success'}>{!robotOnline ? '—' : liftErr ? 'Lỗi' : liftBusy ? 'Đang chạy' : 'Đứng yên'}</b>{robotOnline && d.loaded ? ' · đang chở hàng' : ''}</>} />
    </div>
  )
}
