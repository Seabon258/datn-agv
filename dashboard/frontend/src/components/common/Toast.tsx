import { AnimatePresence, motion } from 'framer-motion'
import { CheckCircle2, Clock, Info, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { cn, type Tone } from '@/utils/format'

interface ToastItem { id: number; tone: Tone; title: string; msg?: string }
const Ctx = createContext<(t: Omit<ToastItem, 'id'>) => void>(() => undefined)
export const useToast = () => useContext(Ctx)

const ICON: Partial<Record<Tone, ReactNode>> = {
  success: <CheckCircle2 className="h-5 w-5 text-success" />, danger: <XCircle className="h-5 w-5 text-danger" />,
  warning: <Clock className="h-5 w-5 text-warning" />, info: <Info className="h-5 w-5 text-info" />,
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const push = useCallback((t: Omit<ToastItem, 'id'>) => {
    const id = Date.now() + Math.random()
    setItems((x) => [...x, { ...t, id }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 6000)
  }, [])
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[60] flex w-[360px] flex-col gap-2">
        <AnimatePresence>
          {items.map((t) => (
            <motion.div key={t.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: 40 }}
              className={cn('pointer-events-auto flex gap-3 rounded-xl border bg-card p-3.5 shadow-2xl',
                t.tone === 'danger' ? 'border-danger/40' : t.tone === 'success' ? 'border-success/40' : 'border-border2')}>
              {ICON[t.tone] ?? ICON.info}
              <div className="min-w-0">
                <div className="text-sm font-semibold text-ink">{t.title}</div>
                {t.msg && <div className="mt-0.5 text-xs text-ink-muted">{t.msg}</div>}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </Ctx.Provider>
  )
}
