// LAI TAY BANG BAN PHIM (14/12/2026). Giu phim -> xe chay; nha phim / chuyen tab / mat mang -> xe dung (xe tu dung khi lenh
// cu hon 0,3 s). Chi TAB DA BAM "Bat lai tay" moi gui lenh (tranh 2 trinh duyet gianh nhau). Xe tu chan huong co vat (LiDAR).
import { ArrowDown, ArrowDownToLine, ArrowLeft, ArrowRight, ArrowUp, ArrowUpToLine, Keyboard, Power, RotateCcw, RotateCw, Square } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Button, Card, CardHeader, Confirm } from '@/components/ui'
import { DESIGN } from '@/config'
import { useCommand } from '@/hooks/useCommand'
import { useRobot } from '@/hooks/useRobot'
import { api } from '@/services/api'
import { cn } from '@/utils/format'

type Axis = 'fwd' | 'back' | 'left' | 'right' | 'rotl' | 'rotr'
type Speed = 'slow' | 'normal' | 'fast'
const KEYMAP: Record<string, Axis> = {
  w: 'fwd', arrowup: 'fwd', s: 'back', arrowdown: 'back', a: 'left', arrowleft: 'left', d: 'right', arrowright: 'right', q: 'rotl', e: 'rotr',
}
const SPEED_VI: Record<Speed, string> = { slow: 'Chậm (~6 cm/s)', normal: 'Vừa (~13 cm/s)', fast: 'Nhanh (~20 cm/s)' }

function vec(keys: Set<Axis>) {
  const b = (a: Axis) => (keys.has(a) ? 1 : 0)
  return { vx: b('fwd') - b('back'), vy: b('left') - b('right'), wz: b('rotl') - b('rotr') }
}

export function TeleopCard({ className }: { className?: string }) {
  const { status, robotOnline, backendUp } = useRobot()
  const { send, busy } = useCommand()
  const d = status?.data ?? {}
  const active = robotOnline && d.state === 'LAI_TAY'
  const missionBusy = robotOnline && d.trip_id != null && d.state !== 'LAI_TAY'
  const [armed, setArmed] = useState(false)          // tab nay dang lai
  const [speed, setSpeed] = useState<Speed>('slow')
  const [keys, setKeys] = useState<Set<Axis>>(new Set())
  const keysRef = useRef<Set<Axis>>(new Set())
  const speedRef = useRef<Speed>('slow')
  speedRef.current = speed
  const [err, setErr] = useState<string | null>(null)
  const dx = d as Record<string, unknown>
  const liftBusy = active && dx.lift_state === 'BUSY'
  const liftH = typeof dx.lift_height === 'number' ? dx.lift_height : null
  const liftMax = typeof dx.lift_max === 'number' ? dx.lift_max : null
  const liftMsg = active && typeof dx.lift_msg === 'string' && dx.lift_msg ? dx.lift_msg : null
  const lift = (action: 'up' | 'down', amount?: '1s') => {
    update(new Set())                                       // nha het phim: xe phai dung truoc khi nang/ha
    api.teleopLift(action, amount).catch((e) => setErr(String(e?.message ?? e)))
  }
  const det = (d as Record<string, unknown>).detail
  const blockWhy = active && typeof det === 'string' && !['slow', 'normal', 'fast'].includes(det) ? det : null

  const armedRef = useRef(false)
  armedRef.current = armed
  // doi phim -> GUI NGAY (khong cho chu ky 100 ms); chu ky 10 Hz chi de giu lenh con "moi" khi dang giu phim
  const update = useCallback((next: Set<Axis>) => {
    keysRef.current = next
    setKeys(new Set(next))
    if (armedRef.current) api.teleop({ ...vec(next), speed: speedRef.current }).catch(() => undefined)
  }, [])
  const halt = useCallback(() => { update(new Set()); api.teleopStop().catch(() => undefined) }, [update])

  // xe het lai tay (tu tat / STOP / nguoi khac tat) -> tab nay thoi lai. Chi xet SAU KHI da thay xe bao LAI_TAY
  // (vua bam Bat: xe can ~1 s moi bao trang thai)
  const seenActive = useRef(false)
  useEffect(() => {
    if (armed && active) seenActive.current = true
    if (armed && !active && seenActive.current) { setArmed(false); seenActive.current = false; update(new Set()) }
  }, [active, armed, update])

  // gui lenh 10 Hz CHI khi dang giu phim (nha het phim -> gui 1 lenh dung)
  useEffect(() => {
    if (!armed) return
    let wasMoving = false
    const id = window.setInterval(() => {
      const v = vec(keysRef.current)
      const moving = v.vx !== 0 || v.vy !== 0 || v.wz !== 0
      if (moving || wasMoving) {
        api.teleop({ ...v, speed: speedRef.current }).then(() => setErr(null)).catch((e) => setErr(String(e?.message ?? e)))
      }
      wasMoving = moving
    }, 100)
    return () => window.clearInterval(id)
  }, [armed])

  // ban phim
  useEffect(() => {
    if (!armed) return
    const typing = (t: EventTarget | null) => t instanceof HTMLElement && /INPUT|TEXTAREA|SELECT/.test(t.tagName)
    const down = (e: KeyboardEvent) => {
      if (typing(e.target) || e.ctrlKey || e.metaKey || e.altKey) return
      const k = e.key.toLowerCase()
      if (k === ' ') { e.preventDefault(); halt(); return }
      if (k === '1' || k === '2' || k === '3') { setSpeed((['slow', 'normal', 'fast'] as Speed[])[Number(k) - 1]); return }
      const a = KEYMAP[k]
      if (!a) return
      e.preventDefault()
      if (!keysRef.current.has(a)) { const n = new Set(keysRef.current); n.add(a); update(n) }
    }
    const up = (e: KeyboardEvent) => {
      const a = KEYMAP[e.key.toLowerCase()]
      if (a && keysRef.current.has(a)) { const n = new Set(keysRef.current); n.delete(a); update(n) }
    }
    const lost = () => halt()                                  // roi tab / mat focus -> dung
    const vis = () => { if (document.hidden) halt() }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', lost)
    document.addEventListener('visibilitychange', vis)
    return () => {
      window.removeEventListener('keydown', down); window.removeEventListener('keyup', up)
      window.removeEventListener('blur', lost); document.removeEventListener('visibilitychange', vis)
    }
  }, [armed, halt, update])

  const start = async () => {
    seenActive.current = false
    if (active) { setArmed(true); return }                // da bat (tab/may khac): nhan lai o tab nay
    const r = await send('TELEOP_START')
    if (r && (r.status === 'ACCEPTED' || r.status === 'DONE')) setArmed(true)
  }
  const stop = async () => { halt(); setArmed(false); await send('TELEOP_STOP') }

  // nut giu tren man hinh (cam ung)
  const hold = (a: Axis) => ({
    onPointerDown: (e: React.PointerEvent) => { e.currentTarget.setPointerCapture(e.pointerId); const n = new Set(keysRef.current); n.add(a); update(n) },
    onPointerUp: () => { const n = new Set(keysRef.current); n.delete(a); update(n) },
    onPointerCancel: () => halt(),
  })
  const Key = ({ a, k, icon }: { a: Axis; k: string; icon: ReactNode }) => (
    <button type="button" disabled={!armed} {...hold(a)}
      className={cn('flex h-14 w-14 select-none flex-col items-center justify-center rounded-lg border text-[11px] font-bold transition',
        keys.has(a) ? 'border-primary bg-primary text-white' : 'border-border2 bg-card2 text-ink-muted', !armed && 'opacity-40')}>
      {icon}<span>{k}</span>
    </button>
  )

  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader icon={<Keyboard />} title="Lái tay bằng bàn phím"
        right={active ? <span className="text-xs font-semibold text-success">● Đang bật{armed ? ' (tab này đang lái)' : ''}</span> : null} />
      <div className="flex flex-1 flex-wrap items-center gap-6 px-4 pb-4">
        <div className="grid grid-cols-3 gap-1.5">
          <Key a="rotl" k="Q" icon={<RotateCcw className="h-4 w-4" />} />
          <Key a="fwd" k="W ↑" icon={<ArrowUp className="h-4 w-4" />} />
          <Key a="rotr" k="E" icon={<RotateCw className="h-4 w-4" />} />
          <Key a="left" k="A ←" icon={<ArrowLeft className="h-4 w-4" />} />
          <Key a="back" k="S ↓" icon={<ArrowDown className="h-4 w-4" />} />
          <Key a="right" k="D →" icon={<ArrowRight className="h-4 w-4" />} />
        </div>
        <div className="min-w-[240px] flex-1 space-y-2.5 text-sm">
          <div className="flex flex-wrap gap-1.5">
            {(['slow', 'normal', 'fast'] as Speed[]).map((s, i) => (
              <button key={s} type="button" onClick={() => setSpeed(s)}
                className={cn('rounded-md border px-2.5 py-1 text-xs font-semibold', speed === s ? 'border-primary bg-primary-soft text-primary' : 'border-border2 text-ink-muted')}>
                {i + 1}. {SPEED_VI[s]}
              </button>
            ))}
          </div>
          <div className="text-xs text-ink-dim">
            <b>Giữ phím</b> để chạy, nhả là dừng. W/S tiến–lùi, A/D sang ngang, Q/E xoay, <b>Space</b> dừng, 1/2/3 đổi tốc độ.
            Lùi luôn ở mức chậm (LiDAR không thấy phía sau). Xe tự chặn hướng có vật cản. Rời tab hoặc mất mạng thì xe dừng.
          </div>
          {blockWhy && <div className="text-xs font-semibold text-warning">Xe chặn: {blockWhy}</div>}
          {err && <div className="text-xs text-danger">Lỗi gửi lệnh: {err}</div>}
          {armed && (
            <div className="space-y-1.5 rounded-lg border border-border bg-bg/30 p-2.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-ink-muted">
                Càng nâng: <span className="tabular text-ink">{liftH ?? '—'}{liftMax != null ? ` / ${liftMax}` : ''} bước</span>
                {liftBusy && <span className="text-warning">● đang chạy — khóa lái</span>}
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Confirm title="Nâng hàng (chuẩn)?" confirmText="Nâng"
                  description={<>Xe dừng hẳn rồi nâng 1 lần chuẩn. Trong lúc nâng không lái được. {DESIGN.verifiedLiftKg != null && <b className="text-warning">Chỉ nâng tối đa {DESIGN.verifiedLiftKg} kg.</b>}</>}
                  onConfirm={() => lift('up')}
                  trigger={<Button size="sm" variant="secondary" disabled={liftBusy}><ArrowUpToLine className="h-4 w-4" /> Nâng chuẩn</Button>} />
                <Confirm title="Hạ về đáy?" confirmText="Hạ" description="Xe dừng hẳn rồi hạ càng về đáy (theo số bước đã nâng)."
                  onConfirm={() => lift('down')}
                  trigger={<Button size="sm" variant="secondary" disabled={liftBusy || liftH === 0}><ArrowDownToLine className="h-4 w-4" /> Hạ về đáy</Button>} />
                <Button size="sm" variant="ghost" disabled={liftBusy} onClick={() => lift('up', '1s')} title="Nâng thêm 1 giây">+1 s</Button>
                <Button size="sm" variant="ghost" disabled={liftBusy || liftH === 0} onClick={() => lift('down', '1s')} title="Hạ 1 giây">−1 s</Button>
              </div>
              {liftMsg && <div className="text-[11px] text-ink-dim">{liftMsg}</div>}
            </div>
          )}
          <div className="flex gap-2">
            {!armed ? (
              <Button variant="primary" disabled={!backendUp || !robotOnline || missionBusy || !!busy} loading={busy === 'TELEOP_START'} onClick={start}
                title={missionBusy ? 'Xe đang chạy nhiệm vụ' : ''}>
                <Power className="h-4 w-4" /> Bật lái tay
              </Button>
            ) : (
              <>
                <Button variant="danger" onClick={halt}><Square className="h-4 w-4 fill-current" /> Dừng</Button>
                <Button variant="secondary" loading={busy === 'TELEOP_STOP'} onClick={stop}><Power className="h-4 w-4" /> Tắt lái tay</Button>
              </>
            )}
          </div>
          {active && !armed && <div className="text-xs text-ink-dim">Lái tay đang bật (tab/máy khác). Bấm „Bật lái tay" để lái từ tab này — chỉ nên lái từ 1 nơi.</div>}
        </div>
      </div>
    </Card>
  )
}
