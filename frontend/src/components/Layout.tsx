import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import type { Meta } from '../types'

const NAV = [
  { to: '/', label: 'Pipeline dashboard', id: 'dashboard', end: true },
  { to: '/leads', label: 'Leads & intake', id: 'leads' },
  { to: '/approvals', label: 'Approval queue', id: 'approvals' },
  { to: '/crm', label: 'CRM sync', id: 'crm' },
  { to: '/follow-ups', label: 'Follow-ups', id: 'follow-ups' },
  { to: '/evaluation', label: 'Scoring evaluation', id: 'evaluation' },
  { to: '/settings', label: 'Settings & model', id: 'settings' },
]

function Sidebar({ meta }: { meta: Meta | null }) {
  return (
    <div className="flex h-full flex-col gap-6 bg-slate-900 py-5 text-slate-200">
      <div className="flex items-center gap-2 px-5 font-semibold text-white">
        <img src="/favicon.svg" alt="" className="h-7 w-7" />
        <span className="leading-tight">AI Sales<br />Automation Platform</span>
      </div>
      <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 px-2">
        {NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} data-testid={`nav-${n.id}`}
            className={({ isActive }) => `rounded-lg px-3 py-2 text-sm ${isActive ? 'bg-indigo-600 font-medium text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'}`}>
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-1 px-5 text-xs text-slate-400">
        <div>Mode: <span data-testid="mode-label" className="font-medium text-slate-200">{meta?.mode ?? '…'}</span></div>
        <div>Drafts: {meta?.draft_generator ?? '…'}</div>
        <div>CRM: {meta?.crm_label ?? '…'}</div>
      </div>
    </div>
  )
}

function ApiKeyBar() {
  const [key, setKey] = useState(sessionStorage.getItem('sales_api_key') ?? '')
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 border-b border-slate-200 bg-slate-100 px-4 py-2 text-sm">
      <label htmlFor="api-key">API key (production mode; kept for this browser session only)</label>
      <input id="api-key" type="password" autoComplete="off" className="input w-64" value={key} onChange={(e) => setKey(e.target.value)} />
      <button className="btn-secondary px-3 py-1" onClick={() => { sessionStorage.setItem('sales_api_key', key); window.location.reload() }}>Save</button>
    </div>
  )
}

export function Layout({ meta, metaError, children }: { meta: Meta | null; metaError: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  return (
    <div className="flex min-h-screen text-slate-800">
      <aside className="hidden w-64 shrink-0 bg-slate-900 lg:block"><div className="sticky top-0 h-screen overflow-y-auto"><Sidebar meta={meta} /></div></aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button className="absolute inset-0 bg-slate-900/60" aria-label="Close menu" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85%] shadow-xl"><Sidebar meta={meta} /></div>
        </div>
      )}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-slate-700 hover:bg-slate-100 lg:hidden" aria-label="Open menu" data-testid="menu-button" onClick={() => setOpen(true)}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor" aria-hidden><path d="M3 6h18v2H3V6zm0 5h18v2H3v-2zm0 5h18v2H3v-2z" /></svg>
          </button>
          <span className="truncate font-semibold text-slate-900 lg:hidden">AI Sales Automation</span>
          <div className="ml-auto">
            {meta && <span className={`badge ${meta.mode === 'demo' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{meta.mode === 'demo' ? 'Demo mode' : 'Production mode'}</span>}
          </div>
        </header>
        {meta?.mode === 'demo' && (
          <div data-testid="demo-banner" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs text-amber-900 sm:text-sm">
            <strong>Demonstration mode</strong> — synthetic leads, a <strong>simulated CRM</strong> and {meta.ai_enabled ? `an AI draft model (${meta.draft_generator})` : <>a <strong>deterministic template</strong> for drafts (no AI model, no API key)</>}. Nothing is emailed or written to a real CRM.
          </div>
        )}
        {meta?.mode === 'production' && <ApiKeyBar />}
        {metaError && <div role="alert" className="bg-rose-50 px-4 py-2 text-center text-sm text-rose-800">API unavailable: {metaError}</div>}
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
        <footer className="border-t border-slate-200 px-4 py-6 text-center text-xs text-slate-500">
          Fictional seller “Northwind Flow” · Metrics are computed from stored records; cost per lead is an estimate · v{meta?.version ?? '…'}
        </footer>
      </div>
    </div>
  )
}
