import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

export type User = { username: string; full_name: string; role: 'admin' | 'manager' | 'viewer' }

const TOKEN_KEY = 'vh_token'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) }
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) headers.Authorization = `Bearer ${token}`
  let body = init.body
  if (init.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(init.json) }
  const res = await fetch(path, { ...init, headers, body })
  if (res.status === 401 && !path.endsWith('/login')) {
    localStorage.removeItem(TOKEN_KEY)
    window.dispatchEvent(new Event('vh-logout'))
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const d = await res.json()
      msg = typeof d.detail === 'string' ? d.detail : Array.isArray(d.detail) ? d.detail.map((x: any) => `${x.loc?.at(-1)}: ${x.msg}`).join(', ') : msg
    } catch { /* not json */ }
    throw new ApiError(res.status, msg)
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

export function qs(params: Record<string, unknown>): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    if (Array.isArray(v)) v.forEach(x => sp.append(k, String(x)))
    else sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ''
}

/** Fetch on mount and whenever `path` changes. */
export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | undefined>()
  const [error, setError] = useState<string | undefined>()
  const [loading, setLoading] = useState(false)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!path) return
    let alive = true
    setLoading(true)
    api<T>(path).then(d => { if (alive) { setData(d); setError(undefined) } })
      .catch(e => { if (alive) setError(e.message) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [path, tick])
  const reload = useCallback(() => setTick(t => t + 1), [])
  return { data, error, loading, reload }
}

type AuthCtx = { user: User | null; ready: boolean; login: (u: string, p: string) => Promise<void>; logout: () => void }
const Ctx = createContext<AuthCtx>(null!)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  useEffect(() => {
    if (!localStorage.getItem(TOKEN_KEY)) { setReady(true); return }
    api<User>('/api/auth/me').then(setUser).catch(() => setUser(null)).finally(() => setReady(true))
  }, [])
  useEffect(() => {
    const h = () => setUser(null)
    window.addEventListener('vh-logout', h)
    return () => window.removeEventListener('vh-logout', h)
  }, [])
  const login = async (username: string, password: string) => {
    const r = await api<{ token: string; user: User }>('/api/auth/login', { method: 'POST', json: { username, password } })
    localStorage.setItem(TOKEN_KEY, r.token)
    setUser(r.user)
  }
  const logout = () => { localStorage.removeItem(TOKEN_KEY); setUser(null) }
  return <Ctx.Provider value={{ user, ready, login, logout }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
export const canEdit = (u: User | null) => u?.role === 'admin' || u?.role === 'manager'
