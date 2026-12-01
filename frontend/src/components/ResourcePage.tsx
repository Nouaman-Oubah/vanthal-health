import { ArrowDown, ArrowUp, Download, Plus, Search, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, canEdit, qs, useApi, useAuth } from '../lib/api'
import { Drawer, Empty, ErrorBox, PageHeader, Pagination, Spinner, useToast } from './ui'

export type Option = { value: string | number; label: string }
export type Field = {
  key: string; label: string
  type?: 'text' | 'number' | 'date' | 'bool' | 'select' | 'email'
  options?: Option[]; required?: boolean; step?: string; half?: boolean
}
export type Column<T> = { key: string; label: string; render?: (row: T) => ReactNode; sortable?: boolean; align?: 'right' }
export type Filter = { key: string; label: string; options: Option[] }

type Props<T> = {
  title: string; subtitle?: string; endpoint: string; columns: Column<T>[]; fields: Field[]
  filters?: Filter[]; defaultSort: string; newDefaults?: Record<string, unknown>
  recordTitle: (row: T) => string; onRowClick?: (row: T) => void; detail?: (row: T) => ReactNode
}

function toCsv(rows: any[], cols: { key: string; label: string }[]) {
  const esc = (v: unknown) => { const s = v == null ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s }
  return [cols.map(c => esc(c.label)).join(','), ...rows.map(r => cols.map(c => esc(r[c.key])).join(','))].join('\n')
}

export function downloadCsv(name: string, rows: any[], cols: { key: string; label: string }[]) {
  const blob = new Blob([toCsv(rows, cols)], { type: 'text/csv;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = `${name}.csv`; a.click()
  URL.revokeObjectURL(a.href)
}

export function FieldInput({ f, value, onChange }: { f: Field; value: any; onChange: (v: any) => void }) {
  const id = `f-${f.key}`
  if (f.type === 'bool') {
    return (
      <label htmlFor={id} className="flex cursor-pointer items-center gap-2 pt-5 text-sm text-ink">
        <input id={id} type="checkbox" className="h-4 w-4 accent-[var(--accent)]" checked={!!value} onChange={e => onChange(e.target.checked)} />
        {f.label}
      </label>
    )
  }
  return (
    <div>
      <label htmlFor={id} className="label">{f.label}{f.required !== false && <span className="text-critical"> *</span>}</label>
      {f.type === 'select' ? (
        <select id={id} className="input" value={value ?? ''} required={f.required !== false}
          onChange={e => { const o = f.options?.find(o => String(o.value) === e.target.value); onChange(o ? o.value : null) }}>
          <option value="">Select…</option>
          {f.options?.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      ) : (
        <input id={id} className="input" type={f.type ?? 'text'} step={f.step} value={value ?? ''} required={f.required !== false}
          onChange={e => onChange(f.type === 'number' ? (e.target.value === '' ? null : Number(e.target.value)) : e.target.value)} />
      )}
    </div>
  )
}

export default function ResourcePage<T extends { id: number }>(p: Props<T>) {
  const { user } = useAuth()
  const editable = canEdit(user)
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [sort, setSort] = useState(p.defaultSort)
  const [page, setPage] = useState(1)
  // any URL param other than ?open= acts as a filter (e.g. /patients?client_id=4)
  const [filters, setFilters] = useState<Record<string, string>>(() =>
    Object.fromEntries([...params.entries()].filter(([k]) => k !== 'open')))
  const hiddenFilters = Object.keys(filters).filter(k => filters[k] && !p.filters?.some(f => f.key === k))
  const [editing, setEditing] = useState<Partial<T> | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => { const t = setTimeout(() => { setDebounced(q); setPage(1) }, 250); return () => clearTimeout(t) }, [q])
  const filterList = Object.entries(filters).filter(([, v]) => v).map(([k, v]) => `${k}:${v}`)
  const url = `/api/${p.endpoint}${qs({ q: debounced, sort, page, page_size: 25, filter: filterList })}`
  const { data, error, loading, reload } = useApi<{ total: number; items: T[] }>(url)

  // open a record from ?open=<id> (used by global search)
  const openId = params.get('open')
  useEffect(() => {
    if (!openId) return
    api<T>(`/api/${p.endpoint}/${openId}`).then(r => setEditing(r)).catch(() => {})
    params.delete('open'); setParams(params, { replace: true })
  }, [openId])  // eslint-disable-line

  const isNew = editing != null && !(editing as T).id
  const toggleSort = (key: string) => setSort(s => (s === key ? `-${key}` : key))

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editing) return
    setSaving(true)
    const body: Record<string, unknown> = {}
    p.fields.forEach(f => { body[f.key] = (editing as any)[f.key] ?? (f.type === 'bool' ? false : null) })
    try {
      if (isNew) await api(`/api/${p.endpoint}`, { method: 'POST', json: body })
      else await api(`/api/${p.endpoint}/${(editing as T).id}`, { method: 'PATCH', json: body })
      toast('ok', isNew ? 'Created' : 'Saved')
      setEditing(null); reload()
    } catch (err: any) { toast('error', err.message) } finally { setSaving(false) }
  }
  const remove = async () => {
    if (!editing || isNew) return
    if (!confirm(`Delete "${p.recordTitle(editing as T)}"? This cannot be undone.`)) return
    try {
      await api(`/api/${p.endpoint}/${(editing as T).id}`, { method: 'DELETE' })
      toast('ok', 'Deleted'); setEditing(null); reload()
    } catch (err: any) { toast('error', err.message) }
  }
  const exportCsv = async () => {
    const all = await api<{ items: T[] }>(`/api/${p.endpoint}${qs({ q: debounced, sort, page: 1, page_size: 500, filter: filterList })}`)
    downloadCsv(p.endpoint, all.items, p.columns.map(c => ({ key: c.key, label: c.label })))
  }

  return (
    <>
      <PageHeader title={p.title} subtitle={p.subtitle} actions={<>
        <button className="btn btn-ghost" onClick={exportCsv}><Download size={16} />Export CSV</button>
        {editable && <button className="btn btn-primary" onClick={() => setEditing({ ...(p.newDefaults ?? {}) } as Partial<T>)}><Plus size={16} />New</button>}
      </>} />

      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <div className="relative min-w-[220px] flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input className="input !pl-9" placeholder={`Search ${p.title.toLowerCase()}…`} value={q} onChange={e => setQ(e.target.value)} aria-label="Search" />
          </div>
          {p.filters?.map(f => (
            <select key={f.key} className="input !w-auto" value={filters[f.key] ?? ''} aria-label={f.label}
              onChange={e => { setFilters(x => ({ ...x, [f.key]: e.target.value })); setPage(1) }}>
              <option value="">{f.label}: all</option>
              {f.options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ))}
          {hiddenFilters.length > 0 && (
            <button className="btn btn-ghost" onClick={() => {
              setFilters(x => { const y = { ...x }; hiddenFilters.forEach(k => delete y[k]); return y })
              setParams({}, { replace: true }); setPage(1)
            }}>Filtered by {hiddenFilters.join(', ').replace(/_id/g, '')} ✕</button>
          )}
        </div>
        {error ? <div className="p-4"><ErrorBox message={error} /></div> : !data ? <Spinner /> : (
          <div className={`overflow-x-auto transition-opacity ${loading ? 'opacity-60' : ''}`}>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-2/60 text-left text-xs font-medium text-ink-2">
                  {p.columns.map(c => (
                    <th key={c.key} className={`whitespace-nowrap px-4 py-2.5 ${c.align === 'right' ? 'text-right' : ''}`}>
                      {c.sortable !== false ? (
                        <button className="inline-flex items-center gap-1 hover:text-ink" onClick={() => toggleSort(c.key)}>
                          {c.label}
                          {sort === c.key && <ArrowUp size={12} />}{sort === `-${c.key}` && <ArrowDown size={12} />}
                        </button>
                      ) : c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map(row => (
                  <tr key={row.id} className="cursor-pointer border-b border-line/70 last:border-0 hover:bg-surface-2/70"
                    onClick={() => (p.onRowClick ? p.onRowClick(row) : setEditing(row))}>
                    {p.columns.map(c => (
                      <td key={c.key} className={`whitespace-nowrap px-4 py-2.5 text-ink ${c.align === 'right' ? 'text-right tabular' : ''}`}>
                        {c.render ? c.render(row) : String((row as any)[c.key] ?? '—')}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.items.length && <Empty>No {p.title.toLowerCase()} match these filters.</Empty>}
          </div>
        )}
        {data && <Pagination page={page} pageSize={25} total={data.total} onPage={setPage} />}
      </div>

      <Drawer open={editing != null} onClose={() => setEditing(null)} wide={!!p.detail && !isNew}
        title={!editing ? '' : isNew ? `New ${p.title.replace(/s$/, '').toLowerCase()}` : p.recordTitle(editing as T)}
        subtitle={isNew ? undefined : editable ? 'Edit the fields and save' : 'Read-only access'}
        footer={editable ? <>
          {!isNew && <button className="btn btn-danger mr-auto" onClick={remove}><Trash2 size={16} />Delete</button>}
          <button className="btn btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
          <button className="btn btn-primary" form="resource-form" disabled={saving}>{saving ? 'Saving…' : isNew ? 'Create' : 'Save changes'}</button>
        </> : undefined}>
        {editing && (
          <>
            <form id="resource-form" onSubmit={save}>
              <fieldset disabled={!editable} className="grid grid-cols-2 gap-4">
                {p.fields.map(f => (
                  <div key={f.key} className={f.half ? '' : 'col-span-2'}>
                    <FieldInput f={f} value={(editing as any)[f.key]} onChange={v => setEditing(x => ({ ...x!, [f.key]: v }))} />
                  </div>
                ))}
              </fieldset>
            </form>
            {!isNew && p.detail && <div className="mt-8">{p.detail(editing as T)}</div>}
          </>
        )}
      </Drawer>
    </>
  )
}
