// Ham thuan cho trang "So do kho": sua bang ma (station_map.yaml) tren bo nho, mo ta ma de in.
// Backend (app/warehouse_map.py + pi/route_map.py) moi la noi kiem tra CUOI CUNG truoc khi ghi.
import type { Dir, MapJunction, MapStation, StationMap } from '@/types/robot'

export const RANGES = {
  station: [0, 9], pre_station: [10, 19], speed: [20, 29], turn: [30, 34], junction: [35, 39], rule: [40, 49],
} as const

export const ACTION_VI: Record<string, string> = {
  LIFT_UP: 'Lấy hàng (nâng)', LIFT_DOWN: 'Giao hàng (hạ)', HOME: 'Điểm xuất phát', STOP: 'Chỉ dừng',
}
export const DIR_VI: Record<string, string> = { left: 'rẽ trái', straight: 'đi thẳng', right: 'rẽ phải', uturn: 'quay đầu' }

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T

/** Tat ca ID dang dung trong bang ma. */
export function usedIds(m: StationMap): Set<number> {
  const s = new Set<number>()
  for (const k of ['stations', 'pre_station', 'speed', 'turns', 'junctions', 'rules'] as const) {
    for (const e of (m[k] as { id: number }[] | undefined) ?? []) s.add(Number(e.id))
  }
  return s
}

/** ID trong dai [a, b] chua dung (keep = ID hien tai cua muc dang sua, van cho chon). */
export function freeIn(m: StationMap, kind: keyof typeof RANGES, keep?: number): number[] {
  const used = usedIds(m)
  const [a, b] = RANGES[kind]
  const out: number[] = []
  for (let i = a; i <= b; i++) if (!used.has(i) || i === keep) out.push(i)
  return out
}

export function preFor(m: StationMap, stationId: number) {
  return (m.pre_station ?? []).find((p) => Number(p.station_id) === stationId)
}

/** Doi ID tram: ma bao truoc (ID + 10) doi theo, ten tram trong nga re giu nguyen (theo ten). */
export function setStationId(m: StationMap, oldId: number, newId: number): StationMap {
  const n = clone(m)
  const st = n.stations.find((s) => s.id === oldId)
  if (!st) return n
  st.id = newId
  const pre = (n.pre_station ?? []).find((p) => Number(p.station_id) === oldId)
  if (pre) { pre.station_id = newId; pre.id = newId + 10 }
  return n
}

export function setPre(m: StationMap, stationId: number, on: boolean, distM = 0.3): StationMap {
  const n = clone(m)
  n.pre_station = (n.pre_station ?? []).filter((p) => Number(p.station_id) !== stationId)
  if (on) n.pre_station.push({ id: stationId + 10, station_id: stationId, pre_distance_m: distM })
  n.pre_station.sort((a, b) => a.id - b.id)
  return n
}

/** Doi ten tram: sua luon trong nga re va cargo_routing. */
export function renameStation(m: StationMap, oldName: string, newName: string): StationMap {
  const n = clone(m)
  const st = n.stations.find((s) => s.name === oldName)
  if (st) st.name = newName
  for (const j of n.junctions ?? []) {
    for (const key of ['routes', 'routes_reverse'] as const) {
      const r = j[key]
      if (r && oldName in r) { r[newName] = r[oldName]; delete r[oldName] }
    }
  }
  return n
}

export function removeStation(m: StationMap, id: number): StationMap {
  const n = clone(m)
  const st = n.stations.find((s) => s.id === id)
  n.stations = n.stations.filter((s) => s.id !== id)
  n.pre_station = (n.pre_station ?? []).filter((p) => Number(p.station_id) !== id)
  if (st) for (const j of n.junctions ?? []) { delete j.routes?.[st.name]; delete j.routes_reverse?.[st.name] }
  return n
}

/** cargo_routing suy ra tu cac tram giao hang co loai hang (xe doc cargo_routing). */
export function withCargoRouting(m: StationMap): StationMap {
  const n = clone(m)
  const r: Record<string, string> = {}
  for (const s of n.stations) if (s.action === 'LIFT_DOWN' && s.cargo_type) r[String(s.cargo_type)] = s.name
  n.cargo_routing = r
  return n
}

/** Loi phat hien ngay tren trinh duyet (truoc khi hoi backend). */
export function clientProblems(m: StationMap): string[] {
  const p: string[] = []
  const names = m.stations.map((s) => s.name.trim())
  names.forEach((n, i) => {
    if (!n) p.push('Có trạm chưa đặt tên')
    else if (names.indexOf(n) !== i) p.push(`Tên trạm "${n}" bị trùng`)
  })
  const types = m.stations.filter((s) => s.action === 'LIFT_DOWN' && s.cargo_type).map((s) => Number(s.cargo_type))
  types.forEach((t, i) => { if (types.indexOf(t) !== i) p.push(`Loại hàng ${t} được gán cho 2 khu giao`) })
  const up = m.stations.filter((s) => s.action === 'LIFT_UP')
  if (up.length && !up.some((s) => s.name === 'PICKUP')) p.push('Trạm lấy hàng phải tên PICKUP (xe tìm đúng tên này)')
  const home = m.stations.filter((s) => s.action === 'HOME')
  if (home.length && !home.some((s) => s.name === 'HOME')) p.push('Điểm xuất phát phải tên HOME')
  return [...new Set(p)]
}

/** Nhom tram dich theo huong tai nga re (de ve so do). Tram khong chon huong -> theo default (mac dinh: thang). */
export function junctionArms(j: MapJunction, stations: MapStation[], reverse = false) {
  const routes = (reverse ? j.routes_reverse : j.routes) ?? {}
  const def = routes.default ?? (reverse ? undefined : 'straight')
  const arms: Record<Dir, string[]> = { left: [], straight: [], right: [] }
  const unset: string[] = []
  for (const s of stations) {
    const d = (routes[s.name] ?? def) as Dir | undefined
    if (d && d in arms) arms[d].push(s.name)
    else unset.push(s.name)
  }
  return { arms, unset }
}

export interface MarkerLabel { id: number; title: string; lines: string[] }

/** Nhan in duoi moi ma: ID, y nghia, va chi dan re (voi nga re). */
export function markerLabels(m: StationMap): MarkerLabel[] {
  const out: MarkerLabel[] = []
  const stById = new Map(m.stations.map((s) => [s.id, s]))
  for (const s of m.stations) {
    const lines = [ACTION_VI[s.action] ?? s.action]
    if (s.action === 'LIFT_DOWN' && s.cargo_type) lines.push(`Loại hàng ${s.cargo_type}`)
    if (s.before === 'UTURN') lines.push('Quay đầu 180° trước khi nâng/hạ')
    out.push({ id: s.id, title: `TRẠM ${s.name}`, lines })
  }
  for (const p of m.pre_station ?? []) {
    const st = stById.get(Number(p.station_id))
    out.push({ id: p.id, title: `BÁO TRƯỚC ${st?.name ?? '?'}`, lines: [`Dán trước mã trạm ${p.station_id} khoảng ${Math.round((p.pre_distance_m ?? 0.3) * 100)} cm`] })
  }
  for (const t of m.turns ?? []) out.push({ id: t.id, title: `MÃ RẼ: ${DIR_VI[t.direction] ?? t.direction}`, lines: ['Dán trước góc rẽ 30–40 cm'] })
  for (const j of m.junctions ?? []) {
    const { arms } = junctionArms(j, m.stations)
    const lines = (['left', 'straight', 'right'] as Dir[]).filter((d) => arms[d].length).map((d) => `${DIR_VI[d]}: ${arms[d].join(', ')}`)
    if (j.routes_reverse && Object.keys(j.routes_reverse).length) {
      const rv = Object.entries(j.routes_reverse).map(([k, v]) => `${k} ${DIR_VI[v] ?? v}`).join(', ')
      lines.push(`Chiều ngược: ${rv}`)
    }
    out.push({ id: j.id, title: `NGÃ RẼ ${j.name}`, lines: ['Dán trước ngã rẽ 30–40 cm', ...lines] })
  }
  for (const k of ['speed', 'rules'] as const) for (const e of m[k] ?? []) out.push({ id: e.id, title: String(e.name ?? ''), lines: e.note ? [String(e.note)] : [] })
  return out.sort((a, b) => a.id - b.id)
}

/** Trang in (cua so moi): ma kich thuoc THAT + nhan. */
export function printHtml(items: { svg: string; label: MarkerLabel }[], sizeMm: number, placementNote: string): string {
  const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] as string))
  const cards = items.map(({ svg, label }) => `<div class="card"><div class="arrow">▲ chiều xe chạy tới</div>${svg}
<div class="id">ID ${label.id}</div><div class="t">${esc(label.title)}</div>${label.lines.map((l) => `<div class="l">${esc(l)}</div>`).join('')}</div>`).join('')
  return `<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Mã ArUco AGV</title><style>
@page{size:A4;margin:10mm}body{font-family:Arial,sans-serif;margin:0;color:#000}
.note{font-size:11px;margin-bottom:4mm}.grid{display:flex;flex-wrap:wrap;gap:4mm}
.card{border:0.3mm dashed #999;padding:3mm;width:${Math.max(sizeMm + 20, 62)}mm;text-align:center;break-inside:avoid;page-break-inside:avoid}
.card svg{display:block;margin:1mm auto}.arrow{font-size:10px;color:#555}.id{font-size:16px;font-weight:bold}
.t{font-size:12px;font-weight:bold}.l{font-size:10px}
@media screen{body{padding:10mm;background:#eee}.card{background:#fff}}
</style></head><body><div class="note">In đúng tỉ lệ 100% (tắt "vừa trang"). Đo lại cạnh phần đen sau khi in = ${sizeMm} mm. ${esc(placementNote)}</div>
<div class="grid">${cards}</div><script>window.onload=()=>setTimeout(()=>window.print(),300)</script></body></html>`
}
