import { AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, ChevronLeft, ChevronRight, CircleAlert, Info, Loader2, X, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-2">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, actions, children, className = '', pad = true }:
  { title?: string; subtitle?: string; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 px-5 pt-4">
          <div>
            {title && <h2 className="text-sm font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className={pad ? 'p-5 pt-3' : ''}>{children}</div>
    </section>
  )
}

/** Delta chip: arrow + percent, colored by whether the change is good. */
export function Delta({ value, goodWhenUp = true }: { value: number | null; goodWhenUp?: boolean }) {
  if (value == null || !isFinite(value)) return <span className="text-xs text-muted">no prior data</span>
  const up = value >= 0
  const good = up === goodWhenUp
  const Icon = up ? ArrowUpRight : ArrowDownRight
  return (
    <span className={`inline-flex items-center gap-0.5 text-xs font-medium tabular ${good ? 'text-good-ink' : 'text-critical'}`}>
      <Icon size={14} strokeWidth={2.25} />{Math.abs(value).toFixed(1)}%
    </span>
  )
}

export function StatTile({ label, value, delta, hint, icon, tone }:
  { label: string; value: string; delta?: ReactNode; hint?: string; icon?: ReactNode; tone?: 'good' | 'warning' | 'critical' }) {
  const toneBar = tone === 'critical' ? 'bg-critical' : tone === 'warning' ? 'bg-warning' : tone === 'good' ? 'bg-good' : ''
  return (
    <div className="card relative overflow-hidden px-5 py-4">
      {toneBar && <span className={`absolute inset-y-0 left-0 w-1 ${toneBar}`} />}
      <div className="flex items-center justify-between text-xs font-medium text-ink-2">
        <span>{label}</span>{icon && <span className="text-muted">{icon}</span>}
      </div>
      <div className="mt-2 text-[28px] font-semibold leading-none tracking-tight tabular text-ink">{value}</div>
      <div className="mt-2 flex items-center gap-2 text-xs text-muted">{delta}{hint && <span>{hint}</span>}</div>
    </div>
  )
}

const BADGE: Record<string, string> = {
  good: 'bg-good/12 text-good-ink',
  warning: 'bg-warning/20 text-[#8a5d00] dark:text-warning',
  critical: 'bg-critical/12 text-critical',
  info: 'bg-accent-soft text-accent-ink',
  neutral: 'bg-surface-2 text-ink-2',
}
const BADGE_ICON = { good: CheckCircle2, warning: AlertTriangle, critical: XCircle, info: Info, neutral: CircleAlert }

/** Status badge: always icon + label, never color alone. */
export function Badge({ tone = 'neutral', children, icon = true }: { tone?: keyof typeof BADGE; children: ReactNode; icon?: boolean }) {
  const Icon = BADGE_ICON[tone as keyof typeof BADGE_ICON]
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${BADGE[tone]}`}>
      {icon && <Icon size={12} strokeWidth={2.25} />}{children}
    </span>
  )
}

export const ORDER_TONE: Record<string, keyof typeof BADGE> = {
  Delivered: 'good', Received: 'good', Shipped: 'info', Pending: 'warning', Ordered: 'info', Cancelled: 'neutral',
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted"><Loader2 className="animate-spin" size={16} />{label}…</div>
}

export function ErrorBox({ message }: { message: string }) {
  return <div className="rounded-xl border border-critical/30 bg-critical/8 px-4 py-3 text-sm text-critical">{message}</div>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="py-12 text-center text-sm text-muted">{children}</div>
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const from = total ? (page - 1) * pageSize + 1 : 0
  return (
    <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-ink-2">
      <span className="tabular">{from}–{Math.min(total, page * pageSize)} of {total.toLocaleString()}</span>
      <div className="flex items-center gap-1">
        <button className="btn btn-ghost !px-2 !py-1" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
        <span className="px-2 tabular">Page {page} / {pages}</span>
        <button className="btn btn-ghost !px-2 !py-1" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
      </div>
    </div>
  )
}

export function Drawer({ open, title, subtitle, onClose, children, footer, wide }:
  { open: boolean; title: string; subtitle?: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div className="absolute inset-0 bg-black/30 backdrop-blur-[1px]" onClick={onClose} />
      <aside role="dialog" aria-modal="true" aria-label={title}
        className={`relative flex h-full w-full ${wide ? 'max-w-3xl' : 'max-w-lg'} flex-col border-l border-line bg-surface shadow-2xl`}>
        <header className="flex items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div>
            <h2 className="text-base font-semibold text-ink">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
          </div>
          <button className="rounded-lg p-1 text-muted hover:bg-surface-2 hover:text-ink" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </header>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
        {footer && <footer className="flex items-center justify-end gap-2 border-t border-line px-6 py-3">{footer}</footer>}
      </aside>
    </div>
  )
}

// ---- toasts
type Toast = { id: number; kind: 'ok' | 'error'; text: string }
const ToastCtx = createContext<(kind: Toast['kind'], text: string) => void>(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((kind: Toast['kind'], text: string) => {
    const id = Date.now() + Math.random()
    setItems(x => [...x, { id, kind, text }])
    setTimeout(() => setItems(x => x.filter(t => t.id !== id)), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex flex-col gap-2" aria-live="polite">
        {items.map(t => (
          <div key={t.id} className="card pointer-events-auto flex items-center gap-2 px-4 py-3 text-sm shadow-lg">
            {t.kind === 'ok' ? <CheckCircle2 size={16} className="text-good" /> : <XCircle size={16} className="text-critical" />}
            <span className="text-ink">{t.text}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-[10px] border border-line bg-surface-2 p-0.5" role="tablist">
      {options.map(o => (
        <button key={o.value} role="tab" aria-selected={value === o.value} onClick={() => onChange(o.value)}
          className={`rounded-lg px-3 py-1 text-xs font-medium transition ${value === o.value ? 'bg-surface text-ink shadow-sm' : 'text-ink-2 hover:text-ink'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}
