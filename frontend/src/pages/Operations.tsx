import { ArrowLeft, Download, PackageCheck, ScanSearch, Search, Snowflake } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { downloadCsv } from '../components/ResourcePage'
import { Badge, Card, Drawer, Empty, ErrorBox, ORDER_TONE, PageHeader, Pagination, Segmented, Spinner, StatTile, useToast } from '../components/ui'
import { api, canEdit, qs, useApi, useAuth } from '../lib/api'
import { date, dec, mad, madShort, num } from '../lib/format'
import { useLookups } from './Directory'

function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <div className="relative min-w-[220px] flex-1">
      <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
      <input className="input !pl-9" placeholder={placeholder} value={value} onChange={e => onChange(e.target.value)} aria-label="Search" />
    </div>
  )
}

function useDebounced<T>(v: T, ms = 250) {
  const [d, setD] = useState(v)
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t) }, [v, ms])
  return d
}

const th = 'whitespace-nowrap px-4 py-2.5 text-left text-xs font-medium text-ink-2'
const td = 'whitespace-nowrap px-4 py-2.5 text-ink'

// ============================================================================ inventory
type InvRow = { id: number; sku: string; name: string; category: string; partner: string; quantity: number; reorder_point: number
  status: 'ok' | 'low' | 'out'; stock_value: number; next_expiry: string | null; expiring_soon: boolean; lots: number
  by_warehouse: Record<string, number>; days_of_cover: number | null; cold_chain: boolean }

export function InventoryPage() {
  const [params] = useSearchParams()
  const lk = useLookups()
  const { user } = useAuth()
  const toast = useToast()
  const [status, setStatus] = useState(params.get('status') ?? '')
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [warehouse, setWarehouse] = useState('')
  const dq = useDebounced(q)
  const { data, error, reload } = useApi<InvRow[]>(`/api/inventory${qs({ q: dq, category, warehouse_id: warehouse, status })}`)
  const [open, setOpen] = useState<InvRow | null>(null)
  const lots = useApi<any[]>(open ? `/api/inventory/lots?product_id=${open.id}` : null)
  const whs = lk?.warehouses ?? []

  const adjust = async (lot: any) => {
    const v = prompt(`New counted quantity for lot ${lot.lot_number} (${lot.warehouse})`, String(lot.quantity))
    if (v == null) return
    const reason = prompt('Reason for the adjustment (e.g. cycle count, damaged)') ?? ''
    try {
      await api(`/api/inventory/lots/${lot.id}/adjust`, { method: 'POST', json: { quantity: Number(v), reason } })
      toast('ok', 'Stock adjusted'); lots.reload(); reload()
    } catch (e: any) { toast('error', e.message) }
  }

  const totals = data && {
    value: data.reduce((s, r) => s + r.stock_value, 0),
    low: data.filter(r => r.status !== 'ok').length,
    exp: data.filter(r => r.expiring_soon).length,
  }

  return (
    <>
      <PageHeader title="Inventory" subtitle="Stock on hand by product, warehouse and lot"
        actions={<button className="btn btn-ghost" disabled={!data} onClick={() => data && downloadCsv('inventory', data, [
          { key: 'sku', label: 'SKU' }, { key: 'name', label: 'Product' }, { key: 'category', label: 'Category' }, { key: 'quantity', label: 'On hand' },
          { key: 'reorder_point', label: 'Reorder point' }, { key: 'status', label: 'Status' }, { key: 'next_expiry', label: 'Next expiry' }, { key: 'stock_value', label: 'Value (MAD)' }])}>
          <Download size={16} />Export CSV</button>} />
      {totals && (
        <div className="mb-4 grid grid-cols-3 gap-4">
          <StatTile label="Value of listed stock" value={`${madShort(totals.value)} MAD`} />
          <StatTile label="Low or out of stock" value={num(totals.low)} tone={totals.low ? 'warning' : 'good'} />
          <StatTile label="Expiring within 60 days" value={num(totals.exp)} tone={totals.exp ? 'critical' : 'good'} />
        </div>
      )}
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <SearchBox value={q} onChange={setQ} placeholder="Search product or SKU…" />
          <select className="input !w-auto" value={category} onChange={e => setCategory(e.target.value)} aria-label="Category">
            <option value="">Category: all</option>{lk?.categories.map(c => <option key={c}>{c}</option>)}
          </select>
          <select className="input !w-auto" value={warehouse} onChange={e => setWarehouse(e.target.value)} aria-label="Warehouse">
            <option value="">Warehouse: all</option>{whs.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
          <Segmented value={status} onChange={setStatus} options={[{ value: '', label: 'All' }, { value: 'low', label: 'Low stock' }, { value: 'expiring', label: 'Expiring' }]} />
        </div>
        {error ? <div className="p-4"><ErrorBox message={error} /></div> : !data ? <Spinner /> : !data.length ? <Empty>Nothing matches.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line bg-surface-2/60">
                <th className={th}>Product</th><th className={th}>Category</th>
                {whs.map(w => <th key={w.code} className={`${th} !text-right`}>{w.code}</th>)}
                <th className={`${th} !text-right`}>On hand</th><th className={`${th} !text-right`}>Reorder at</th>
                <th className={`${th} !text-right`}>Days of cover</th><th className={th}>Next expiry</th><th className={th}>Status</th>
              </tr></thead>
              <tbody>{data.map(r => (
                <tr key={r.id} className="cursor-pointer border-b border-line/70 last:border-0 hover:bg-surface-2/70" onClick={() => setOpen(r)}>
                  <td className={td}>
                    <div className="flex items-center gap-1.5 font-medium">{r.name}{r.cold_chain && <Snowflake size={13} className="text-accent" aria-label="Cold chain" />}</div>
                    <div className="font-mono text-[11px] text-muted">{r.sku}</div>
                  </td>
                  <td className={`${td} text-ink-2`}>{r.category}</td>
                  {whs.map(w => <td key={w.code} className={`${td} text-right tabular text-ink-2`}>{num(r.by_warehouse[w.code] ?? 0)}</td>)}
                  <td className={`${td} text-right font-medium tabular`}>{num(r.quantity)}</td>
                  <td className={`${td} text-right tabular text-ink-2`}>{num(r.reorder_point)}</td>
                  <td className={`${td} text-right tabular`}>{r.days_of_cover == null ? '—' : `${r.days_of_cover} d`}</td>
                  <td className={td}>{r.expiring_soon ? <Badge tone="critical">{date(r.next_expiry)}</Badge> : <span className="text-ink-2">{date(r.next_expiry)}</span>}</td>
                  <td className={td}>{r.status === 'out' ? <Badge tone="critical">Out of stock</Badge> : r.status === 'low' ? <Badge tone="warning">Low</Badge> : <Badge tone="good">OK</Badge>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </div>

      <Drawer open={!!open} onClose={() => setOpen(null)} title={open?.name ?? ''} subtitle={`${open?.sku} · ${open?.partner}`} wide>
        {!lots.data ? <Spinner /> : (
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line"><th className={th}>Lot</th><th className={th}>Warehouse</th><th className={`${th} !text-right`}>Qty</th><th className={th}>Expiry</th><th className={th}></th></tr></thead>
            <tbody>{lots.data.map(l => (
              <tr key={l.id} className="border-b border-line/70">
                <td className={td}><Link className="font-mono text-xs text-accent-ink hover:underline" to={`/trace?lot=${l.lot_number}`}>{l.lot_number}</Link></td>
                <td className={`${td} text-ink-2`}>{l.warehouse}</td>
                <td className={`${td} text-right tabular`}>{num(l.quantity)}</td>
                <td className={td}>{l.days_to_expiry <= 60 ? <Badge tone="critical">{date(l.expiry_date)} · {l.days_to_expiry} d</Badge> : date(l.expiry_date)}</td>
                <td className={`${td} text-right`}>{canEdit(user) && <button className="btn btn-ghost !py-1 text-xs" onClick={() => adjust(l)}>Adjust</button>}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Drawer>
    </>
  )
}

// ============================================================================ sales orders
export function SalesOrdersPage() {
  const [params] = useSearchParams()
  const { user } = useAuth()
  const toast = useToast()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const clientId = params.get('client_id') ?? ''
  const dq = useDebounced(q)
  useEffect(() => setPage(1), [dq, status])
  const { data, error, reload } = useApi<any>(`/api/sales-orders${qs({ q: dq, status, page, client_id: clientId })}`)
  const [openId, setOpenId] = useState<number | null>(null)
  const detail = useApi<any>(openId ? `/api/sales-orders/${openId}` : null)

  const setOrderStatus = async (s: string) => {
    try { await api(`/api/sales-orders/${openId}/status`, { method: 'PATCH', json: { status: s } }); toast('ok', `Marked ${s}`); detail.reload(); reload() }
    catch (e: any) { toast('error', e.message) }
  }

  return (
    <>
      <PageHeader title="Sales orders" subtitle="Orders from pharmacies, clinics and hospitals" />
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <SearchBox value={q} onChange={setQ} placeholder="Order number or client…" />
          <Segmented value={status} onChange={setStatus} options={['', 'Pending', 'Shipped', 'Delivered', 'Cancelled'].map(s => ({ value: s, label: s || 'All' }))} />
          {clientId && <Link to="/sales-orders" className="btn btn-ghost">Filtered by client ✕</Link>}
        </div>
        {error ? <div className="p-4"><ErrorBox message={error} /></div> : !data ? <Spinner /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line bg-surface-2/60">
                <th className={th}>Order</th><th className={th}>Date</th><th className={th}>Client</th><th className={th}>Sales rep</th>
                <th className={`${th} !text-right`}>Lines</th><th className={`${th} !text-right`}>Amount (MAD)</th><th className={th}>Status</th>
              </tr></thead>
              <tbody>{data.items.map((o: any) => (
                <tr key={o.id} className="cursor-pointer border-b border-line/70 last:border-0 hover:bg-surface-2/70" onClick={() => setOpenId(o.id)}>
                  <td className={`${td} font-mono text-xs`}>{o.number}</td>
                  <td className={`${td} text-ink-2`}>{date(o.order_date)}</td>
                  <td className={td}><span className="font-medium">{o.client}</span> <span className="text-xs text-muted">{o.city}</span></td>
                  <td className={`${td} text-ink-2`}>{o.sales_rep ?? '—'}</td>
                  <td className={`${td} text-right tabular`}>{o.lines}</td>
                  <td className={`${td} text-right tabular`}>{dec(o.amount)}</td>
                  <td className={td}><Badge tone={ORDER_TONE[o.status]}>{o.status}</Badge></td>
                </tr>
              ))}</tbody>
            </table>
            {!data.items.length && <Empty>No orders.</Empty>}
            <Pagination page={page} pageSize={25} total={data.total} onPage={setPage} />
          </div>
        )}
      </div>
      <Drawer open={!!openId} onClose={() => setOpenId(null)} wide title={detail.data?.number ?? 'Order'}
        subtitle={detail.data ? `${detail.data.client.name} · ${date(detail.data.order_date)} · ships from ${detail.data.warehouse}` : ''}
        footer={canEdit(user) && detail.data && detail.data.status !== 'Cancelled' && detail.data.status !== 'Delivered' ? <>
          <button className="btn btn-danger mr-auto" onClick={() => setOrderStatus('Cancelled')}>Cancel order</button>
          {detail.data.status === 'Pending' && <button className="btn btn-primary" onClick={() => setOrderStatus('Shipped')}>Mark shipped</button>}
          {detail.data.status === 'Shipped' && <button className="btn btn-primary" onClick={() => setOrderStatus('Delivered')}>Mark delivered</button>}
        </> : undefined}>
        {!detail.data ? <Spinner /> : <OrderLines lines={detail.data.lines} priceKey="unit_price" showLot />}
      </Drawer>
    </>
  )
}

function OrderLines({ lines, priceKey, showLot }: { lines: any[]; priceKey: string; showLot?: boolean }) {
  const total = lines.reduce((s, l) => s + l.amount, 0)
  return (
    <table className="w-full text-sm">
      <thead><tr className="border-b border-line"><th className={th}>Product</th>{showLot && <th className={th}>Lot</th>}
        <th className={`${th} !text-right`}>Qty</th><th className={`${th} !text-right`}>Unit</th><th className={`${th} !text-right`}>Amount</th></tr></thead>
      <tbody>{lines.map((l, i) => (
        <tr key={i} className="border-b border-line/70">
          <td className={td}><div className="font-medium">{l.product}</div><div className="font-mono text-[11px] text-muted">{l.sku}</div></td>
          {showLot && <td className={td}><Link className="font-mono text-xs text-accent-ink hover:underline" to={`/trace?lot=${l.lot_number}`}>{l.lot_number}</Link></td>}
          <td className={`${td} text-right tabular`}>{num(l.quantity)}</td>
          <td className={`${td} text-right tabular`}>{dec(l[priceKey])}</td>
          <td className={`${td} text-right tabular`}>{dec(l.amount)}</td>
        </tr>
      ))}</tbody>
      <tfoot><tr><td colSpan={showLot ? 4 : 3} className={`${td} text-right font-medium`}>Total</td><td className={`${td} text-right font-semibold tabular`}>{mad(total)}</td></tr></tfoot>
    </table>
  )
}

// ============================================================================ purchase orders
export function PurchaseOrdersPage() {
  const [params] = useSearchParams()
  const lk = useLookups()
  const { user } = useAuth()
  const toast = useToast()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [partner, setPartner] = useState(params.get('partner_id') ?? '')
  const [late, setLate] = useState(params.get('late_only') === 'true')
  const [page, setPage] = useState(1)
  const dq = useDebounced(q)
  useEffect(() => setPage(1), [dq, status, partner, late])
  const { data, error, reload } = useApi<any>(`/api/purchase-orders${qs({ q: dq, status, partner_id: partner, late_only: late || undefined, page })}`)
  const [openId, setOpenId] = useState<number | null>(null)
  const detail = useApi<any>(openId ? `/api/purchase-orders/${openId}` : null)

  const receive = async () => {
    try { await api(`/api/purchase-orders/${openId}/receive`, { method: 'POST' }); toast('ok', 'Received into stock'); detail.reload(); reload() }
    catch (e: any) { toast('error', e.message) }
  }

  return (
    <>
      <PageHeader title="Purchase orders" subtitle="What we buy from partners, and whether it arrives on time" />
      <div className="card overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <SearchBox value={q} onChange={setQ} placeholder="PO number or partner…" />
          <select className="input !w-auto" value={partner} onChange={e => setPartner(e.target.value)} aria-label="Partner">
            <option value="">Partner: all</option>{lk?.partners.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          <Segmented value={status} onChange={setStatus} options={['', 'Ordered', 'Received', 'Cancelled'].map(s => ({ value: s, label: s || 'All' }))} />
          <label className="flex items-center gap-2 px-2 text-sm text-ink-2"><input type="checkbox" className="accent-[var(--accent)]" checked={late} onChange={e => setLate(e.target.checked)} />Late only</label>
        </div>
        {error ? <div className="p-4"><ErrorBox message={error} /></div> : !data ? <Spinner /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line bg-surface-2/60">
                <th className={th}>PO</th><th className={th}>Partner</th><th className={th}>To</th><th className={th}>Ordered</th><th className={th}>Promised</th>
                <th className={th}>Received</th><th className={`${th} !text-right`}>Amount (MAD)</th><th className={th}>Status</th>
              </tr></thead>
              <tbody>{data.items.map((o: any) => (
                <tr key={o.id} className="cursor-pointer border-b border-line/70 last:border-0 hover:bg-surface-2/70" onClick={() => setOpenId(o.id)}>
                  <td className={`${td} font-mono text-xs`}>{o.number}</td>
                  <td className={`${td} font-medium`}>{o.partner}</td>
                  <td className={`${td} text-ink-2`}>{o.warehouse}</td>
                  <td className={`${td} text-ink-2`}>{date(o.order_date)}</td>
                  <td className={`${td} text-ink-2`}>{date(o.expected_date)}</td>
                  <td className={td}>{o.received_date ? date(o.received_date) : '—'}{o.delay_days > 0 && <span className="ml-2"><Badge tone="warning">{o.delay_days} d late</Badge></span>}</td>
                  <td className={`${td} text-right tabular`}>{dec(o.amount)}</td>
                  <td className={td}><Badge tone={ORDER_TONE[o.status]}>{o.status}</Badge></td>
                </tr>
              ))}</tbody>
            </table>
            {!data.items.length && <Empty>No purchase orders.</Empty>}
            <Pagination page={page} pageSize={25} total={data.total} onPage={setPage} />
          </div>
        )}
      </div>
      <Drawer open={!!openId} onClose={() => setOpenId(null)} wide title={detail.data?.number ?? 'Purchase order'}
        subtitle={detail.data ? `${detail.data.partner.name} → ${detail.data.warehouse} · promised ${date(detail.data.expected_date)}` : ''}
        footer={canEdit(user) && detail.data?.status === 'Ordered' ? <button className="btn btn-primary" onClick={receive}><PackageCheck size={16} />Receive into stock</button> : undefined}>
        {!detail.data ? <Spinner /> : <OrderLines lines={detail.data.lines} priceKey="unit_cost" />}
      </Drawer>
    </>
  )
}

// ============================================================================ traceability
export function TracePage() {
  const [params, setParams] = useSearchParams()
  const lot = params.get('lot') ?? ''
  const [input, setInput] = useState(lot)
  const { data, error, loading } = useApi<any>(lot ? `/api/trace/${encodeURIComponent(lot)}` : null)
  useEffect(() => setInput(lot), [lot])

  return (
    <>
      <PageHeader title="Lot traceability" subtitle="For recalls: find every client and patient who received a given lot" />
      <form className="card mb-4 flex flex-wrap items-center gap-2 p-3" onSubmit={e => { e.preventDefault(); setParams({ lot: input.trim().toUpperCase() }) }}>
        <div className="relative min-w-[240px] flex-1">
          <ScanSearch size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input className="input !pl-9 font-mono" placeholder="Lot number, e.g. L26Q2-0021" value={input} onChange={e => setInput(e.target.value)} aria-label="Lot number" />
        </div>
        <button className="btn btn-primary">Trace lot</button>
      </form>
      {!lot && <Card><Empty>Enter a lot number, or click any lot link in inventory, orders or a patient record.</Empty></Card>}
      {lot && loading && !data && <Spinner />}
      {lot && error && <ErrorBox message={error} />}
      {data && !error && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <StatTile label="Product" value={data.product.sku} hint={data.product.name} />
            <StatTile label="Units still in our warehouses" value={num(data.stock.reduce((s: number, x: any) => s + x.quantity, 0))} />
            <StatTile label="Clients who received it" value={num(data.clients.length)} tone={data.clients.length ? 'warning' : 'good'} />
            <StatTile label="Patients who received it" value={num(data.patients.length)} tone={data.patients.length ? 'critical' : 'good'} />
          </div>
          <Card title="Clients to contact" pad={false}>
            {!data.clients.length ? <Empty>No client received this lot.</Empty> : (
              <table className="w-full text-sm"><thead><tr className="border-y border-line bg-surface-2/60">
                <th className={th}>Client</th><th className={th}>City</th><th className={th}>Phone</th><th className={`${th} !text-right`}>Orders</th><th className={`${th} !text-right`}>Units</th><th className={th}>Last delivery</th></tr></thead>
                <tbody>{data.clients.map((c: any) => (
                  <tr key={c.id} className="border-b border-line/70"><td className={`${td} font-medium`}><Link className="hover:text-accent" to={`/clients?open=${c.id}`}>{c.name}</Link></td><td className={`${td} text-ink-2`}>{c.city}</td>
                    <td className={`${td} text-ink-2`}>{c.phone}</td><td className={`${td} text-right tabular`}>{c.orders}</td><td className={`${td} text-right tabular`}>{num(c.units)}</td><td className={td}>{date(c.last_date)}</td></tr>
                ))}</tbody></table>
            )}
          </Card>
          <Card title="Patients who received this lot" pad={false}>
            {!data.patients.length ? <Empty>No patient dispensations recorded for this lot.</Empty> : (
              <table className="w-full text-sm"><thead><tr className="border-y border-line bg-surface-2/60">
                <th className={th}>File #</th><th className={th}>Patient</th><th className={th}>Phone</th><th className={th}>Treated at</th><th className={th}>Prescriber</th><th className={th}>Date</th></tr></thead>
                <tbody>{data.patients.map((p: any, i: number) => (
                  <tr key={i} className="border-b border-line/70"><td className={`${td} font-mono text-xs`}>{p.file_number}</td>
                    <td className={`${td} font-medium`}><Link className="hover:text-accent" to={`/patients/${p.id}`}>{p.name}</Link></td><td className={`${td} text-ink-2`}>{p.phone}</td>
                    <td className={`${td} text-ink-2`}>{p.client}</td><td className={`${td} text-ink-2`}>{p.prescriber}</td><td className={td}>{date(p.date)}</td></tr>
                ))}</tbody></table>
            )}
          </Card>
        </div>
      )}
    </>
  )
}

// ============================================================================ patient detail
export function PatientDetailPage() {
  const { id } = useParams()
  const nav = useNavigate()
  const p = useApi<any>(`/api/patients/${id}`)
  const h = useApi<any[]>(`/api/patients/${id}/history`)
  if (p.error) return <ErrorBox message={p.error} />
  if (!p.data) return <Spinner />
  const pt = p.data
  const info: [string, string][] = [
    ['File number', pt.file_number], ['Age', `${pt.age} years (${date(pt.birth_date)})`], ['Sex', pt.sex === 'F' ? 'Female' : 'Male'],
    ['Phone', pt.phone], ['City', pt.city], ['Insurance', pt.insurance], ['Main condition', pt.condition], ['Treated at', pt.client_name],
  ]
  return (
    <>
      <button className="mb-4 inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink" onClick={() => nav(-1)}><ArrowLeft size={16} />Back</button>
      <PageHeader title={`${pt.first_name} ${pt.last_name}`} subtitle={`${pt.condition} · ${pt.client_name}`}
        actions={<Link className="btn btn-ghost" to={`/patients?open=${pt.id}`}>Edit record</Link>} />
      <div className="grid gap-4 xl:grid-cols-3">
        <Card title="Patient information">
          <dl className="space-y-3 text-sm">
            {info.map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="text-ink-2">{k}</dt><dd className="text-right text-ink">{v}</dd></div>)}
          </dl>
        </Card>
        <Card title="Products received" subtitle="Each line traces back to a supplier lot" className="xl:col-span-2" pad={false}>
          {!h.data ? <Spinner /> : !h.data.length ? <Empty>No products recorded for this patient yet.</Empty> : (
            <table className="w-full text-sm"><thead><tr className="border-y border-line bg-surface-2/60">
              <th className={th}>Date</th><th className={th}>Product</th><th className={th}>Lot</th><th className={`${th} !text-right`}>Qty</th><th className={th}>Prescriber</th></tr></thead>
              <tbody>{h.data.map(d => (
                <tr key={d.id} className="border-b border-line/70"><td className={`${td} text-ink-2`}>{date(d.date)}</td>
                  <td className={td}><div className="font-medium">{d.product}</div><div className="font-mono text-[11px] text-muted">{d.sku}</div></td>
                  <td className={td}><Link className="font-mono text-xs text-accent-ink hover:underline" to={`/trace?lot=${d.lot_number}`}>{d.lot_number}</Link></td>
                  <td className={`${td} text-right tabular`}>{d.quantity}</td><td className={`${td} text-ink-2`}>{d.prescriber}</td></tr>
              ))}</tbody></table>
          )}
        </Card>
      </div>
    </>
  )
}
