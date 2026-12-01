import { Component, StrictMode, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner, ToastProvider } from './components/ui'
import './index.css'
import { AuthProvider, useAuth } from './lib/api'
import Dashboard from './pages/Dashboard'
import { ClientsPage, EmployeesPage, PartnersPage, PatientsPage, ProductsPage } from './pages/Directory'
import Login from './pages/Login'
import { InventoryPage, PatientDetailPage, PurchaseOrdersPage, SalesOrdersPage, TracePage } from './pages/Operations'

class ErrorBoundary extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {}
  static getDerivedStateFromError(error: Error) { return { error } }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="card mx-auto mt-16 max-w-lg p-6 text-sm">
        <h1 className="text-base font-semibold text-ink">Something went wrong on this page</h1>
        <p className="mt-2 text-ink-2">{this.state.error.message}</p>
        <button className="btn btn-primary mt-4" onClick={() => { this.setState({ error: undefined }); location.assign('/') }}>Back to dashboard</button>
      </div>
    )
  }
}

function App() {
  const { user, ready } = useAuth()
  if (!ready) return <Spinner />
  if (!user) return <Login />
  return (
    <Layout>
      <ErrorBoundary>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/inventory" element={<InventoryPage />} />
        <Route path="/sales-orders" element={<SalesOrdersPage />} />
        <Route path="/purchase-orders" element={<PurchaseOrdersPage />} />
        <Route path="/trace" element={<TracePage />} />
        <Route path="/products" element={<ProductsPage />} />
        <Route path="/partners" element={<PartnersPage />} />
        <Route path="/clients" element={<ClientsPage />} />
        <Route path="/patients" element={<PatientsPage />} />
        <Route path="/patients/:id" element={<PatientDetailPage />} />
        <Route path="/employees" element={<EmployeesPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </ErrorBoundary>
    </Layout>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <App />
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
