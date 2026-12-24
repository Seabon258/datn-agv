import * as Popover from '@radix-ui/react-dialog'
import { Bell, ChevronDown, LogOut, Power, UserCircle2, WifiOff } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Confirm, Dot } from '@/components/ui'
import { useToast } from '@/components/common/Toast'
import { useRobot } from '@/hooks/useRobot'
import { api, ApiError } from '@/services/api'
import { cn, eventLabel, fmtTime, severityTone } from '@/utils/format'

function Connection() {
  const { backendUp, robotOnline, ws, status, source } = useRobot()
  let tone: 'success' | 'warning' | 'danger' = 'success', txt = 'Connected', sub = 'Xe đang gửi dữ liệu'
  if (!backendUp) { tone = 'danger'; txt = 'Backend offline'; sub = 'Không kết nối được máy chủ' }
  else if (!robotOnline) { tone = 'warning'; txt = 'Robot offline'; sub = status?.age_s != null ? `Dữ liệu cuối ${Math.round(status.age_s)} s trước` : 'Chưa có dữ liệu từ xe' }
  else if (ws !== 'open') { tone = 'warning'; txt = 'Connected (polling)'; sub = 'WebSocket đang kết nối lại' }
  return (
    <div className="flex items-center gap-3">
      <Dot tone={tone} pulse={tone === 'success'} />
      <div className="leading-tight">
        <div className={cn('text-[15px] font-semibold', tone === 'success' ? 'text-success' : tone === 'warning' ? 'text-warning' : 'text-danger')}>{txt}</div>
        <div className="text-[11px] text-ink-dim">{sub}</div>
      </div>
      {source === 'SIMULATED' && <Badge tone="warning">Giả lập</Badge>}
    </div>
  )
}

function Clock() {
  const { now } = useRobot()
  const d = new Date(now)
  return (
    <div className="text-right leading-tight tabular">
      <div className="text-[17px] font-semibold text-ink">{d.toLocaleTimeString('vi-VN', { hour12: false })}</div>
      <div className="text-[11px] text-ink-dim">{d.toLocaleDateString('vi-VN')}</div>
    </div>
  )
}

function Notifications() {
  const { events } = useRobot()
  const [seen, setSeen] = useState<number>(() => { try { return Number(localStorage.getItem('agv_seen_ev') || 0) } catch { return 0 } })
  const alerts = useMemo(() => events.filter((e) => e.severity !== 'INFO').slice(0, 30), [events])
  const unread = alerts.filter((e) => e.ts > seen).length
  return (
    <Popover.Root onOpenChange={(o) => { if (o && alerts[0]) { setSeen(alerts[0].ts); try { localStorage.setItem('agv_seen_ev', String(alerts[0].ts)) } catch { /* trinh duyet chan luu */ } } }}>
      <Popover.Trigger className="relative grid h-10 w-10 place-items-center rounded-lg text-ink-muted hover:bg-card hover:text-ink" aria-label="Cảnh báo">
        <Bell className="h-5 w-5" />
        {unread > 0 && <span className="absolute right-1 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-danger px-1 text-[10px] font-bold text-white">{unread > 9 ? '9+' : unread}</span>}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Overlay className="fixed inset-0 z-40" />
        <Popover.Content className="fixed right-5 top-16 z-50 w-[380px] rounded-xl border border-border2 bg-card p-2 shadow-2xl">
          <Popover.Title className="px-2 py-1.5 text-sm font-semibold">Cảnh báo gần đây</Popover.Title>
          <Popover.Description className="sr-only">Danh sách cảnh báo và lỗi</Popover.Description>
          <div className="max-h-[360px] overflow-auto">
            {alerts.length === 0 && <div className="p-4 text-center text-sm text-ink-dim">Không có cảnh báo</div>}
            {alerts.map((e) => (
              <div key={e.id ?? e.ts} className="flex gap-2.5 rounded-lg px-2 py-2 hover:bg-card2">
                <Dot tone={severityTone(e.severity)} className="mt-1.5" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-xs"><b className="text-ink">{eventLabel(e.type)}</b><span className="ml-auto text-ink-dim tabular">{fmtTime(e.ts)}</span></div>
                  <div className="truncate text-xs text-ink-muted">{e.message}</div>
                </div>
              </div>
            ))}
          </div>
          <Popover.Close asChild><Link to="/history" className="block rounded-lg px-2 py-2 text-center text-xs font-semibold text-primary hover:bg-card2">Xem lịch sử</Link></Popover.Close>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function PowerOff() {
  const { user, backendUp, status } = useRobot()
  const toast = useToast()
  if (user?.role !== 'admin') return null
  const busy = !!(status?.online && status?.data?.trip_id != null)
  return (
    <Confirm title="Tắt Raspberry Pi?" confirmText="Tắt Pi" danger
      description={<>Pi sẽ tắt sau vài giây: dashboard, camera và mọi chương trình trên xe dừng hẳn.<br />Muốn bật lại phải <b>rút nguồn rồi cắm lại</b> tại xe. Đợi đèn xanh trên Pi tắt hẳn rồi mới rút nguồn.</>}
      onConfirm={async () => {
        try {
          const r = await api.poweroff()
          toast({ tone: 'warning', title: 'Đang tắt Pi', msg: `Pi tắt sau ${r.delay_s} s. Dashboard sẽ mất kết nối.` })
        } catch (e) {
          toast({ tone: 'danger', title: 'Không tắt được Pi', msg: e instanceof ApiError ? e.message : String(e) })
        }
      }}
      trigger={
        <button disabled={!backendUp || busy} title={busy ? 'Xe đang chạy chuyến — dừng chuyến trước' : 'Tắt Raspberry Pi'}
          className="grid h-10 w-10 place-items-center rounded-lg text-ink-muted hover:bg-danger-soft hover:text-danger disabled:pointer-events-none disabled:opacity-40"
          aria-label="Tắt Pi">
          <Power className="h-5 w-5" />
        </button>
      } />
  )
}

function UserMenu() {
  const { user, setUser } = useRobot()
  return (
    <Popover.Root>
      <Popover.Trigger className="flex items-center gap-2.5 rounded-lg py-1 pl-1 pr-2 hover:bg-card">
        <span className="grid h-9 w-9 place-items-center rounded-full bg-primary"><UserCircle2 className="h-6 w-6 text-white" /></span>
        <span className="text-left leading-tight">
          <span className="block text-sm font-semibold text-ink">{user?.username ?? '—'}</span>
          <span className="block text-[11px] uppercase text-ink-dim">{user?.role ?? ''}</span>
        </span>
        <ChevronDown className="h-4 w-4 text-ink-dim" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Overlay className="fixed inset-0 z-40" />
        <Popover.Content className="fixed right-5 top-16 z-50 w-48 rounded-xl border border-border2 bg-card p-1.5 shadow-2xl">
          <Popover.Title className="sr-only">Tài khoản</Popover.Title>
          <Popover.Description className="sr-only">Menu tài khoản</Popover.Description>
          <button onClick={async () => { await api.logout().catch(() => undefined); setUser(null) }}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-ink-muted hover:bg-card2 hover:text-ink">
            <LogOut className="h-4 w-4" /> Đăng xuất
          </button>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

export function Topbar() {
  const { backendUp } = useRobot()
  return (
    <header className="flex h-[76px] flex-none items-center gap-6 border-b border-border bg-bg/80 px-6 backdrop-blur">
      <div className="leading-tight">
        <h1 className="text-[22px] font-extrabold tracking-wide text-ink">Bảng điều khiển AGV</h1>
        <div className="text-[13px] text-ink-muted">Xe nâng tự hành bám line</div>
      </div>
      <div className="ml-auto flex items-center gap-5">
        <Connection />
        <div className="h-9 w-px bg-border" />
        <Clock />
        <div className="h-9 w-px bg-border" />
        <Notifications />
        <PowerOff />
        <UserMenu />
      </div>
      {!backendUp && (
        <div className="absolute left-1/2 top-[76px] z-30 -translate-x-1/2 rounded-b-lg bg-danger px-4 py-1 text-xs font-semibold text-white">
          <WifiOff className="mr-1.5 inline h-3.5 w-3.5" />Mất kết nối backend — mọi nút điều khiển bị khóa
        </div>
      )}
    </header>
  )
}
