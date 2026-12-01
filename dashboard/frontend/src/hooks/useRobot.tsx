// Kho trang thai dung chung: trang thai xe (WebSocket + du phong polling), su kien moi, ket noi, nguoi dung.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '@/services/api'
import { LiveSocket, type WsState } from '@/services/websocket'
import type { DataSource, RobotEvent, RobotStatus, User } from '@/types/robot'

export interface SpeedSample { t: number; v: number | null; obs: number | null; err: number | null }

interface RobotCtx {
  status: RobotStatus | null
  /** Backend tra loi duoc (REST hoac WS). */
  backendUp: boolean
  ws: WsState
  /** Xe dang gui du lieu (backend con nhan trong stale_s). */
  robotOnline: boolean
  source: DataSource
  events: RobotEvent[]
  history: SpeedSample[]
  user: User | null
  setUser: (u: User | null) => void
  refreshEvents: () => void
  now: number
}

const Ctx = createContext<RobotCtx | null>(null)
const HISTORY_S = 120

export function RobotProvider({ children, user: initialUser }: { children: ReactNode; user: User | null }) {
  const [status, setStatus] = useState<RobotStatus | null>(null)
  const [backendUp, setBackendUp] = useState(false)
  const [ws, setWs] = useState<WsState>('connecting')
  const [events, setEvents] = useState<RobotEvent[]>([])
  const [history, setHistory] = useState<SpeedSample[]>([])
  const [user, setUser] = useState<User | null>(initialUser)
  const [now, setNow] = useState(Date.now())
  const lastTs = useRef<number | undefined>(undefined)

  const applyStatus = useCallback((s: RobotStatus) => {
    setStatus(s)
    setBackendUp(true)
    if (s.online && s.ts && s.ts !== lastTs.current) {
      lastTs.current = s.ts
      const d = s.data
      const sample: SpeedSample = {
        t: s.ts,
        v: d.vx != null ? Math.hypot(d.vx, d.vy ?? 0) : null,
        obs: d.obstacle_min_m ?? null,
        err: d.line_found === false ? null : d.lateral_error_cm ?? null,
      }
      setHistory((h) => [...h.filter((x) => sample.t - x.t <= HISTORY_S), sample])
    }
  }, [])

  const refreshEvents = useCallback(() => {
    api.events({ limit: 50 }).then(setEvents).catch(() => undefined)
  }, [])

  // WebSocket
  useEffect(() => {
    const sock = new LiveSocket()
    const offState = sock.onState(setWs)
    const off = sock.on((m) => {
      if (m.kind === 'hello') applyStatus((m.data as { status: RobotStatus }).status)
      else if (m.kind === 'status') applyStatus(m.data as RobotStatus)
      else if (m.kind === 'event') setEvents((e) => [m.data as RobotEvent, ...e].slice(0, 100))
    })
    sock.start()
    return () => { off(); offState(); sock.stop() }
  }, [applyStatus])

  // Du phong: REST 2 s (WS dut / proxy chan WS) + do "online" theo thoi gian
  useEffect(() => {
    let alive = true
    const tick = () => api.status().then((s) => alive && applyStatus(s)).catch(() => alive && setBackendUp(false))
    tick()
    refreshEvents()
    const a = window.setInterval(tick, 2000)
    const b = window.setInterval(() => setNow(Date.now()), 1000)
    const c = window.setInterval(refreshEvents, 15000)
    return () => { alive = false; clearInterval(a); clearInterval(b); clearInterval(c) }
  }, [applyStatus, refreshEvents])

  const robotOnline = !!status?.online && backendUp
  const source: DataSource = !robotOnline ? 'NOT_AVAILABLE' : status?.data.version === 'sim' ? 'SIMULATED' : 'REAL'

  const value = useMemo<RobotCtx>(() => ({
    status, backendUp, ws, robotOnline, source, events, history, user, setUser, refreshEvents, now,
  }), [status, backendUp, ws, robotOnline, source, events, history, user, refreshEvents, now])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useRobot() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useRobot ngoai RobotProvider')
  return c
}

/** Goi API dinh ky (trang khong can realtime). */
export function usePoll<T>(fn: () => Promise<T>, ms: number, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const load = useCallback(() => {
    fnRef.current()
      .then((d) => { setData(d); setError(null) })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    setLoading(true)
    load()
    if (!ms) return
    const t = window.setInterval(load, ms)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return { data, error, loading, reload: load }
}
