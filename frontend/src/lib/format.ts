const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const nf1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const nf2 = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export const num = (v: number | null | undefined) => (v == null ? '—' : nf0.format(v))
export const dec = (v: number | null | undefined) => (v == null ? '—' : nf2.format(v))

/** MAD amounts, abbreviated for tiles and axes: 1.2M, 840K */
export function madShort(v: number | null | undefined): string {
  if (v == null) return '—'
  const a = Math.abs(v)
  if (a >= 1e6) return `${nf1.format(v / 1e6)}M`
  if (a >= 1e3) return `${nf0.format(v / 1e3)}K`
  return nf0.format(v)
}
export const mad = (v: number | null | undefined) => (v == null ? '—' : `${nf2.format(v)} MAD`)

export function pctChange(cur: number, prev: number): number | null {
  if (!prev) return null
  return ((cur - prev) / prev) * 100
}

export function date(v: string | null | undefined): string {
  if (!v) return '—'
  const d = new Date(v + (v.length === 10 ? 'T00:00:00' : ''))
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function monthLabel(ym: string): string {
  const [y, m] = ym.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' })
}

export const iso = (d: Date) => d.toISOString().slice(0, 10)
