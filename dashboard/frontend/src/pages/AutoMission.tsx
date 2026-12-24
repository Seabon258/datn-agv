import { Home, ListOrdered, MapPin, Package, PackageCheck, Pause, Play, PlusCircle, QrCode, Square, StepForward } from 'lucide-react'
import { useState } from 'react'
import { PageTitle } from '@/components/layout/AppLayout'
import { MissionProgress } from '@/components/dashboard/MissionProgress'
import { useControlGate } from '@/components/controls/ControlPad'
import { Badge, Button, Card, CardHeader, Confirm, Empty, ErrorNote } from '@/components/ui'
import { DESIGN } from '@/config'
import { useCommand } from '@/hooks/useCommand'
import { useStations } from '@/hooks/useMission'
import { usePoll } from '@/hooks/useRobot'
import { api } from '@/services/api'
import { fmtDateTime, fmtDuration, ORDER_VI, orderTone } from '@/utils/format'

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block"><span className="mb-1.5 block text-xs font-semibold text-ink-muted">{label}</span>{children}</label>
}
const selectCls = 'h-11 w-full rounded-lg border border-border2 bg-card2 px-3 text-sm text-ink outline-none focus:border-primary disabled:opacity-60'

export default function AutoMission() {
  const { data: st, error } = useStations()
  const { canCommand, reason, moving, d } = useControlGate()
  const { send, busy } = useCommand()
  const [cargo, setCargo] = useState('')
  const [home, setHome] = useState(true)
  const [noLift, setNoLift] = useState(false)
  const [source, setSource] = useState<'pickup' | 'manual'>('pickup')
  const waitingCargo = d.state === 'CHO_HANG'
  const waitingUnload = d.state === 'CHO_LAY_HANG'
  const orders = usePoll(() => api.orders({ limit: 30 }), 5000)
  const cam2 = usePoll(() => api.cam2(), 2000)
  const qr = cam2.data?.qr
  const qrType = qr && qr.cargo_type != null && Date.now() / 1000 - qr.ts < 30 ? String(qr.cargo_type) : null

  const pickup = st?.stations.find((s) => s.action === 'LIFT_UP')?.name ?? 'PICKUP'
  // ban do co tram khu thu cong (action WAIT_CARGO, sa ban xuong ca): xe tu CHAY toi quay, khong nang
  const counter = st?.stations.find((s) => s.action === 'WAIT_CARGO')?.name ?? null
  const routing = st?.cargo_routing ?? {}
  const zone = cargo ? routing[cargo] : null
  const startBlocked = !canCommand || moving || !cargo
  const active = (orders.data ?? []).filter((o) => ['PENDING', 'PICKING', 'DELIVERING'].includes(String(o.status)))

  return (
    <div>
      <PageTitle title="Nhiệm vụ" sub="Tạo và chạy nhiệm vụ vận chuyển" />
      <div className="grid gap-4 xl:grid-cols-12">
        <Card className="xl:col-span-5">
          <CardHeader icon={<PlusCircle />} title="Tạo nhiệm vụ" />
          <div className="space-y-4 px-4 pb-4">
            {error && <ErrorNote msg={`Không đọc được trạm: ${error}`} />}
            <Field label="Nguồn hàng">
              <select className={selectCls} value={source} onChange={(e) => setSource(e.target.value as 'pickup' | 'manual')}>
                <option value="pickup">Khu lấy hàng tự động ({pickup}) — xe tự vào, xoay, nâng</option>
                <option value="manual">{counter ? `Khu thủ công (${counter}) — xe tới quầy, người đặt hàng lên xe` : 'Khu thủ công — người đặt hàng lên xe tại chỗ'}</option>
              </select>
            </Field>
            <Field label="Loại hàng">
              <div className="flex gap-2">
                <select className={selectCls} value={cargo} onChange={(e) => setCargo(e.target.value)}>
                  <option value="">— chọn loại hàng —</option>
                  {Object.entries(routing).map(([t, z]) => <option key={t} value={t}>Loại {t} → {z}</option>)}
                </select>
                <Button type="button" className="h-11 flex-none" disabled={!qrType || !(qrType in routing)} onClick={() => qrType && setCargo(qrType)}
                  title="Loại hàng Camera 2 vừa đọc từ mã QR trên thùng (trong 30 s gần nhất)">
                  <QrCode className="h-4 w-4" />{qrType ? `QR: loại ${qrType}` : 'Chưa đọc QR'}
                </Button>
              </div>
            </Field>
            <Field label="Kho giao">
              <div className="flex h-11 items-center gap-2 rounded-lg border border-border bg-bg/40 px-3 text-sm">
                <MapPin className="h-4 w-4 text-warning" />{zone ?? <span className="text-ink-dim">tự chọn theo loại hàng</span>}
              </div>
            </Field>
            <div className="space-y-2 rounded-lg border border-border bg-bg/30 p-3 text-sm">
              <label className="flex cursor-pointer items-center gap-2.5"><input type="checkbox" checked={home} onChange={(e) => setHome(e.target.checked)} className="h-4 w-4 accent-primary" />Tự động về HOME sau khi giao</label>
              <label className="flex cursor-pointer items-center gap-2.5"><input type="checkbox" checked={noLift} onChange={(e) => setNoLift(e.target.checked)} className="h-4 w-4 accent-primary" />Không nâng/hạ thật (thử lộ trình)</label>
            </div>
            <div className="rounded-lg border border-warning/30 bg-warning-soft p-3 text-xs text-warning">
              Khu lấy hàng tự động (PICKUP): xe <b>nâng</b> tối đa {DESIGN.verifiedLiftKg == null ? <b>CHƯA được kiểm chứng</b> : <b>{DESIGN.verifiedLiftKg} kg</b>}. Hàng nặng hơn (khung xe chịu tối đa <b>{DESIGN.maxPayloadKg} kg</b>) phải đặt lên xe tại khu thủ công. Đặt hàng đúng tâm tấm nâng; xe chưa có cảm biến khối lượng.
            </div>
            <Confirm title="Bắt đầu nhiệm vụ?" confirmText="START"
              description={source === 'manual' && counter
                ? <>Lộ trình: <b>{counter} → {zone}{home ? ' → HOME' : ''}</b>.<br />Xe <b>CHẠY</b> tới quầy {counter}, quay đầu rồi <b>ĐỨNG CHỜ</b>. Đặt hàng lên thân xe (xe <b>không nâng</b>), đứng ra rồi bấm <b>„Đã đặt hàng xong"</b>. Tới {zone} xe chờ người lấy hàng và bấm <b>„Đã lấy hàng"</b>.</>
                : source === 'manual'
                ? <>Khu thủ công → <b>{zone}{home ? ' → HOME' : ''}</b>{noLift ? ' (không nâng thật)' : ''}.<br />Xe <b>ĐỨNG CHỜ</b> tại chỗ. Đặt hàng lên xe, đứng ra rồi bấm <b>„Đã đặt hàng xong"</b> — xe kiểm tra xung quanh trống mới nâng và chạy.</>
                : <>Lộ trình: <b>{pickup} → {zone}{home ? ' → HOME' : ''}</b>{noLift ? ' (không nâng thật)' : ''}.<br />Xe sẽ <b>CHẠY</b>. Kiểm tra đường đi trống và hàng đã sẵn sàng. Xe tự kiểm tra an toàn và có thể từ chối.</>}
              onConfirm={() => send('START', { cargo_type: Number(cargo), return_home: home, no_lift: noLift, source })}
              trigger={<Button variant="primary" size="lg" className="w-full" disabled={startBlocked} loading={busy === 'START'}><Play className="h-4 w-4" /> BẮT ĐẦU</Button>} />
            {(reason || moving) && !waitingCargo && !waitingUnload && <div className="text-center text-xs text-ink-dim">{reason ?? 'Xe đang chạy nhiệm vụ khác'}</div>}
            {waitingCargo && (
              <div className="space-y-2 rounded-lg border border-warning/40 bg-warning-soft p-3">
                <div className="text-sm font-semibold text-warning">Xe đang chờ đặt hàng</div>
                <Confirm title="Đã đặt hàng xong?" confirmText="Đã đặt xong"
                  description={<>Hàng đã nằm chắc trên xe và <b>mọi người đã đứng ra xa xe</b>? Xe sẽ kiểm tra xung quanh bằng LiDAR (phía sau xe LiDAR không thấy){counter ? '' : ', rồi NÂNG'} rồi <b>CHẠY</b>.</>}
                  onConfirm={() => send('CARGO_LOADED')}
                  trigger={<Button variant="primary" size="lg" className="w-full" disabled={!canCommand} loading={busy === 'CARGO_LOADED'}><Package className="h-4 w-4" /> Đã đặt hàng xong</Button>} />
              </div>
            )}
            {waitingUnload && (
              <div className="space-y-2 rounded-lg border border-warning/40 bg-warning-soft p-3">
                <div className="text-sm font-semibold text-warning">Xe đã tới kho — chờ lấy hàng</div>
                <Confirm title="Đã lấy hàng khỏi xe?" confirmText="Đã lấy hàng"
                  description={<>Hàng đã được lấy khỏi xe và <b>mọi người đã đứng ra xa xe</b>? Xe kiểm tra xung quanh bằng LiDAR rồi <b>LÙI</b> ra và <b>CHẠY</b> tiếp.</>}
                  onConfirm={() => send('CARGO_UNLOADED')}
                  trigger={<Button variant="primary" size="lg" className="w-full" disabled={!canCommand} loading={busy === 'CARGO_UNLOADED'}><PackageCheck className="h-4 w-4" /> Đã lấy hàng</Button>} />
              </div>
            )}
          </div>
        </Card>

        <div className="space-y-4 xl:col-span-7">
          <MissionProgress className="min-h-[300px]" />
          <Card>
            <CardHeader icon={<StepForward />} title="Điều khiển" />
            <div className="grid grid-cols-2 gap-2 px-4 pb-4">
              <Button onClick={() => send('PAUSE')} disabled={!canCommand || !moving} loading={busy === 'PAUSE'}><Pause className="h-4 w-4" /> Tạm dừng</Button>
              <Button onClick={() => send('RESUME')} disabled={!canCommand} loading={busy === 'RESUME'}><Play className="h-4 w-4" /> Chạy tiếp</Button>
              <Confirm danger title="Hủy nhiệm vụ?" confirmText="Hủy & dừng" description="Gửi STOP: xe dừng ngay, nhiệm vụ bị hủy. Phải xóa lỗi (reset) trước khi chạy lại."
                onConfirm={() => send('STOP')} trigger={<Button variant="outlineDanger" disabled={!moving}><Square className="h-4 w-4" /> Hủy</Button>} />
              <Confirm title="Về HOME?" confirmText="Về HOME" description="Xe tự chạy về HOME (không ghé PICKUP)."
                onConfirm={() => send('GO_HOME')} trigger={<Button disabled={!canCommand || moving}><Home className="h-4 w-4" /> Về HOME</Button>} />
            </div>
          </Card>
        </div>

        <Card className="xl:col-span-12">
          <CardHeader icon={<ListOrdered />} title="Đơn gần đây" right={<span>xe nhận 1 nhiệm vụ mỗi lần</span>} />
          <div className="overflow-x-auto px-4 pb-4">
            {!orders.data?.length ? <Empty title={orders.error ? 'Không tải được đơn hàng' : 'Chưa có đơn hàng'} hint={orders.error ?? undefined} /> : (
              <table className="w-full text-sm">
                <thead><tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-ink-dim">
                  <th className="py-2 pr-3">Mã đơn</th><th className="pr-3">Tạo lúc</th><th className="pr-3">Loại</th><th className="pr-3">Khu giao</th><th className="pr-3">Thời gian</th><th>Trạng thái</th></tr></thead>
                <tbody>
                  {[...active, ...(orders.data ?? []).filter((o) => !active.includes(o))].slice(0, 12).map((o) => (
                    <tr key={o.order_id} className="border-b border-border/60">
                      <td className="py-2 pr-3 font-semibold">{o.order_id}</td><td className="pr-3 text-ink-muted tabular">{fmtDateTime(o.created_ts)}</td>
                      <td className="pr-3">{o.cargo_type ?? '—'}</td><td className="pr-3">{o.zone ?? '—'}</td><td className="pr-3 tabular">{fmtDuration(o.duration_s)}</td>
                      <td><Badge tone={orderTone(String(o.status))}>{ORDER_VI[String(o.status)] ?? o.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}
