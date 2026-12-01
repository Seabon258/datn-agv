// Smoke test: render toan bo app voi du lieu THAT tu backend thu (AGV_TEST_BACKEND), bat loi runtime.
import { render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

declare const process: { env: Record<string, string | undefined> }
const BACKEND = process.env.AGV_TEST_BACKEND
const COOKIE = process.env.AGV_TEST_COOKIE || ''

describe.skipIf(!BACKEND)('app render (backend that)', () => {
  it('render Overview khong loi', async () => {
    const realFetch = globalThis.fetch
    vi.stubGlobal('fetch', (u: string, init?: RequestInit) =>
      realFetch(BACKEND + u, { ...init, headers: { ...(init?.headers || {}), Cookie: 'agv_session=' + COOKIE } }))
    class WS { onopen?: () => void; onclose?: () => void; onmessage?: () => void; onerror?: () => void; readyState = 0; send() {} close() {} }
    vi.stubGlobal('WebSocket', WS)
    vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
    const errors: unknown[] = []
    const orig = console.error
    console.error = (...a: unknown[]) => { errors.push(a); orig(...a) }
    const { default: App } = await import('@/App')
    render(<App />)
    await waitFor(() => expect(screen.getByText('Trạng thái xe')).toBeInTheDocument(), { timeout: 8000 })
    await new Promise((r) => setTimeout(r, 2500))
    expect(screen.getByText('Tổng quan')).toBeInTheDocument()
    console.error = orig
    expect(errors.filter((e) => !String(e).includes('act('))).toEqual([])
  }, 20000)
})
