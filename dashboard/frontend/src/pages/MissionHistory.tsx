import { Download, Search, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PageTitle } from '@/components/layout/AppLayout'
import { Badge, Button, Card, CardHeader, Dot, Empty, ErrorNote } from '@/components/ui'
import { usePoll } from '@/hooks/useRobot'
import { api } from '@/services/api'
import type { Order } from '@/types/robot'
import { eventLabel, fmtDateTime, fmtDuration, fmtTime, ORDER_VI, orderTone, severityTone } from '@/utils/format'

const inputCls = 'h-10 rounded-lg border border-border2 bg-card2 px-3 text-sm text-ink outline-none focus:border-primary'

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error } = usePoll(() => api.order(id), 0, [id])
  return (
    <Card className="xl:col-span-4">
      <CardHeader title={`Đơn ${id}`} right={<button onClick={onClose} className="text-ink-dim hover:text-ink" aria-label="Đóng"><X className="h-4 w-4" /></button>} />
      <div className="space-y-4 px-4 pb-4">
        {error && <ErrorNote msg={error} />}
        {data && (
          <>
            <div className="grid grid-cols-2 gap-2 text-sm">
              <div><div className="text-xs text-ink-dim">Trạng thái</div><Badge tone={orderTone(String(data.order.status))}>{ORDER_VI[String(data.order.status)] ?? data.order.status}</Badge></div>
              <div><div className="text-xs text-ink-dim">Thời gian</div><b className="tabular">{fmtDuration(data.order.duration_s)}</b></div>
              <div><div className="text-xs text-ink-dim">Khu giao</div><b>{data.order.zone ?? '—'}</b></div>
              <div><div className="text-xs text-ink-dim">Mã QR</div><b>{data.order.qr_code ?? '—'}</b></div>
            </div>
            {data.order.photo_path && <img src={api.photoUrl(data.order.photo_path)} alt="Ảnh thùng hàng" className="w-full rounded-lg border border-border" />}
            <div>
              <div className="mb-1.5 text-xs font-semibold text-ink-muted">Các bước</div>
              <ul className="space-y-1 text-sm">{data.steps.map((s) => <li key={s.id} className="flex gap-2"><span className="w-16 text-ink-dim tabular">{fmtTime(s.ts)}</span><b>{s.step}</b><span className="truncate text-ink-muted">{s.detail}</span></li>)}</ul>
            </div>
            <div>
              <div className="mb-1.5 text-xs font-semibold text-ink-muted">Sự kiện trong chuyến</div>
              {!data.events.length ? <div className="text-sm text-ink-dim">Không có</div> : (
                <ul className="max-h-60 space-y-1 overflow-auto text-sm">{data.events.map((e) => (
                  <li key={e.id} className="flex items-start gap-2"><Dot tone={severityTone(e.severity)} className="mt-1.5" /><span className="w-16 text-ink-dim tabular">{fmtTime(e.ts)}</span><span><b>{eventLabel(e.type)}</b> <span className="text-ink-muted">{e.message}</span></span></li>))}</ul>
              )}
            </div>
          </>
        )}
      </div>
    </Card>
  )
}

export default function MissionHistory() {
  const [q, setQ] = useState('')
  const [st, setSt] = useState('')
  const [day, setDay] = useState('')
  const [sel, setSel] = useState<string | null>(null)
  const [tab, setTab] = useState<'orders' | 'events'>('orders')
  const orders = usePoll(() => api.orders({ limit: 1000, status: st || undefined }), 10000, [st])
  const events = usePoll(() => api.events({ limit: 300 }), 10000)
  const list = useMemo(() => (orders.data ?? []).filter((o: Order) => {
    if (q && !`${o.order_id} ${o.zone ?? ''} ${o.qr_code ?? ''}`.toLowerCase().includes(q.toLowerCase())) return false
    if (day && new Date(o.created_ts * 1000).toISOString().slice(0, 10) !== day) return false
    return true
  }), [orders.data, q, day])
  const from = day ? new Date(day).getTime() / 1000 : undefined
  const to = from ? from + 86400 : undefined

  return (
    <div>
      <PageTitle title="Lịch sử" sub="Lịch sử nhiệm vụ và sự kiện (SQLite trên Pi)"
        right={<>
          <Button asChild size="sm"><a href={api.exportCsvUrl('orders', from, to)}><Download className="h-4 w-4" /> Đơn hàng CSV</a></Button>
          <Button asChild size="sm"><a href={api.exportCsvUrl('events', from, to)}><Download className="h-4 w-4" /> Sự kiện CSV</a></Button>
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg border border-border bg-card p-1">
          {(['orders', 'events'] as const).map((t) => <button key={t} onClick={() => setTab(t)} className={`rounded-md px-3 py-1.5 text-sm font-semibold ${tab === t ? 'bg-primary text-white' : 'text-ink-muted'}`}>{t === 'orders' ? 'Nhiệm vụ' : 'Sự kiện'}</button>)}
        </div>
        <div className="relative"><Search className="absolute left-3 top-3 h-4 w-4 text-ink-dim" /><input className={`${inputCls} w-64 pl-9`} placeholder="Tìm mã đơn, khu, QR…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select className={inputCls} value={st} onChange={(e) => setSt(e.target.value)}><option value="">Mọi trạng thái</option>{Object.entries(ORDER_VI).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input type="date" className={inputCls} value={day} onChange={(e) => setDay(e.target.value)} />
      </div>
      <div className="grid gap-4 xl:grid-cols-12">
        <Card className={sel ? 'xl:col-span-8' : 'xl:col-span-12'}>
          <div className="overflow-x-auto p-2">
            {tab === 'orders' ? (
              orders.error ? <div className="p-3"><ErrorNote msg={orders.error} /></div> : !list.length ? <Empty title={orders.loading ? 'Đang tải…' : 'Không có nhiệm vụ nào'} /> : (
                <table className="w-full text-sm">
                  <thead><tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-ink-dim">
                    <th className="px-3 py-2.5">Mission ID</th><th className="px-3">Bắt đầu</th><th className="px-3">Kết thúc</th><th className="px-3">Pickup</th><th className="px-3">Delivery</th><th className="px-3">Loại</th><th className="px-3">Thời gian</th><th className="px-3">Kết quả</th></tr></thead>
                  <tbody>{list.map((o) => (
                    <tr key={o.order_id} onClick={() => setSel(o.order_id)} className={`cursor-pointer border-b border-border/60 hover:bg-card2 ${sel === o.order_id ? 'bg-primary-soft' : ''}`}>
                      <td className="px-3 py-2.5 font-semibold">{o.order_id}</td><td className="px-3 text-ink-muted tabular">{fmtDateTime(o.created_ts)}</td>
                      <td className="px-3 text-ink-muted tabular">{fmtDateTime(o.delivered_ts)}</td><td className="px-3">{o.picked_ts ? 'PICKUP' : '—'}</td>
                      <td className="px-3">{o.zone ?? '—'}</td><td className="px-3">{o.cargo_type ?? '—'}</td><td className="px-3 tabular">{fmtDuration(o.duration_s)}</td>
                      <td className="px-3"><Badge tone={orderTone(String(o.status))}>{ORDER_VI[String(o.status)] ?? o.status}</Badge></td>
                    </tr>))}</tbody>
                </table>
              )
            ) : (
              !events.data?.length ? <Empty title="Chưa có sự kiện" /> : (
                <table className="w-full text-sm">
                  <thead><tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-ink-dim"><th className="px-3 py-2.5">Thời gian</th><th className="px-3">Mức</th><th className="px-3">Loại</th><th className="px-3">Mô tả</th><th className="px-3">Đơn</th></tr></thead>
                  <tbody>{events.data.filter((e) => !q || `${e.type} ${e.message}`.toLowerCase().includes(q.toLowerCase())).map((e) => (
                    <tr key={e.id} className="border-b border-border/60"><td className="px-3 py-2 text-ink-muted tabular">{fmtDateTime(e.ts)}</td>
                      <td className="px-3"><Badge tone={severityTone(e.severity)}>{e.severity}</Badge></td><td className="px-3 font-semibold">{eventLabel(e.type)}</td>
                      <td className="px-3 text-ink-muted">{e.message}</td><td className="px-3">{e.order_id ?? ''}</td></tr>))}</tbody>
                </table>
              )
            )}
          </div>
        </Card>
        {sel && tab === 'orders' && <Detail id={sel} onClose={() => setSel(null)} />}
      </div>
    </div>
  )
}
