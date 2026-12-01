// WebSocket /ws/live: trang thai realtime + su kien + don hang + lenh. Tu ket noi lai (backoff 1 -> 10 s), ping 20 s.
import { API_BASE } from './api'
import type { LiveMessage } from '@/types/robot'

export type WsState = 'connecting' | 'open' | 'closed'
type Listener = (m: LiveMessage) => void
type StateListener = (s: WsState) => void

export function wsUrl(): string {
  const env = import.meta.env.VITE_WS_URL as string | undefined
  if (env) return env
  if (API_BASE) return API_BASE.replace(/^http/, 'ws') + '/ws/live'
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/ws/live`
}

export class LiveSocket {
  private ws: WebSocket | null = null
  private listeners = new Set<Listener>()
  private stateListeners = new Set<StateListener>()
  private retry = 0
  private pingTimer: number | undefined
  private reconnectTimer: number | undefined
  private stopped = false
  state: WsState = 'closed'
  lastMessageAt = 0

  constructor(private url: string = wsUrl()) {}

  start() {
    this.stopped = false
    this.connect()
  }

  stop() {
    this.stopped = true
    window.clearTimeout(this.reconnectTimer)
    window.clearInterval(this.pingTimer)
    this.ws?.close()
  }

  on(fn: Listener) {
    this.listeners.add(fn)
    return () => this.listeners.delete(fn)
  }

  onState(fn: StateListener) {
    this.stateListeners.add(fn)
    fn(this.state)
    return () => this.stateListeners.delete(fn)
  }

  private setState(s: WsState) {
    this.state = s
    this.stateListeners.forEach((f) => f(s))
  }

  private connect() {
    if (this.stopped) return
    this.setState('connecting')
    let ws: WebSocket
    try {
      ws = new WebSocket(this.url)
    } catch {
      this.scheduleReconnect()
      return
    }
    this.ws = ws
    ws.onopen = () => {
      this.retry = 0
      this.setState('open')
      window.clearInterval(this.pingTimer)
      this.pingTimer = window.setInterval(() => ws.readyState === WebSocket.OPEN && ws.send('ping'), 20000)
    }
    ws.onmessage = (ev) => {
      this.lastMessageAt = Date.now()
      try {
        const m = JSON.parse(ev.data) as LiveMessage
        this.listeners.forEach((f) => f(m))
      } catch { /* bo tin hong */ }
    }
    ws.onclose = () => {
      window.clearInterval(this.pingTimer)
      this.setState('closed')
      this.scheduleReconnect()
    }
    ws.onerror = () => ws.close()
  }

  private scheduleReconnect() {
    if (this.stopped) return
    const delay = Math.min(10000, 1000 * 2 ** this.retry)
    this.retry += 1
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay)
  }
}
