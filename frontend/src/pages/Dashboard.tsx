import { AlarmClock, Boxes, CalendarClock, PackageX, Truck } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, Delta, ErrorBox, PageHeader, Segmented, Spinner, StatTile } from '../components/ui'
import { qs, useApi } from '../lib/api'
import { iso, madShort, monthLabel, num, pctChange } from '../lib/format'
import { useLookups } from './Directory'

type Period = '30d' | '90d' | '12m' | 'ytd'
const PERIODS: { value: Period; label: string }[] = [
  { value: '30d', label: '30 days' }, { value: '90d', label: '90 days' }, { value: 'ytd', label: 'Year to date' }, { value: '12m', label: '12 months' },
]

function rangeFor(p: Period) {
  const to = new Date(); to.setDate(to.getDate() - 1)
  const from = new Date(to)
  if (p === '30d') from.setDate(to.getDate() - 29)
  else if (p === '90d') from.setDate(to.getDate() - 89)
  else if (p === 'ytd') { from.setMonth(0, 1) }
  else { from.setMonth(to.getMonth() - 11, 1) }
  return { date_from: iso(from), date_to: iso(to) }
}

const axisProps = { axisLine: false, tickLine: false, tick: { fill: 'var(--muted)', fontSize: 11 } } as const

function Tip({ active, payload, label, fmt }: any) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload
  return (
    <div className="viz-tip">
      <div className="mb-1 font-medium text-ink">{row._label ?? label}</div>
      {fmt(row).map(([k, v]: [string, string]) => (
        <div key={k} className="flex justify-between gap-6 text-ink-2"><span>{k}</span><span className="tabular text-ink">{v}</span></div>
      ))}
    </div>
  )
}

function HBars({ data, valueKey, labelKey, fmt, tip, height }: { data: any[]; valueKey: string; labelKey: string; fmt: (v: number) => string; tip: (r: any) => [string, string][]; height?: number }) {
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(160, data.length * 34)}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 56, top: 0, bottom: 0 }} barCategoryGap={8}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey={labelKey} width={190} {...axisProps} tick={{ fill: 'var(--ink-2)', fontSize: 12 }} interval={0} />
        <Tooltip cursor={{ fill: 'var(--surface-2)' }} content={<Tip fmt={tip} />} />
        <Bar dataKey={valueKey} fill="var(--series-1)" radius={[0, 4, 4, 0]} maxBarSize={20} isAnimationActive={false}>
          <LabelList dataKey={valueKey} position="right" formatter={fmt} style={{ fill: 'var(--ink-2)', fontSize: 11 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

export default function Dashboard() {
  const [period, setPeriod] = useState<Period>('12m')
  const [category, setCategory] = useState('')
  const [by, setBy] = useState<'revenue' | 'units'>('revenue')
  const lk = useLookups()
  const range = useMemo(() => rangeFor(period), [period])
  const p = { ...range, category }

  const ov = useApi<any>(`/api/analytics/overview${qs(p)}`)
  const trend = useApi<any[]>(`/api/analytics/revenue-trend${qs({ ...p, date_from: period === '30d' || period === '90d' ? rangeFor('12m').date_from : range.date_from })}`)
  const top = useApi<any[]>(`/api/analytics/top-products${qs({ ...p, by, limit: 10 })}`)
  const cats = useApi<any[]>(`/api/analytics/by-category${qs(range)}`)
  const cities = useApi<any[]>(`/api/analytics/by-city${qs(p)}`)
  const reps = useApi<any[]>(`/api/analytics/sales-reps${qs(p)}`)
  const partners = useApi<any[]>(`/api/analytics/partners${qs(range)}`)
  const clients = useApi<any[]>(`/api/analytics/top-clients${qs({ ...p, limit: 8 })}`)

  const cur = ov.data?.current, prev = ov.data?.previous, inv = ov.data?.inventory
  const maxCity = Math.max(1, ...(cities.data ?? []).map(c => c.revenue))

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Sales, stock and supplier performance at a glance"
        actions={<>
          <select className="input !w-auto" value={category} onChange={e => setCategory(e.target.value)} aria-label="Category">
            <option value="">All categories</option>
            {lk?.categories.map(c => <option key={c}>{c}</option>)}
          </select>
          <Segmented value={period} options={PERIODS} onChange={setPeriod} />
        </>} />

      {ov.error && <ErrorBox message={ov.error} />}
      {!cur ? <Spinner /> : (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <StatTile label="Revenue" value={`${madShort(cur.revenue)} MAD`} delta={<Delta value={pctChange(cur.revenue, prev.revenue)} />} hint="vs previous period" />
            <StatTile label="Gross margin" value={`${madShort(cur.gross_margin)} MAD`} delta={<Delta value={pctChange(cur.gross_margin, prev.gross_margin)} />} hint={`${cur.margin_pct}% of revenue`} />
            <StatTile label="Orders" value={num(cur.orders)} delta={<Delta value={pctChange(cur.orders, prev.orders)} />} hint={`${num(cur.active_clients)} active clients`} />
            <StatTile label="Average order" value={`${num(cur.avg_order_value)} MAD`} delta={<Delta value={pctChange(cur.avg_order_value, prev.avg_order_value)} />} hint={`${num(cur.units)} units sold`} />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Link to="/inventory"><StatTile label="Stock value (at cost)" value={`${madShort(inv.stock_value)} MAD`} icon={<Boxes size={16} />} hint="across 3 warehouses" /></Link>
            <Link to="/inventory?status=low"><StatTile label="Products below reorder point" value={num(inv.low_stock_products)} icon={<PackageX size={16} />}
              tone={inv.low_stock_products ? 'warning' : 'good'} hint={inv.low_stock_products ? 'Reorder now' : 'All good'} /></Link>
            <Link to="/inventory?status=expiring"><StatTile label="Lots expiring in 60 days" value={num(inv.expiring_lots_60d)} icon={<CalendarClock size={16} />}
              tone={inv.expiring_lots_60d ? 'critical' : 'good'} hint={`${madShort(inv.expiring_value_60d)} MAD at risk`} /></Link>
            <Link to="/purchase-orders?late_only=true"><StatTile label="Late purchase orders" value={num(inv.late_purchase_orders)} icon={<Truck size={16} />}
              tone={inv.late_purchase_orders ? 'warning' : 'good'} hint={`of ${num(inv.open_purchase_orders)} open`} /></Link>
          </div>
        </>
      )}

      <div className="mt-6 grid gap-4 xl:grid-cols-5">
        <Card title="Monthly revenue" subtitle="MAD, excluding cancelled orders" className="xl:col-span-3">
          {!trend.data ? <Spinner /> : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={trend.data.map(r => ({ ...r, _label: monthLabel(r.month) }))} margin={{ left: 0, right: 8, top: 8 }} barCategoryGap="22%">
                <CartesianGrid vertical={false} stroke="var(--grid)" />
                <XAxis dataKey="_label" {...axisProps} interval="preserveStartEnd" minTickGap={8} />
                <YAxis {...axisProps} width={48} tickFormatter={madShort} />
                <Tooltip cursor={{ fill: 'var(--surface-2)' }} content={<Tip fmt={(r: any) => [['Revenue', `${num(r.revenue)} MAD`], ['Gross margin', `${num(r.margin)} MAD`], ['Orders', num(r.orders)]]} />} />
                <Bar dataKey="revenue" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>
        <Card title="Revenue by category" subtitle="Selected period" className="xl:col-span-2">
          {!cats.data ? <Spinner /> : <HBars data={cats.data} valueKey="revenue" labelKey="category" fmt={madShort}
            tip={r => [['Revenue', `${num(r.revenue)} MAD`], ['Margin', `${num(r.margin)} MAD`]]} />}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <Card title="Best-selling products" subtitle={by === 'revenue' ? 'Top 10 by revenue (MAD)' : 'Top 10 by units sold'} className="xl:col-span-3"
          actions={<Segmented value={by} options={[{ value: 'revenue', label: 'Revenue' }, { value: 'units', label: 'Units' }]} onChange={setBy} />}>
          {!top.data ? <Spinner /> : <HBars data={top.data} valueKey={by} labelKey="name" fmt={by === 'revenue' ? madShort : num}
            tip={r => [['Revenue', `${num(r.revenue)} MAD`], ['Units', num(r.units)], ['Margin', `${r.margin_pct}%`], ['Category', r.category]]} />}
        </Card>
        <Card title="Revenue by city" subtitle="Growth vs previous period" className="xl:col-span-2">
          {!cities.data ? <Spinner /> : (
            <ul className="space-y-2.5">
              {cities.data.map(c => (
                <li key={c.city} className="grid grid-cols-[92px_1fr_64px_64px] items-center gap-3 text-sm">
                  <span className="truncate text-ink-2">{c.city}</span>
                  <span className="h-2 rounded-full bg-surface-2"><span className="block h-2 rounded-full bg-[var(--series-1)]" style={{ width: `${(c.revenue / maxCity) * 100}%` }} /></span>
                  <span className="text-right tabular text-ink">{madShort(c.revenue)}</span>
                  <span className="text-right"><Delta value={c.growth_pct} /></span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card title="Sales team leaderboard" subtitle="Revenue booked by each rep's clients" pad={false}>
          <Table rows={reps.data} cols={[
            { label: '#', render: (_r, i) => <span className="text-muted">{i + 1}</span> },
            { label: 'Rep', render: r => <span className="font-medium">{r.name}</span> },
            { label: 'Clients', right: true, render: r => num(r.clients) },
            { label: 'Orders', right: true, render: r => num(r.orders) },
            { label: 'Revenue', right: true, render: r => `${madShort(r.revenue)} MAD` },
          ]} limit={8} />
        </Card>
        <Card title="Top clients" pad={false}>
          <Table rows={clients.data} cols={[
            { label: 'Client', render: r => <div className="max-w-[280px]"><Link className="block truncate font-medium hover:text-accent" to={`/clients?open=${r.id}`}>{r.name}</Link><span className="text-xs text-muted">{r.kind} · {r.city}</span></div> },
            { label: 'Orders', right: true, render: r => num(r.orders) },
            { label: 'Revenue', right: true, render: r => `${madShort(r.revenue)} MAD` },
          ]} />
        </Card>
      </div>

      <Card title="Partner performance" subtitle="Purchase orders in the selected period. On-time = received on or before the promised date." className="mt-4" pad={false}>
        <Table rows={partners.data} cols={[
          { label: 'Partner', render: r => <Link className="font-medium hover:text-accent" to={`/purchase-orders?partner_id=${r.id}`}>{r.name}</Link> },
          { label: 'Country', render: r => <span className="text-ink-2">{r.country}</span> },
          { label: 'Orders', right: true, render: r => num(r.orders) },
          { label: 'Spend', right: true, render: r => `${madShort(r.spend)} MAD` },
          { label: 'Avg delay when late', right: true, render: r => r.avg_delay_days ? <span className="inline-flex items-center gap-1"><AlarmClock size={13} className="text-muted" />{r.avg_delay_days} d</span> : '—' },
          { label: 'On time', right: true, render: r => r.on_time_pct == null ? '—' :
            <Badge tone={r.on_time_pct >= 85 ? 'good' : r.on_time_pct >= 70 ? 'warning' : 'critical'}>{r.on_time_pct}%</Badge> },
        ]} />
      </Card>
    </>
  )
}

type Col = { label: string; right?: boolean; render: (r: any, i: number) => React.ReactNode }
function Table({ rows, cols, limit }: { rows?: any[]; cols: Col[]; limit?: number }) {
  if (!rows) return <Spinner />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="border-y border-line bg-surface-2/60 text-xs font-medium text-ink-2">
          {cols.map(c => <th key={c.label} className={`px-5 py-2 ${c.right ? 'text-right' : 'text-left'}`}>{c.label}</th>)}
        </tr></thead>
        <tbody>{rows.slice(0, limit ?? rows.length).map((r, i) => (
          <tr key={i} className="border-b border-line/70 last:border-0">
            {cols.map(c => <td key={c.label} className={`whitespace-nowrap px-5 py-2.5 text-ink ${c.right ? 'text-right tabular' : ''}`}>{c.render(r, i)}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}
