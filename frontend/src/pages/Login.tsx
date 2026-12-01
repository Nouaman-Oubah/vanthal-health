import { Lock, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../lib/api'

export default function Login() {
  const { login } = useAuth()
  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { await login(username, password) } catch (err: any) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-full place-items-center bg-page px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex items-center justify-center gap-3">
          <img src="/favicon.svg" alt="" className="h-10 w-10" />
          <div>
            <div className="text-lg font-semibold leading-tight text-ink">Vanthal Health</div>
            <div className="text-xs text-muted">Medical distribution platform</div>
          </div>
        </div>
        <form onSubmit={submit} className="card space-y-4 p-6 shadow-sm">
          <div>
            <h1 className="text-base font-semibold text-ink">Sign in</h1>
            <p className="mt-1 text-xs text-ink-2">Use the account your administrator gave you.</p>
          </div>
          <div>
            <label className="label" htmlFor="u">Username</label>
            <input id="u" className="input" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required />
          </div>
          <div>
            <label className="label" htmlFor="p">Password</label>
            <input id="p" className="input" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required autoFocus />
          </div>
          {error && <div className="rounded-lg bg-critical/10 px-3 py-2 text-sm text-critical" role="alert">{error}</div>}
          <button className="btn btn-primary w-full justify-center" disabled={busy}>
            {busy ? <Loader2 size={16} className="animate-spin" /> : <Lock size={16} />}Sign in
          </button>
        </form>
        <p className="mt-6 text-center text-[11px] text-muted">All records in this system are synthetic demo data.</p>
      </div>
    </div>
  )
}
