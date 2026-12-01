import {
  Boxes, Building2, ClipboardList, Contact, LayoutDashboard, LogOut, Menu, Moon, Package, ScanSearch,
  Search, Stethoscope, Sun, Truck, Users, X,
} from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { api, useAuth } from '../lib/api'

const NAV: { section: string; items: { to: string; label: string; icon: ReactNode }[] }[] = [
  { section: 'Insights', items: [{ to: '/', label: 'Dashboard', icon: <LayoutDashboard size={18} /> }] },
  {
    section: 'Operations', items: [
      { to: '/inventory', label: 'Inventory', icon: <Boxes size={18} /> },
      { to: '/sales-orders', label: 'Sales orders', icon: <ClipboardList size={18} /> },
      { to: '/purchase-orders', label: 'Purchase orders', icon: <Truck size={18} /> },
      { to: '/trace', label: 'Lot traceability', icon: <ScanSearch size={18} /> },
    ],
  },
  {
    section: 'Directory', items: [
      { to: '/products', label: 'Products', icon: <Package size={18} /> },
      { to: '/partners', label: 'Partners', icon: <Building2 size={18} /> },
      { to: '/clients', label: 'Clients', icon: <Contact size={18} /> },
      { to: '/patients', label: 'Patients', icon: <Stethoscope size={18} /> },
      { to: '/employees', label: 'Employees', icon: <Users size={18} /> },
    ],
  },
]

function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('theme', dark ? 'dark' : 'light')
  }, [dark])
  return [dark, setDark] as const
}

type Hit = { type: string; id: number; label: string; sub: string; to: string }

function GlobalSearch() {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [active, setActive] = useState(0)
  const nav = useNavigate()
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setOpen(true) }
    }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [])
  useEffect(() => { if (open) setTimeout(() => input.current?.focus(), 0); else { setQ(''); setHits([]) } }, [open])
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return }
    const t = setTimeout(() => api<Hit[]>(`/api/search?q=${encodeURIComponent(q.trim())}`).then(h => { setHits(h); setActive(0) }).catch(() => {}), 180)
    return () => clearTimeout(t)
  }, [q])
  const go = (h: Hit) => { setOpen(false); nav(h.to) }

  return (
    <>
      <button onClick={() => setOpen(true)}
        className="flex w-full max-w-md items-center gap-2 rounded-[10px] border border-line bg-surface px-3 py-2 text-sm text-muted hover:border-[var(--axis)]">
        <Search size={16} /><span className="flex-1 text-left">Search products, patients, clients, lots…</span>
        <kbd className="hidden rounded border border-line px-1.5 text-[10px] sm:inline">Ctrl K</kbd>
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 px-4 pt-[12vh]" onClick={() => setOpen(false)}>
          <div className="card w-full max-w-xl overflow-hidden shadow-2xl" onClick={e => e.stopPropagation()}>
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search size={18} className="text-muted" />
              <input ref={input} value={q} onChange={e => setQ(e.target.value)} placeholder="Type a name, SKU, file number or lot (e.g. L26Q3-…)"
                className="h-12 flex-1 bg-transparent text-sm text-ink outline-none"
                onKeyDown={e => {
                  if (e.key === 'Escape') setOpen(false)
                  if (e.key === 'ArrowDown') { e.preventDefault(); setActive(a => Math.min(hits.length - 1, a + 1)) }
                  if (e.key === 'ArrowUp') { e.preventDefault(); setActive(a => Math.max(0, a - 1)) }
                  if (e.key === 'Enter' && hits[active]) go(hits[active])
                }} />
            </div>
            <ul className="max-h-80 overflow-y-auto py-1">
              {hits.map((h, i) => (
                <li key={h.type + h.id + h.label}>
                  <button onMouseEnter={() => setActive(i)} onClick={() => go(h)}
                    className={`flex w-full items-center gap-3 px-4 py-2 text-left text-sm ${i === active ? 'bg-accent-soft' : ''}`}>
                    <span className="w-16 shrink-0 text-[11px] font-medium uppercase tracking-wide text-muted">{h.type}</span>
                    <span className="flex-1 truncate text-ink">{h.label}</span>
                    <span className="truncate text-xs text-muted">{h.sub}</span>
                  </button>
                </li>
              ))}
              {q.length >= 2 && !hits.length && <li className="px-4 py-6 text-center text-sm text-muted">No matches</li>}
              {q.length < 2 && <li className="px-4 py-6 text-center text-sm text-muted">Start typing to search everything</li>}
            </ul>
          </div>
        </div>
      )}
    </>
  )
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const [dark, setDark] = useTheme()
  const [mobileOpen, setMobileOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setMobileOpen(false), [loc.pathname])

  const sidebar = (
    <nav className="flex h-full flex-col gap-6 px-3 py-5" aria-label="Main">
      <div className="flex items-center gap-2.5 px-3">
        <img src="/favicon.svg" alt="" className="h-8 w-8" />
        <div>
          <div className="text-[15px] font-semibold leading-tight text-ink">Vanthal Health</div>
          <div className="text-[11px] text-muted">Medical distribution</div>
        </div>
      </div>
      {NAV.map(g => (
        <div key={g.section}>
          <div className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-muted">{g.section}</div>
          <ul className="space-y-0.5">
            {g.items.map(i => (
              <li key={i.to}>
                <NavLink to={i.to} end={i.to === '/'}
                  className={({ isActive }) => `flex items-center gap-3 rounded-[10px] px-3 py-2 text-sm transition ${isActive ? 'bg-accent-soft font-medium text-accent-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink'}`}>
                  {i.icon}{i.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <div className="mt-auto rounded-xl border border-line bg-surface-2 p-3 text-[11px] leading-relaxed text-ink-2">
        All patient, client and partner records in this system are <b>synthetic demo data</b>.
      </div>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-line bg-surface lg:block">{sidebar}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/30" onClick={() => setMobileOpen(false)} />
          <aside className="relative h-full w-64 border-r border-line bg-surface">
            <button className="absolute right-3 top-4 p-1 text-muted" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-page/85 px-4 py-3 backdrop-blur lg:px-8">
          <button className="rounded-lg p-1.5 text-ink-2 hover:bg-surface-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <GlobalSearch />
          <div className="ml-auto flex items-center gap-2">
            <button className="rounded-[10px] p-2 text-ink-2 hover:bg-surface-2" onClick={() => setDark(!dark)} aria-label="Toggle dark mode" title="Toggle theme">
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <div className="hidden text-right sm:block">
              <div className="text-sm font-medium leading-tight text-ink">{user?.full_name}</div>
              <div className="text-[11px] capitalize text-muted">{user?.role}</div>
            </div>
            <div className="grid h-9 w-9 place-items-center rounded-full bg-accent text-sm font-semibold text-white">
              {user?.full_name?.[0] ?? '?'}
            </div>
            <button className="rounded-[10px] p-2 text-ink-2 hover:bg-surface-2" onClick={logout} aria-label="Sign out" title="Sign out"><LogOut size={18} /></button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-8">
          <div className="mx-auto max-w-[1400px]">{children}</div>
        </main>
      </div>
    </div>
  )
}
