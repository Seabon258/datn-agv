// Tram (station_map.yaml qua /api/stations) + suy ra tien trinh nhiem vu tu trang thai xe.
import { useEffect, useState } from 'react'
import { api } from '@/services/api'
import type { RobotStatusData, StationsResponse } from '@/types/robot'

let cache: StationsResponse | null = null
let pending: Promise<StationsResponse> | null = null

export function useStations() {
  const [data, setData] = useState<StationsResponse | null>(cache)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (cache) return
    pending = pending || api.stations()
    pending.then((d) => { cache = d; setData(d) }).catch((e: Error) => { pending = null; setError(e.message) })
  }, [])
  return { data, error }
}

export type StepState = 'done' | 'active' | 'pending' | 'failed'
export interface MissionStep { key: string; label: string; node: string; state: StepState }

/** "PICKUP -> ZONE_B -> HOME" (line_follow gui trong status.mission) -> ['PICKUP','ZONE_B','HOME'] */
export function parsePlan(mission?: string | null): string[] {
  if (!mission) return []
  return mission.split(/\s*(?:->|→)\s*/).map((s) => s.trim()).filter(Boolean)
}

const ACTION_LABEL: Record<string, (n: string) => string> = {
  LIFT_UP: (n) => `Nhận hàng & nâng tại ${n}`,
  LIFT_DOWN: (n) => `Giao hàng & hạ tại ${n}`,
  HOME: () => 'Về vị trí HOME',
}

/** Buoc nhiem vu: moi tram trong lo trinh = "Di chuyen toi X" + hanh dong tai X. */
export function missionSteps(d: RobotStatusData, stations?: StationsResponse | null, failed = false): MissionStep[] {
  const names = new Set((stations?.stations ?? []).map((s) => s.name))
  const plan = parsePlan(d.mission).filter((n) => !names.size || names.has(n))   // bo phan khong phai ten tram (vd ma don)
  if (!plan.length) return []
  const act = (n: string) => stations?.stations.find((s) => s.name === n)?.action
  const ti = d.target_station ? plan.indexOf(d.target_station) : -1
  const atTarget = /NANG_HA|LIFTING|LOWERING|VAO_TRAM|TOI_TRAM/.test(d.state || '')
  const steps: MissionStep[] = []
  plan.forEach((n, i) => {
    const a = act(n)
    const reached = ti === -1 ? false : i < ti
    const isCur = i === ti
    steps.push({ key: n + ':go', node: n, label: `Di chuyển tới ${n}`, state: reached ? 'done' : isCur ? (atTarget ? 'done' : 'active') : 'pending' })
    if (a && ACTION_LABEL[a]) {
      steps.push({ key: n + ':act', node: n, label: ACTION_LABEL[a](n), state: reached ? 'done' : isCur && atTarget ? 'active' : 'pending' })
    }
  })
  if (failed) {
    const k = steps.findIndex((s) => s.state === 'active')
    if (k >= 0) steps[k].state = 'failed'
  }
  return steps
}

/** Duong ngan nhat giua 2 nut tren so do sa ban (BFS tren edges). */
export function shortestPath(edges: [string, string][], a: string, b: string): string[] {
  if (a === b) return [a]
  const adj = new Map<string, string[]>()
  edges.forEach(([u, v]) => { adj.set(u, [...(adj.get(u) || []), v]); adj.set(v, [...(adj.get(v) || []), u]) })
  const prev = new Map<string, string>([[a, '']])
  const q = [a]
  while (q.length) {
    const u = q.shift()!
    for (const v of adj.get(u) || []) {
      if (prev.has(v)) continue
      prev.set(v, u)
      if (v === b) {
        const path = [b]
        let x = b
        while (prev.get(x)) { x = prev.get(x)!; path.unshift(x) }
        return path
      }
      q.push(v)
    }
  }
  return []
}

/** Lo trinh day du tren so do: noi cac tram trong plan bang duong ngan nhat. */
export function routeNodes(edges: [string, string][], plan: string[], start?: string | null): string[] {
  const seq = start && plan[0] !== start ? [start, ...plan] : plan
  const out: string[] = []
  for (let i = 0; i < seq.length - 1; i++) {
    const p = shortestPath(edges, seq[i], seq[i + 1])
    if (!p.length) return []
    out.push(...(out.length ? p.slice(1) : p))
  }
  return out.length ? out : seq.slice(0, 1)
}
