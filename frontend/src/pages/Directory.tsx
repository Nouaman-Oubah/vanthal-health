import { Snowflake, Star } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import ResourcePage, { type Field, type Option } from '../components/ResourcePage'
import { Badge } from '../components/ui'
import { useApi } from '../lib/api'
import { date, dec, num } from '../lib/format'

export type Lookups = {
  warehouses: { id: number; code: string; name: string }[]
  partners: { id: number; name: string }[]; sales_reps: { id: number; name: string }[]; clients: { id: number; name: string }[]
  categories: string[]; partner_kinds: string[]; countries: string[]; client_kinds: string[]; cities: string[]
  departments: string[]; roles: string[]; insurances: string[]; conditions: string[]
}

let cache: Lookups | undefined
export function useLookups(): Lookups | undefined {
  const { data } = useApi<Lookups>(cache ? null : '/api/lookups')
  if (data) cache = data
  return cache
}
const opts = (xs: string[] = []): Option[] => xs.map(x => ({ value: x, label: x }))
const idOpts = (xs: { id: number; name: string }[] = []): Option[] => xs.map(x => ({ value: x.id, label: x.name }))
const ACTIVE: Option[] = [{ value: 'true', label: 'Active' }, { value: 'false', label: 'Inactive' }]
const activeBadge = (a: boolean) => a ? <Badge tone="good">Active</Badge> : <Badge tone="neutral">Inactive</Badge>

// ------------------------------------------------------------------------- products
type Product = { id: number; sku: string; name: string; category: string; unit: string; unit_cost: number; unit_price: number
  reorder_point: number; cold_chain: boolean; prescription_only: boolean; active: boolean; partner_id: number; partner_name: string; margin_pct: number }

export function ProductsPage() {
  const lk = useLookups()
  const fields: Field[] = [
    { key: 'name', label: 'Product name' },
    { key: 'sku', label: 'SKU', half: true },
    { key: 'category', label: 'Category', type: 'select', options: opts(lk?.categories), half: true },
    { key: 'unit', label: 'Unit (e.g. box of 50)', half: true },
    { key: 'partner_id', label: 'Supplier', type: 'select', options: idOpts(lk?.partners), half: true },
    { key: 'unit_cost', label: 'Unit cost (MAD)', type: 'number', step: '0.01', half: true },
    { key: 'unit_price', label: 'Selling price (MAD)', type: 'number', step: '0.01', half: true },
    { key: 'reorder_point', label: 'Reorder point (units)', type: 'number', half: true },
    { key: 'active', label: 'Active', type: 'bool', half: true },
    { key: 'cold_chain', label: 'Cold chain (2–8 °C)', type: 'bool', half: true },
    { key: 'prescription_only', label: 'Prescription only', type: 'bool', half: true },
  ]
  return <ResourcePage<Product>
    title="Products" subtitle="Catalogue of medical products we distribute" endpoint="products" defaultSort="name"
    recordTitle={r => r.name} fields={fields} newDefaults={{ active: true, cold_chain: false, prescription_only: false }}
    filters={[{ key: 'category', label: 'Category', options: opts(lk?.categories) },
              { key: 'partner_id', label: 'Supplier', options: idOpts(lk?.partners) },
              { key: 'active', label: 'Status', options: ACTIVE }]}
    columns={[
      { key: 'sku', label: 'SKU', render: r => <span className="font-mono text-xs text-ink-2">{r.sku}</span> },
      { key: 'name', label: 'Product', render: r => <span className="inline-flex items-center gap-1.5 font-medium">{r.name}{r.cold_chain && <Snowflake size={13} className="text-accent" aria-label="Cold chain" />}</span> },
      { key: 'category', label: 'Category' },
      { key: 'partner_name', label: 'Supplier', sortable: false },
      { key: 'unit_cost', label: 'Cost', align: 'right', render: r => dec(r.unit_cost) },
      { key: 'unit_price', label: 'Price', align: 'right', render: r => dec(r.unit_price) },
      { key: 'margin_pct', label: 'Margin', align: 'right', sortable: false, render: r => `${r.margin_pct}%` },
      { key: 'active', label: 'Status', render: r => activeBadge(r.active) },
    ]} />
}

// ------------------------------------------------------------------------- partners
type Partner = { id: number; name: string; kind: string; country: string; city: string; contact_name: string; email: string
  phone: string; payment_terms_days: number; lead_time_days: number; rating: number; active: boolean }

export function PartnersPage() {
  const lk = useLookups()
  const fields: Field[] = [
    { key: 'name', label: 'Company name' },
    { key: 'kind', label: 'Type', type: 'select', options: opts(['Manufacturer', 'Laboratory', 'Importer', 'Wholesaler']), half: true },
    { key: 'country', label: 'Country', half: true },
    { key: 'city', label: 'City', half: true },
    { key: 'contact_name', label: 'Contact person', half: true },
    { key: 'email', label: 'Email', type: 'email', half: true },
    { key: 'phone', label: 'Phone', half: true },
    { key: 'payment_terms_days', label: 'Payment terms (days)', type: 'number', half: true },
    { key: 'lead_time_days', label: 'Lead time (days)', type: 'number', half: true },
    { key: 'rating', label: 'Rating (1–5)', type: 'number', step: '0.1', half: true },
    { key: 'active', label: 'Active supplier', type: 'bool', half: true },
  ]
  return <ResourcePage<Partner>
    title="Partners" subtitle="Suppliers we buy medical products from" endpoint="partners" defaultSort="name"
    recordTitle={r => r.name} fields={fields} newDefaults={{ active: true, rating: 4, payment_terms_days: 60, lead_time_days: 10 }}
    filters={[{ key: 'kind', label: 'Type', options: opts(lk?.partner_kinds) },
              { key: 'country', label: 'Country', options: opts(lk?.countries) }]}
    columns={[
      { key: 'name', label: 'Partner', render: r => <span className="font-medium">{r.name}</span> },
      { key: 'kind', label: 'Type' },
      { key: 'country', label: 'Country', render: r => `${r.city}, ${r.country}` },
      { key: 'contact_name', label: 'Contact' },
      { key: 'lead_time_days', label: 'Lead time', align: 'right', render: r => `${r.lead_time_days} d` },
      { key: 'payment_terms_days', label: 'Terms', align: 'right', render: r => `${r.payment_terms_days} d` },
      { key: 'rating', label: 'Rating', align: 'right', render: r => <span className="inline-flex items-center gap-1">{r.rating.toFixed(1)}<Star size={12} className={r.rating < 3.5 ? 'text-critical' : 'text-warning'} fill="currentColor" /></span> },
      { key: 'active', label: 'Status', render: r => activeBadge(r.active) },
    ]} />
}

// ------------------------------------------------------------------------- clients
type Client = { id: number; name: string; kind: string; city: string; address: string; contact_name: string; phone: string
  email: string; sales_rep_id: number | null; sales_rep_name: string | null; active: boolean }

export function ClientsPage() {
  const lk = useLookups()
  const nav = useNavigate()
  const fields: Field[] = [
    { key: 'name', label: 'Name' },
    { key: 'kind', label: 'Type', type: 'select', options: opts(['Pharmacy', 'Clinic', 'Hospital', 'Medical Lab', 'Home Care Provider']), half: true },
    { key: 'city', label: 'City', half: true },
    { key: 'address', label: 'Address' },
    { key: 'contact_name', label: 'Contact person', half: true },
    { key: 'phone', label: 'Phone', half: true },
    { key: 'email', label: 'Email', type: 'email', half: true },
    { key: 'sales_rep_id', label: 'Sales rep', type: 'select', options: idOpts(lk?.sales_reps), half: true, required: false },
    { key: 'active', label: 'Active client', type: 'bool', half: true },
  ]
  return <ResourcePage<Client>
    title="Clients" subtitle="Pharmacies, clinics, hospitals and labs we supply" endpoint="clients" defaultSort="name"
    recordTitle={r => r.name} fields={fields} newDefaults={{ active: true }}
    filters={[{ key: 'kind', label: 'Type', options: opts(lk?.client_kinds) },
              { key: 'city', label: 'City', options: opts(lk?.cities) },
              { key: 'active', label: 'Status', options: ACTIVE }]}
    detail={r => (
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-ghost" onClick={() => nav(`/sales-orders?client_id=${r.id}`)}>View this client's orders</button>
        <button className="btn btn-ghost" onClick={() => nav(`/patients?client_id=${r.id}`)}>View this client's patients</button>
      </div>
    )}
    columns={[
      { key: 'name', label: 'Client', render: r => <span className="font-medium">{r.name}</span> },
      { key: 'kind', label: 'Type' },
      { key: 'city', label: 'City' },
      { key: 'contact_name', label: 'Contact' },
      { key: 'phone', label: 'Phone', sortable: false },
      { key: 'sales_rep_name', label: 'Sales rep', sortable: false },
      { key: 'active', label: 'Status', render: r => activeBadge(r.active) },
    ]} />
}

// ------------------------------------------------------------------------- patients
type Patient = { id: number; file_number: string; first_name: string; last_name: string; sex: string; birth_date: string
  city: string; phone: string; insurance: string; condition: string; client_id: number; client_name: string; age: number }

export function PatientsPage() {
  const lk = useLookups()
  const nav = useNavigate()
  const fields: Field[] = [
    { key: 'file_number', label: 'File number', half: true },
    { key: 'sex', label: 'Sex', type: 'select', options: [{ value: 'F', label: 'Female' }, { value: 'M', label: 'Male' }], half: true },
    { key: 'first_name', label: 'First name', half: true },
    { key: 'last_name', label: 'Last name', half: true },
    { key: 'birth_date', label: 'Date of birth', type: 'date', half: true },
    { key: 'phone', label: 'Phone', half: true },
    { key: 'city', label: 'City', half: true },
    { key: 'insurance', label: 'Insurance', type: 'select', options: opts(lk?.insurances), half: true },
    { key: 'condition', label: 'Main condition', type: 'select', options: opts(lk?.conditions), half: true },
    { key: 'client_id', label: 'Treated at (client)', type: 'select', options: idOpts(lk?.clients), half: true },
  ]
  return <ResourcePage<Patient>
    title="Patients" subtitle="Patients of our client clinics, kept for product traceability" endpoint="patients"
    defaultSort="last_name" recordTitle={r => `${r.first_name} ${r.last_name}`} fields={fields}
    newDefaults={{ file_number: `PT-${Math.floor(200000 + Math.random() * 99999)}` }}
    onRowClick={r => nav(`/patients/${r.id}`)}
    filters={[{ key: 'condition', label: 'Condition', options: opts(lk?.conditions) },
              { key: 'insurance', label: 'Insurance', options: opts(lk?.insurances) },
              { key: 'city', label: 'City', options: opts(lk?.cities) }]}
    columns={[
      { key: 'file_number', label: 'File #', render: r => <span className="font-mono text-xs text-ink-2">{r.file_number}</span> },
      { key: 'last_name', label: 'Name', render: r => <span className="font-medium">{r.last_name}, {r.first_name}</span> },
      { key: 'birth_date', label: 'Age', align: 'right', render: r => `${r.age}` },
      { key: 'sex', label: 'Sex' },
      { key: 'condition', label: 'Condition' },
      { key: 'insurance', label: 'Insurance' },
      { key: 'client_name', label: 'Treated at', sortable: false },
    ]} />
}

// ------------------------------------------------------------------------- employees
type Employee = { id: number; first_name: string; last_name: string; full_name: string; email: string; phone: string; role: string
  department: string; warehouse_id: number | null; warehouse_name: string | null; hire_date: string; monthly_salary: number; active: boolean }

export function EmployeesPage() {
  const lk = useLookups()
  const fields: Field[] = [
    { key: 'first_name', label: 'First name', half: true },
    { key: 'last_name', label: 'Last name', half: true },
    { key: 'email', label: 'Work email', type: 'email', half: true },
    { key: 'phone', label: 'Phone', half: true },
    { key: 'role', label: 'Role', type: 'select', options: opts(lk?.roles), half: true },
    { key: 'department', label: 'Department', type: 'select', options: opts(lk?.departments), half: true },
    { key: 'warehouse_id', label: 'Site', type: 'select', options: (lk?.warehouses ?? []).map(w => ({ value: w.id, label: w.name })), half: true, required: false },
    { key: 'hire_date', label: 'Hire date', type: 'date', half: true },
    { key: 'monthly_salary', label: 'Monthly salary (MAD)', type: 'number', half: true },
    { key: 'active', label: 'Currently employed', type: 'bool', half: true },
  ]
  return <ResourcePage<Employee>
    title="Employees" subtitle="Staff across sales, logistics, quality and support" endpoint="employees" defaultSort="last_name"
    recordTitle={r => r.full_name} fields={fields} newDefaults={{ active: true }}
    filters={[{ key: 'department', label: 'Department', options: opts(lk?.departments) },
              { key: 'warehouse_id', label: 'Site', options: (lk?.warehouses ?? []).map(w => ({ value: w.id, label: w.name })) },
              { key: 'active', label: 'Status', options: ACTIVE }]}
    columns={[
      { key: 'last_name', label: 'Name', render: r => <span className="font-medium">{r.full_name}</span> },
      { key: 'role', label: 'Role' },
      { key: 'department', label: 'Department' },
      { key: 'warehouse_name', label: 'Site', sortable: false },
      { key: 'hire_date', label: 'Hired', render: r => date(r.hire_date) },
      { key: 'monthly_salary', label: 'Salary (MAD)', align: 'right', render: r => num(r.monthly_salary) },
      { key: 'active', label: 'Status', render: r => activeBadge(r.active) },
    ]} />
}
