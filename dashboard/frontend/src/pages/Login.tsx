import { Bot, Lock } from 'lucide-react'
import { useState } from 'react'
import { Button, ErrorNote } from '@/components/ui'
import { api, ApiError } from '@/services/api'
import type { User } from '@/types/robot'

export default function Login({ onLogin, needSetup, offline }: { onLogin: (u: User) => void; needSetup?: boolean; offline?: boolean }) {
  const [u, setU] = useState('')
  const [p, setP] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  return (
    <div className="grid min-h-full place-items-center bg-bg bg-grid p-6">
      <form
        className="w-full max-w-sm rounded-2xl border border-border bg-card p-8 shadow-card"
        onSubmit={async (e) => {
          e.preventDefault()
          setBusy(true)
          setErr(null)
          try { onLogin(await api.login(u, p)) } catch (x) { setErr(x instanceof ApiError ? x.message : String(x)) } finally { setBusy(false) }
        }}
      >
        <div className="mb-6 flex items-center gap-3">
          <div className="grid h-12 w-12 place-items-center rounded-xl bg-primary"><Bot className="h-7 w-7 text-white" /></div>
          <div><div className="text-lg font-extrabold tracking-wide">AGV CONTROL CENTER</div><div className="text-xs text-ink-muted">Đăng nhập để giám sát và điều khiển</div></div>
        </div>
        {offline && <div className="mb-4"><ErrorNote msg="Không kết nối được backend FastAPI" /></div>}
        {needSetup && (
          <div className="mb-4 rounded-lg border border-warning/30 bg-warning-soft p-3 text-xs text-warning">
            Chưa có tài khoản. Trên máy chạy backend: <code className="font-mono">.venv/bin/python scripts/create_admin.py admin</code>
          </div>
        )}
        <label className="mb-1.5 block text-xs font-semibold text-ink-muted">Tên đăng nhập</label>
        <input value={u} onChange={(e) => setU(e.target.value)} autoFocus autoComplete="username"
          className="mb-4 h-11 w-full rounded-lg border border-border2 bg-card2 px-3 text-ink outline-none focus:border-primary" />
        <label className="mb-1.5 block text-xs font-semibold text-ink-muted">Mật khẩu</label>
        <input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password"
          className="mb-5 h-11 w-full rounded-lg border border-border2 bg-card2 px-3 text-ink outline-none focus:border-primary" />
        {err && <div className="mb-4"><ErrorNote msg={err} /></div>}
        <Button type="submit" variant="primary" size="lg" className="w-full" loading={busy} disabled={!u || !p}><Lock className="h-4 w-4" /> Đăng nhập</Button>
      </form>
    </div>
  )
}
