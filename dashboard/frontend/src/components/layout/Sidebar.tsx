import { motion } from 'framer-motion'
import { Bot, Gamepad2, History, LayoutDashboard, Map as MapIcon, OctagonAlert, Play } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { Confirm } from '@/components/ui'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import { cn } from '@/utils/format'

export const NAV = [
  { to: '/', label: 'Tổng quan', vi: 'Tổng quan', icon: LayoutDashboard },
  { to: '/mission', label: 'Nhiệm vụ', vi: 'Tạo và chạy nhiệm vụ', icon: Play },
  { to: '/teleop', label: 'Lái tay', vi: 'Điều khiển bằng bàn phím, nâng/hạ', icon: Gamepad2 },
  { to: '/history', label: 'Lịch sử', vi: 'Lịch sử nhiệm vụ / sự kiện', icon: History },
  { to: '/map', label: 'Sơ đồ kho', vi: 'Trạm, ngã rẽ, in mã ArUco', icon: MapIcon },
]

export function EmergencyStop({ compact = false }: { compact?: boolean }) {
  const { send, busy } = useCommand()
  const { backendUp } = useRobot()
  return (
    <Confirm
      danger
      title="DỪNG KHẨN CẤP?"
      confirmText="DỪNG NGAY"
      description={<>Gửi lệnh <b>STOP</b> tới xe: dừng bánh và cơ cấu nâng, chốt trạng thái dừng cho tới khi xóa lỗi.
        <br /><span className="text-warning">Nút này không thay thế nút dừng khẩn phần cứng trên xe.</span>
        {!backendUp && <><br /><b className="text-danger">Backend đang mất kết nối — lệnh có thể không tới được xe.</b></>}</>}
      onConfirm={() => send('STOP')}
      trigger={
        <button
          className={cn(
            'group flex w-full items-center justify-center gap-3 rounded-xl border-2 border-danger/70 bg-danger-soft font-extrabold tracking-wider text-danger',
            'transition-colors hover:bg-danger hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-danger',
            compact ? 'h-10 px-4 text-sm' : 'flex-col py-5 text-base',
          )}
          aria-label="Emergency stop"
        >
          <OctagonAlert className={cn(compact ? 'h-5 w-5' : 'h-9 w-9', busy === 'STOP' && 'animate-pulse')} />
          <span className="leading-tight">DỪNG<br className={compact ? 'hidden' : ''} /> KHẨN</span>
        </button>
      }
    />
  )
}

export function Sidebar() {
  return (
    <aside className="flex h-full w-[232px] flex-none flex-col border-r border-border bg-sidebar">
      <div className="flex items-center gap-3 px-5 pb-6 pt-5">
        <div className="grid h-11 w-11 place-items-center rounded-xl bg-primary">
          <Bot className="h-6 w-6 text-white" />
        </div>
        <div className="leading-tight">
          <div className="text-[15px] font-extrabold tracking-wide text-ink">AGV FORKLIFT</div>
          <div className="text-[11px] font-medium text-ink-dim">Kho thông minh</div>
        </div>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {NAV.map(({ to, label, vi, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} title={vi}
            className={({ isActive }) => cn(
              'relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14px] font-medium transition-colors',
              isActive ? 'text-white' : 'text-ink-muted hover:bg-card hover:text-ink',
            )}>
            {({ isActive }) => (
              <>
                {isActive && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-lg bg-primary shadow-glow" transition={{ type: 'spring', stiffness: 500, damping: 40 }} />}
                <Icon className="relative h-[18px] w-[18px]" />
                <span className="relative">{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="p-4"><EmergencyStop /></div>
    </aside>
  )
}
