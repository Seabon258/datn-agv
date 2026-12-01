import { ArrowDownUp, BatteryCharging, CircleCheck, CircleX, MapPin, PauseCircle, PowerOff } from 'lucide-react'
import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { Card, toneText } from '@/components/ui'
import { batteryPercent } from '@/config'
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
  const pct = robotOnline ? batteryPercent(d.battery_v) : null
  const liftBusy = d.lift_state === 'BUSY' || /NANG_HA|LIFTING|LOWERING/.test(d.state || '')
  const liftErr = /LIFT_TIMEOUT|LIFT_ERROR/.test(d.state || '')

  return (
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      <Stat icon={phaseIcon} iconTone={tone} label="Trạng thái xe" value={phase} valueTone={tone}
        sub={<>Chế độ: <b className={robotOnline ? 'text-success' : 'text-ink-dim'}>{robotOnline ? 'AUTO' : '—'}</b>{robotOnline && d.state ? <> · {stateLabel(d.state)}</> : null}</>} />
      <Stat icon={<MapPin />} iconTone="primary" label="Vị trí" value={loc ?? (robotOnline ? 'Trên tuyến' : 'N/A')}
        sub={robotOnline ? <>{stateLabel(d.state)}{d.last_marker != null ? ` · ArUco #${d.last_marker}` : ''}</> : 'Không có dữ liệu vị trí'} />
      <Stat icon={<BatteryCharging />} iconTone={pct == null ? 'muted' : pct < 20 ? 'danger' : pct < 40 ? 'warning' : 'success'} label="Pin"
        value={pct == null ? 'N/A' : `${Math.round(pct)}%`} valueTone={pct == null ? 'muted' : undefined}
        sub={pct == null ? 'Mạch đo pin chưa hoạt động' : `≈ ${d.battery_v!.toFixed(2)} V`}>
        {pct != null && <div className="mt-1.5 h-1.5 rounded-full bg-card2"><div className="h-full rounded-full bg-success" style={{ width: `${pct}%` }} /></div>}
      </Stat>
      <Stat icon={<ArrowDownUp />} iconTone={liftErr ? 'danger' : liftBusy ? 'warning' : robotOnline ? 'success' : 'muted'} label="Càng nâng"
        value={robotOnline && d.lift_pos != null ? <>{Math.abs(d.lift_pos)}<span className="ml-1 text-sm font-medium text-ink-muted">bước</span></> : 'N/A'}
        valueTone={robotOnline && d.lift_pos != null ? undefined : 'muted'}
        sub={<><b className={liftErr ? 'text-danger' : liftBusy ? 'text-warning' : 'text-success'}>{!robotOnline ? '—' : liftErr ? 'Lỗi' : liftBusy ? 'Đang chạy' : 'Đứng yên'}</b>{robotOnline && d.loaded ? ' · đang chở hàng' : ''}</>} />
    </div>
  )
}
