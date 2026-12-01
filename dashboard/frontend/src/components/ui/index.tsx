// Thanh phan UI co ban theo phong cach shadcn/ui (cva + tailwind-merge + Radix), mau theo design system AGV.
import * as Dialog from '@radix-ui/react-dialog'
import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import { AlertTriangle, Loader2, X } from 'lucide-react'
import { forwardRef, useState, type ButtonHTMLAttributes, type HTMLAttributes, type ReactNode } from 'react'
import { cn, type Tone } from '@/utils/format'

/* ---------------- Card ---------------- */
export function Card({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('rounded-xl border border-border bg-card shadow-card', className)} {...p} />
}

export function CardHeader({ icon, title, right, className }: { icon?: ReactNode; title: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex items-center gap-2.5 px-4 pt-3.5 pb-2.5', className)}>
      {icon && <span className="text-primary [&>svg]:h-[18px] [&>svg]:w-[18px]">{icon}</span>}
      <h3 className="whitespace-nowrap text-[15px] font-semibold text-ink">{title}</h3>
      {right && <div className="ml-auto flex items-center gap-2 text-xs text-ink-muted">{right}</div>}
    </div>
  )
}

/* ---------------- Button ---------------- */
const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-semibold transition-colors ' +
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/60 disabled:pointer-events-none disabled:opacity-40',
  {
    variants: {
      variant: {
        primary: 'bg-primary text-white hover:bg-[#1a5fd0]',
        secondary: 'border border-border2 bg-card text-ink hover:border-primary/60 hover:bg-primary-soft',
        ghost: 'text-ink-muted hover:bg-card2 hover:text-ink',
        danger: 'bg-danger text-white hover:bg-[#b8222e]',
        success: 'bg-success text-white hover:bg-[#117a41]',
        outlineDanger: 'border border-danger/60 bg-danger-soft text-danger hover:bg-danger/25',
      },
      size: { sm: 'h-8 px-3 text-xs', md: 'h-10 px-4', lg: 'h-12 px-5 text-[15px]', icon: 'h-10 w-10' },
    },
    defaultVariants: { variant: 'secondary', size: 'md' },
  },
)

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean
  loading?: boolean
}
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild, loading, children, disabled, ...p }, ref) => {
    const Comp = asChild ? Slot : 'button'
    return (
      <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} disabled={disabled || loading} {...p}>
        {asChild ? children : <>{loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}</>}
      </Comp>
    )
  },
)
Button.displayName = 'Button'

/* ---------------- Badge / dot ---------------- */
const toneCls: Record<Tone, string> = {
  success: 'bg-success-soft text-success border-success/30',
  warning: 'bg-warning-soft text-warning border-warning/30',
  danger: 'bg-danger-soft text-danger border-danger/35',
  info: 'bg-info-soft text-info border-info/30',
  primary: 'bg-primary-soft text-primary border-primary/30',
  muted: 'bg-card2 text-ink-muted border-border2',
}
export const toneText: Record<Tone, string> = {
  success: 'text-success', warning: 'text-warning', danger: 'text-danger', info: 'text-info', primary: 'text-primary', muted: 'text-ink-muted',
}
export const toneBg: Record<Tone, string> = {
  success: 'bg-success', warning: 'bg-warning', danger: 'bg-danger', info: 'bg-info', primary: 'bg-primary', muted: 'bg-ink-dim',
}

export function Badge({ tone = 'muted', className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span className={cn('inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide', toneCls[tone], className)}>
      {children}
    </span>
  )
}

export function Dot({ tone = 'muted', pulse, className }: { tone?: Tone; pulse?: boolean; className?: string }) {
  return (
    <span className={cn('relative inline-flex h-2.5 w-2.5', className)}>
      {pulse && <span className={cn('absolute inline-flex h-full w-full animate-ping rounded-full opacity-60', toneBg[tone])} />}
      <span className={cn('relative inline-flex h-2.5 w-2.5 rounded-full', toneBg[tone])} />
    </span>
  )
}

/** Nhan nguon du lieu: REAL / SIMULATED / NOT AVAILABLE (bat buoc phan biet). */
export function SourceTag({ source }: { source: 'REAL' | 'SIMULATED' | 'NOT_AVAILABLE' | 'NOT_CONNECTED' | 'NOT_IMPLEMENTED' }) {
  const m = {
    REAL: ['success', 'Dữ liệu thật'],
    SIMULATED: ['warning', 'Giả lập'],
    NOT_AVAILABLE: ['muted', 'Không có dữ liệu'],
    NOT_CONNECTED: ['muted', 'Chưa kết nối'],
    NOT_IMPLEMENTED: ['muted', 'Chưa hỗ trợ'],
  } as const
  const [tone, txt] = m[source]
  return <Badge tone={tone}>{txt}</Badge>
}

/* ---------------- trang thai rong / loi ---------------- */
export function Empty({ icon, title, hint, className }: { icon?: ReactNode; title: string; hint?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex h-full min-h-[120px] flex-col items-center justify-center gap-2 p-6 text-center', className)}>
      {icon && <div className="text-ink-dim [&>svg]:h-8 [&>svg]:w-8">{icon}</div>}
      <div className="text-sm font-semibold text-ink-muted">{title}</div>
      {hint && <div className="max-w-sm text-xs text-ink-dim">{hint}</div>}
    </div>
  )
}

export function ErrorNote({ msg }: { msg: string }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
      <AlertTriangle className="h-4 w-4 flex-none" /> {msg}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-md bg-card2', className)} />
}

/* ---------------- hop thoai xac nhan ---------------- */
export function Confirm({
  trigger, title, description, confirmText = 'Xác nhận', danger, onConfirm,
}: {
  trigger: ReactNode
  title: string
  description: ReactNode
  confirmText?: string
  danger?: boolean
  onConfirm: () => Promise<unknown> | void
}) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border2 bg-card p-6 shadow-2xl">
          <div className="flex items-start gap-3">
            <div className={cn('rounded-lg p-2', danger ? 'bg-danger-soft text-danger' : 'bg-primary-soft text-primary')}>
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div className="flex-1">
              <Dialog.Title className="text-base font-semibold text-ink">{title}</Dialog.Title>
              <Dialog.Description asChild>
                <div className="mt-1.5 text-sm text-ink-muted">{description}</div>
              </Dialog.Description>
            </div>
            <Dialog.Close className="text-ink-dim hover:text-ink" aria-label="Đóng"><X className="h-4 w-4" /></Dialog.Close>
          </div>
          <div className="mt-6 flex justify-end gap-2">
            <Dialog.Close asChild><Button variant="ghost">Hủy</Button></Dialog.Close>
            <Button
              variant={danger ? 'danger' : 'primary'}
              loading={busy}
              onClick={async () => {
                setBusy(true)
                try { await onConfirm() } finally { setBusy(false); setOpen(false) }
              }}
            >
              {confirmText}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
