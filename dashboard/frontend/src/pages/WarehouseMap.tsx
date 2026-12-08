// So do kho: moi kho bo tri khac nhau -> khai bao tram, nga re (re trai/thang/phai theo tram dich), ma re, roi IN MA.
// Luu = ghi station_map.yaml cua xe (chi admin, xe khong chay chuyen, backend kiem tra bang CHINH bo kiem tra cua xe).
import { AlertTriangle, CheckCircle2, CornerUpLeft, GitFork, History, MapPin, Plus, Printer, RotateCcw, Save, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { PageTitle } from '@/components/layout/AppLayout'
import { useToast } from '@/components/common/Toast'
import { Badge, Button, Card, CardHeader, Confirm, ErrorNote, Skeleton } from '@/components/ui'
import { ApiError, api } from '@/services/api'
import type { Dir, MapCheck, MapJunction, MapResponse, MapStation, StationMap } from '@/types/robot'
import { markerSvg } from '@/utils/aruco'
import { cn, fmtDateTime } from '@/utils/format'
import {
  ACTION_VI, clientProblems, freeIn, junctionArms, markerLabels, preFor, printHtml, removeStation,
  renameStation, setPre, setStationId, withCargoRouting,
} from '@/utils/warehouseMap'

const inp = 'h-9 w-full rounded-md border border-border2 bg-card2 px-2 text-sm text-ink outline-none focus:border-primary disabled:opacity-60'
const th = 'py-2 pr-2 text-left text-[11px] font-semibold uppercase tracking-wider text-ink-dim'
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T
const num = (v: string) => (v === '' ? undefined : Number(v))

export default function WarehouseMap() {
  const toast = useToast()
  const [srv, setSrv] = useState<MapResponse | null>(null)
  const [m, setM] = useState<StationMap | null>(null)
  const [chk, setChk] = useState<MapCheck | null>(null)
  const [loadErr, setLoadErr] = useState<string | null>(null)
  const [saveProblems, setSaveProblems] = useState<string[]>([])
  const [saving, setSaving] = useState(false)
  const [showYaml, setShowYaml] = useState(false)

  const load = useCallback(() => {
    api.map().then((r) => { setSrv(r); setM(clone(r.map)); setChk(r); setLoadErr(null); setSaveProblems([]) })
      .catch((e: Error) => setLoadErr(e.message))
  }, [])
  useEffect(load, [load])

  const edit = !!srv?.can_edit
  const dirty = useMemo(() => !!m && !!srv && JSON.stringify(withCargoRouting(m)) !== JSON.stringify(withCargoRouting(srv.map)), [m, srv])
  const local = useMemo(() => (m ? clientProblems(m) : []), [m])

  // kiem tra phia backend (bo kiem tra cua xe) sau moi thay doi, tre 500 ms
  useEffect(() => {
    if (!m || !dirty) return
    const t = setTimeout(() => { api.checkMap(withCargoRouting(m)).then(setChk).catch(() => { /* giu ket qua cu */ }) }, 500)
    return () => clearTimeout(t)
  }, [m, dirty])

  if (loadErr) return <div><PageTitle title="Sơ đồ kho" /><ErrorNote msg={`Không đọc được bảng mã của xe: ${loadErr}`} /></div>
  if (!m || !srv || !chk) return <Skeleton className="h-96 w-full" />

  const problems = [...local, ...chk.problems]
  const up = (f: (n: StationMap) => StationMap | void) => setM((cur) => { const n = clone(cur as StationMap); return f(n) ?? n })
  const sizeMm = Math.round((m.placement?.marker_size_m ?? 0.05) * 1000)

  const save = async () => {
    setSaving(true)
    try {
      const r = await api.saveMap(withCargoRouting(m), srv.mtime)
      toast({ tone: 'success', title: 'Đã lưu sơ đồ kho lên xe', msg: `Áp dụng từ chuyến sau. Bản cũ: ${r.backup ?? '—'}` })
      load()
    } catch (e) {
      const d = e instanceof ApiError ? (e.detail as { problems?: string[] } | undefined) : undefined
      setSaveProblems(d?.problems ?? [])
      toast({ tone: 'danger', title: 'Chưa lưu', msg: (e as Error).message })
    } finally { setSaving(false) }
  }

  return (
    <div className="space-y-4">
      <PageTitle title="Sơ đồ kho" sub="Mỗi kho bố trí khác nhau: khai báo trạm, ngã rẽ, hướng đi theo khu rồi in mã ArUco để dán"
        right={<>
          {dirty && <Button variant="ghost" onClick={() => { setM(clone(srv.map)); setChk(srv); setSaveProblems([]) }}><RotateCcw className="h-4 w-4" /> Bỏ thay đổi</Button>}
          {edit && <Confirm title="Lưu sơ đồ kho lên xe?" confirmText="Lưu"
            description={<>Ghi đè <code>{srv.path}</code> (bản cũ được sao lưu). Xe dùng bảng mã mới <b>từ chuyến sau</b>.
              <br />Nhớ <b>in và dán lại</b> các mã đã thay đổi trên sa bàn.</>}
            onConfirm={save}
            trigger={<Button variant="primary" disabled={!dirty || problems.length > 0 || srv.robot_busy} loading={saving}><Save className="h-4 w-4" /> Lưu lên xe</Button>} />}
        </>} />

      <StatusBar srv={srv} problems={problems} warnings={chk.warnings} dirty={dirty} saveProblems={saveProblems} />

      {/* ------------------------------------------------------------- TRAM */}
      <Card>
        <CardHeader icon={<MapPin />} title="Trạm (mã 0–9) và mã báo trước (= ID trạm + 10)"
          right={edit && <Button size="sm" disabled={!freeIn(m, 'station').length} onClick={() => up((n) => {
            const id = freeIn(n, 'station')[0]
            n.stations.push({ id, name: `ZONE_${id}`, action: 'LIFT_DOWN', after_back_mm: 300 })
            return setPre(n, id, true)
          })}><Plus className="h-4 w-4" /> Thêm trạm</Button>} />
        <div className="overflow-x-auto px-4 pb-4">
          <table className="w-full min-w-[980px] text-sm">
            <thead><tr className="border-b border-border">
              <th className={th}>Mã</th><th className={th}>Tên</th><th className={th}>Loại trạm</th><th className={th}>Loại hàng</th>
              <th className={th} title="Xoay 180° tại chỗ trước khi nâng/hạ">Quay đầu trước</th>
              <th className={th} title="Chạy thêm sau khi mã trạm xuống 80% ảnh">Chạy thêm (mm)</th>
              <th className={th} title="Hạ/nâng xong lùi thẳng (LiDAR mù phía sau)">Lùi sau (mm)</th>
              <th className={th}>Mã báo trước</th><th className={th}></th></tr></thead>
            <tbody>
              {m.stations.map((s) => <StationRow key={s.id} s={s} m={m} edit={edit} setM={setM} />)}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-ink-dim">Trạm lấy hàng phải tên <b>PICKUP</b>, điểm xuất phát tên <b>HOME</b>. Khu giao gán loại hàng 1–9: tạo nhiệm vụ theo loại hàng sẽ tự chọn khu.</p>
        </div>
      </Card>

      {/* ------------------------------------------------------------- NGA RE */}
      <Card>
        <CardHeader icon={<GitFork />} title="Ngã ba / ngã tư (mã 35–39): tới khu nào thì đi hướng nào"
          right={edit && <Button size="sm" disabled={!freeIn(m, 'junction').length} onClick={() => up((n) => {
            const id = freeIn(n, 'junction')[0]
            n.junctions = [...(n.junctions ?? []), { id, name: `J${id - 34}`, routes: {} }]
          })}><Plus className="h-4 w-4" /> Thêm ngã rẽ</Button>} />
        <div className="space-y-4 px-4 pb-4">
          {!(m.junctions ?? []).length && <div className="text-sm text-ink-dim">Chưa có ngã rẽ. Tuyến không có ngã ba / ngã tư thì bỏ qua.</div>}
          {(m.junctions ?? []).map((j, idx) => <JunctionCard key={j.id} j={j} idx={idx} m={m} edit={edit} setM={setM} />)}
          <p className="text-xs text-ink-dim">Dán mã ngã rẽ <b>trước ngã rẽ 30–40 cm</b>, cùng một phía line. Hướng trái/phải tính theo <b>chiều xe chạy tới</b> (mũi tên trên giấy in).
            Nếu xe đi qua ngã rẽ cả chiều ngược (ví dụ từ khu lấy hàng quay ra), bật "chiều ngược" — xe nhận biết chiều bằng con quay.</p>
        </div>
      </Card>

      {/* ------------------------------------------------------------- MA RE + KHAC */}
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader icon={<CornerUpLeft />} title="Mã rẽ cố định (30–34)"
            right={edit && <Button size="sm" disabled={!freeIn(m, 'turn').length} onClick={() => up((n) => {
              n.turns = [...(n.turns ?? []), { id: freeIn(n, 'turn')[0], direction: 'left' }]
            })}><Plus className="h-4 w-4" /> Thêm</Button>} />
          <div className="space-y-2 px-4 pb-4">
            {(m.turns ?? []).map((t, i) => (
              <div key={t.id} className="flex items-center gap-2">
                <select className={cn(inp, 'w-20')} disabled={!edit} value={t.id} onChange={(e) => up((n) => { n.turns![i].id = Number(e.target.value) })}>
                  {freeIn(m, 'turn', t.id).map((x) => <option key={x}>{x}</option>)}</select>
                <select className={inp} disabled={!edit} value={t.direction} onChange={(e) => up((n) => {
                  const d = e.target.value as 'left' | 'right' | 'uturn'
                  n.turns![i] = { ...n.turns![i], direction: d, name: { left: 'TURN_LEFT_AHEAD', right: 'TURN_RIGHT_AHEAD', uturn: 'U_TURN_AHEAD' }[d] }
                })}>
                  <option value="left">Sắp rẽ trái (mọi chuyến)</option><option value="right">Sắp rẽ phải (mọi chuyến)</option><option value="uturn">Quay đầu (cuối đường cụt)</option></select>
                {edit && <Button size="icon" variant="ghost" onClick={() => up((n) => { n.turns = n.turns!.filter((_, k) => k !== i) })}><Trash2 className="h-4 w-4" /></Button>}
              </div>))}
            <p className="text-xs text-ink-dim">Dùng ở góc cua chỉ có một đường. Góc cua bình thường xe tự nhận ra bằng camera, không cần mã.</p>
          </div>
        </Card>
        <Card>
          <CardHeader icon={<History />} title="Mã tốc độ và luật khu vực (giữ nguyên)" />
          <div className="space-y-1 px-4 pb-4 text-sm">
            {[...(m.speed ?? []), ...(m.rules ?? [])].map((e) => (
              <div key={e.id} className="flex gap-2"><Badge tone="muted">{e.id}</Badge><span className="font-medium">{e.name}</span>
                {e.note && <span className="text-ink-dim">— {String(e.note)}</span>}</div>))}
            <p className="pt-1 text-xs text-ink-dim">Các mã này ít thay đổi theo kho; sửa trong file station_map.yaml nếu cần.</p>
          </div>
        </Card>
      </div>

      <PrintCard m={m} sizeMm={sizeMm} dirty={dirty} />
      {edit && <BackupsCard onLoad={(map) => { setM(clone(map)); toast({ tone: 'info', title: 'Đã nạp bản sao lưu vào trình sửa', msg: 'Bấm "Lưu lên xe" để khôi phục.' }) }} />}

      <Card>
        <button className="w-full px-4 py-3 text-left text-sm font-semibold text-ink-muted hover:text-ink" onClick={() => setShowYaml((v) => !v)}>
          {showYaml ? '▾' : '▸'} Xem nội dung station_map.yaml {dirty ? 'sẽ được ghi' : 'đang dùng'}</button>
        {showYaml && <pre className="max-h-[480px] overflow-auto border-t border-border bg-bg/40 p-4 text-xs leading-relaxed">{dirty ? chk.yaml : srv.yaml}</pre>}
      </Card>
    </div>
  )
}

function StatusBar({ srv, problems, warnings, dirty, saveProblems }: { srv: MapResponse; problems: string[]; warnings: string[]; dirty: boolean; saveProblems: string[] }) {
  const all = [...new Set([...problems, ...saveProblems])]
  return (
    <Card className="space-y-2 p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {all.length ? <Badge tone="danger"><AlertTriangle className="mr-1 h-3.5 w-3.5" />{all.length} lỗi — xe sẽ từ chối chạy</Badge>
          : <Badge tone="success"><CheckCircle2 className="mr-1 h-3.5 w-3.5" />Hợp lệ{srv.checker === 'route_map.py' ? ' (kiểm tra bằng bộ kiểm tra của xe)' : ''}</Badge>}
        {dirty && <Badge tone="warning">Có thay đổi chưa lưu</Badge>}
        {srv.robot_busy && <Badge tone="warning">Xe đang chạy chuyến — lưu sau khi xe xong chuyến</Badge>}
        {!srv.can_edit && <Badge tone="muted">Chỉ xem — cần tài khoản admin để lưu</Badge>}
        <span className="ml-auto text-xs text-ink-dim">{srv.path} · sửa lúc {fmtDateTime(srv.mtime)}</span>
      </div>
      {all.length > 0 && <ul className="list-disc space-y-0.5 pl-5 text-sm text-danger">{all.map((p) => <li key={p}>{p}</li>)}</ul>}
      {!all.length && warnings.length > 0 && <ul className="list-disc space-y-0.5 pl-5 text-xs text-warning">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
    </Card>
  )
}

function StationRow({ s, m, edit, setM }: { s: MapStation; m: StationMap; edit: boolean; setM: (f: (m: StationMap | null) => StationMap | null) => void }) {
  const set = (patch: Partial<MapStation>) => setM((cur) => {
    const n = clone(cur as StationMap)
    const st = n.stations.find((x) => x.id === s.id)!
    Object.assign(st, patch)
    for (const k of Object.keys(patch) as (keyof MapStation)[]) if (patch[k] === undefined) delete st[k]
    return n
  })
  const pre = preFor(m, s.id)
  return (
    <tr className="border-b border-border/60 align-middle">
      <td className="py-1.5 pr-2"><select className={cn(inp, 'w-16')} disabled={!edit} value={s.id}
        onChange={(e) => setM((cur) => setStationId(cur as StationMap, s.id, Number(e.target.value)))}>
        {freeIn(m, 'station', s.id).filter((i) => i === s.id || !pre || freeIn(m, 'pre_station').includes(i + 10)).map((i) => <option key={i}>{i}</option>)}</select></td>
      <td className="pr-2"><input className={cn(inp, 'w-36 font-semibold uppercase')} disabled={!edit} value={s.name}
        onChange={(e) => setM((cur) => renameStation(cur as StationMap, s.name, e.target.value.toUpperCase().replace(/\s+/g, '_')))} /></td>
      <td className="pr-2"><select className={cn(inp, 'w-40')} disabled={!edit} value={s.action}
        onChange={(e) => set({ action: e.target.value, cargo_type: e.target.value === 'LIFT_DOWN' ? s.cargo_type : undefined })}>
        {Object.entries(ACTION_VI).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
      <td className="pr-2">{s.action === 'LIFT_DOWN'
        ? <select className={cn(inp, 'w-20')} disabled={!edit} value={s.cargo_type ?? ''} onChange={(e) => set({ cargo_type: num(e.target.value) })}>
            <option value="">—</option>{[1, 2, 3, 4, 5, 6, 7, 8, 9].map((t) => <option key={t}>{t}</option>)}</select>
        : <span className="text-ink-dim">—</span>}</td>
      <td className="pr-2 text-center"><input type="checkbox" className="h-4 w-4 accent-primary" disabled={!edit} checked={s.before === 'UTURN'}
        onChange={(e) => set({ before: e.target.checked ? 'UTURN' : undefined })} /></td>
      <td className="pr-2"><input type="number" min={0} max={1000} step={10} className={cn(inp, 'w-24')} disabled={!edit} placeholder="250"
        value={s.stop_offset_mm ?? ''} onChange={(e) => set({ stop_offset_mm: num(e.target.value) })} /></td>
      <td className="pr-2"><input type="number" min={0} max={500} step={10} className={cn(inp, 'w-24')} disabled={!edit} placeholder="0"
        value={s.after_back_mm ?? ''} onChange={(e) => set({ after_back_mm: num(e.target.value) || undefined })} /></td>
      <td className="pr-2"><div className="flex items-center gap-2">
        <input type="checkbox" className="h-4 w-4 accent-primary" disabled={!edit || (!pre && freeIn(m, 'pre_station').indexOf(s.id + 10) < 0)} checked={!!pre}
          onChange={(e) => setM((cur) => setPre(cur as StationMap, s.id, e.target.checked))} />
        {pre ? <><Badge tone="primary">ID {pre.id}</Badge>
          <input type="number" min={0.1} max={2} step={0.05} className={cn(inp, 'w-20')} disabled={!edit} value={pre.pre_distance_m ?? 0.3}
            onChange={(e) => setM((cur) => setPre(cur as StationMap, s.id, true, Number(e.target.value)))} /><span className="text-xs text-ink-dim">m</span></>
          : <span className="text-xs text-ink-dim">không</span>}</div></td>
      <td className="text-right">{edit && <Confirm danger title={`Xóa trạm ${s.name}?`} confirmText="Xóa"
        description="Xóa trạm, mã báo trước của nó và hướng đi tới trạm này ở mọi ngã rẽ."
        onConfirm={() => setM((cur) => removeStation(cur as StationMap, s.id))}
        trigger={<Button size="icon" variant="ghost"><Trash2 className="h-4 w-4" /></Button>} />}</td>
    </tr>
  )
}

const DIRS: Dir[] = ['left', 'straight', 'right']

function DirPicker({ value, onChange, disabled, allowEmpty, emptyLabel }: { value?: string; onChange: (d?: Dir) => void; disabled: boolean; allowEmpty?: boolean; emptyLabel?: string }) {
  return (
    <div className="inline-flex overflow-hidden rounded-md border border-border2">
      {allowEmpty && <button type="button" disabled={disabled} onClick={() => onChange(undefined)}
        className={cn('px-2.5 py-1 text-xs', !value ? 'bg-card2 font-semibold text-ink' : 'text-ink-dim hover:bg-card2')}>{emptyLabel ?? 'mặc định'}</button>}
      {DIRS.map((d) => (
        <button key={d} type="button" disabled={disabled} onClick={() => onChange(d)}
          className={cn('border-l border-border2 px-2.5 py-1 text-xs first:border-l-0',
            value === d ? 'bg-primary font-semibold text-white' : 'text-ink-muted hover:bg-card2')}>
          {d === 'left' ? '← Trái' : d === 'right' ? 'Phải →' : '↑ Thẳng'}</button>))}
    </div>
  )
}

function JunctionCard({ j, idx, m, edit, setM }: { j: MapJunction; idx: number; m: StationMap; edit: boolean; setM: (f: (m: StationMap | null) => StationMap | null) => void }) {
  const up = (f: (j: MapJunction) => void) => setM((cur) => { const n = clone(cur as StationMap); f(n.junctions![idx]); return n })
  const setRoute = (key: 'routes' | 'routes_reverse', name: string, d?: Dir) => up((jj) => {
    const r = { ...(jj[key] ?? {}) }
    if (d) r[name] = d; else delete r[name]
    jj[key] = r
  })
  const hasRev = j.routes_reverse !== undefined
  return (
    <div className="rounded-lg border border-border p-3">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-ink-muted">Mã</span>
        <select className={cn(inp, 'w-20')} disabled={!edit} value={j.id} onChange={(e) => up((jj) => { jj.id = Number(e.target.value) })}>
          {freeIn(m, 'junction', j.id).map((x) => <option key={x}>{x}</option>)}</select>
        <span className="text-xs font-semibold text-ink-muted">Tên</span>
        <input className={cn(inp, 'w-28 font-semibold uppercase')} disabled={!edit} value={j.name} onChange={(e) => up((jj) => { jj.name = e.target.value.toUpperCase().replace(/\s+/g, '_') })} />
        <label className="ml-2 flex items-center gap-2 text-xs text-ink-muted">
          <input type="checkbox" className="h-4 w-4 accent-primary" disabled={!edit} checked={hasRev}
            onChange={(e) => up((jj) => { if (e.target.checked) { jj.routes_reverse = jj.routes_reverse ?? {}; jj.reverse_by = 'heading' } else { delete jj.routes_reverse; delete jj.reverse_by } })} />
          Xe đi qua cả chiều ngược</label>
        {edit && <Confirm danger title={`Xóa ngã rẽ ${j.name}?`} confirmText="Xóa" description="Xe sẽ đi thẳng qua chỗ này (không còn mã để biết rẽ)."
          onConfirm={() => setM((cur) => { const n = clone(cur as StationMap); n.junctions = n.junctions!.filter((_, k) => k !== idx); return n })}
          trigger={<Button size="sm" variant="ghost" className="ml-auto"><Trash2 className="h-4 w-4" /> Xóa</Button>} />}
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <div className="space-y-3">
          <RouteTable title="Chiều xuôi: xe đang đi tới…" j={j} keyName="routes" m={m} edit={edit} setRoute={setRoute} />
          {hasRev && <RouteTable title="Chiều ngược (xe quay ra): xe đang đi tới…" j={j} keyName="routes_reverse" m={m} edit={edit} setRoute={setRoute} />}
        </div>
        <div className="space-y-2">
          <JunctionSketch j={j} stations={m.stations} />
          {hasRev && <JunctionSketch j={j} stations={m.stations} reverse />}
        </div>
      </div>
    </div>
  )
}

function RouteTable({ title, j, keyName, m, edit, setRoute }: { title: string; j: MapJunction; keyName: 'routes' | 'routes_reverse'; m: StationMap; edit: boolean; setRoute: (k: 'routes' | 'routes_reverse', name: string, d?: Dir) => void }) {
  const r = j[keyName] ?? {}
  const rev = keyName === 'routes_reverse'
  return (
    <div>
      <div className="mb-1 text-xs font-semibold text-ink-muted">{title}</div>
      <table className="text-sm"><tbody>
        {m.stations.map((s) => (
          <tr key={s.id}><td className="py-1 pr-3 font-medium">{s.name}<span className="ml-1.5 text-[11px] text-ink-dim">{(ACTION_VI[s.action] ?? '').replace(/ \(.*\)/, '').toLowerCase()}</span></td>
            <td><DirPicker value={r[s.name]} disabled={!edit} allowEmpty emptyLabel={rev ? 'không rõ' : 'mặc định'} onChange={(d) => setRoute(keyName, s.name, d)} /></td></tr>))}
        <tr><td className="py-1 pr-3 text-ink-muted">Khu khác (mặc định)</td>
          <td><DirPicker value={r.default} disabled={!edit} allowEmpty emptyLabel={rev ? 'không rõ' : 'thẳng'} onChange={(d) => setRoute(keyName, 'default', d)} /></td></tr>
      </tbody></table>
    </div>
  )
}

/** Hinh ngã rẽ nhìn từ trên: xe đi lên từ dưới, 3 nhánh trái / thẳng / phải ghi tên khu. */
function JunctionSketch({ j, stations, reverse = false }: { j: MapJunction; stations: MapStation[]; reverse?: boolean }) {
  const { arms, unset } = junctionArms(j, stations, reverse)
  const lbl = (xs: string[]) => (xs.length ? xs.join(', ') : '—')
  return (
    <div className="rounded-lg border border-border bg-bg/30 p-2">
      <div className="mb-1 text-center text-[11px] font-semibold text-ink-muted">{j.name} · {reverse ? 'chiều ngược' : 'chiều xuôi'}</div>
      <svg viewBox="0 0 300 200" className="w-full" role="img" aria-label={`Sơ đồ ngã rẽ ${j.name}`}>
        <g stroke="#2563eb" strokeWidth="10" strokeLinecap="round" opacity="0.85">
          <line x1="150" y1="190" x2="150" y2="100" />
          {arms.straight.length > 0 && <line x1="150" y1="100" x2="150" y2="35" />}
          {arms.left.length > 0 && <line x1="150" y1="100" x2="60" y2="100" />}
          {arms.right.length > 0 && <line x1="150" y1="100" x2="240" y2="100" />}
        </g>
        <rect x="141" y="158" width="18" height="26" rx="3" fill="#f59e0b" />
        <polygon points="150,148 143,160 157,160" fill="#f59e0b" />
        <rect x="166" y="128" width="16" height="16" fill="#111" /><rect x="170" y="132" width="8" height="8" fill="#fff" />
        <text x="188" y="141" fontSize="11" fill="currentColor">ID {j.id}</text>
        <text x="150" y="22" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">{lbl(arms.straight)}</text>
        <text x="55" y="88" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">{lbl(arms.left)}</text>
        <text x="245" y="88" textAnchor="middle" fontSize="12" fontWeight="600" fill="currentColor">{lbl(arms.right)}</text>
      </svg>
      {unset.length > 0 && <div className="text-center text-[11px] text-warning">Chưa chọn hướng: {unset.join(', ')}</div>}
    </div>
  )
}

function PrintCard({ m, sizeMm, dirty }: { m: StationMap; sizeMm: number; dirty: boolean }) {
  const labels = useMemo(() => markerLabels(withCargoRouting(m)), [m])
  const [sel, setSel] = useState<Set<number>>(() => new Set(labels.filter((l) => l.id < 40).map((l) => l.id)))
  const [size, setSize] = useState(sizeMm)
  const p = m.placement ?? {}
  const note = `Dán bên ${p.side_of_line === 'left' ? 'trái' : 'phải'} line, cách mép băng keo ${Math.round((p.offset_from_line_m ?? 0.06) * 100)} cm; hai mã cách nhau ≥ ${Math.round((p.min_spacing_m ?? 0.2) * 100)} cm; giấy mờ; giấy mã KHÔNG đè lên chỗ giao của line.`
  const doPrint = () => {
    const items = labels.filter((l) => sel.has(l.id)).map((label) => ({ label, svg: markerSvg(label.id, size) }))
    const w = window.open('', '_blank')
    if (!w) return
    w.document.write(printHtml(items, size, note))
    w.document.close()
  }
  return (
    <Card>
      <CardHeader icon={<Printer />} title="In mã ArUco" right={<>
        <span>cạnh phần đen</span>
        <input type="number" min={30} max={150} className={cn(inp, 'h-8 w-20')} value={size} onChange={(e) => setSize(Number(e.target.value) || sizeMm)} /><span>mm</span>
        <Button size="sm" variant="primary" disabled={!sel.size} onClick={doPrint}><Printer className="h-4 w-4" /> In {sel.size} mã</Button></>} />
      <div className="px-4 pb-4">
        {dirty && <div className="mb-2 text-xs text-warning">Đang in theo sơ đồ CHƯA lưu — nhớ lưu lên xe để xe hiểu đúng các mã này.</div>}
        {size !== sizeMm && <div className="mb-2 text-xs text-warning">Cỡ in khác cấu hình ({sizeMm} mm): đo lại sau khi in và sửa placement.marker_size_m / markers.marker_size_mm cho khớp.</div>}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6 xl:grid-cols-8">
          {labels.map((l) => (
            <label key={l.id} className={cn('cursor-pointer rounded-lg border p-2 text-center transition-colors', sel.has(l.id) ? 'border-primary bg-primary-soft' : 'border-border opacity-60')}>
              <input type="checkbox" className="sr-only" checked={sel.has(l.id)} onChange={() => setSel((s) => { const n = new Set(s); if (n.has(l.id)) n.delete(l.id); else n.add(l.id); return n })} />
              <div className="mx-auto w-16 bg-white p-1" dangerouslySetInnerHTML={{ __html: markerSvg(l.id, 60, 6).replace(/width="[^"]+" height="[^"]+"/, 'width="100%" height="100%"') }} />
              <div className="mt-1 text-xs font-bold">ID {l.id}</div>
              <div className="truncate text-[11px] text-ink-muted" title={[l.title, ...l.lines].join(' · ')}>{l.title}</div>
            </label>))}
        </div>
        <p className="mt-2 text-xs text-ink-dim">{note} In tỉ lệ 100%.</p>
      </div>
    </Card>
  )
}

function BackupsCard({ onLoad }: { onLoad: (m: StationMap) => void }) {
  const [list, setList] = useState<{ name: string; mtime: number }[] | null>(null)
  const [err, setErr] = useState<string | null>(null)
  return (
    <Card>
      <CardHeader icon={<History />} title="Bản sao lưu (mỗi lần lưu từ web)"
        right={<Button size="sm" onClick={() => api.mapBackups().then(setList).catch((e: Error) => setErr(e.message))}>Xem</Button>} />
      <div className="px-4 pb-4 text-sm">
        {err && <ErrorNote msg={err} />}
        {list && !list.length && <div className="text-ink-dim">Chưa có bản sao lưu.</div>}
        {list?.map((b) => (
          <div key={b.name} className="flex items-center gap-3 border-b border-border/60 py-1.5">
            <span className="tabular">{fmtDateTime(b.mtime)}</span><span className="truncate text-xs text-ink-dim">{b.name}</span>
            <Button size="sm" variant="ghost" className="ml-auto" onClick={() => api.mapBackup(b.name).then((r) => onLoad(r.map)).catch((e: Error) => setErr(e.message))}>Nạp vào trình sửa</Button>
          </div>))}
      </div>
    </Card>
  )
}
