import type { ReactNode } from 'react'

export function Kpi({ label, value, hint, testId }: { label: string; value: ReactNode; hint?: ReactNode; testId?: string }) {
  return (
    <div className="card p-4" data-testid={testId}>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 truncate text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  )
}

export function Section({ title, subtitle, children, actions, testId }: { title: string; subtitle?: ReactNode; children: ReactNode; actions?: ReactNode; testId?: string }) {
  return (
    <section className="card" data-testid={testId} aria-label={title}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

export function ErrorBox({ message }: { message: string }) {
  if (!message) return null
  return <div role="alert" data-testid="error" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{message}</div>
}

export function Success({ message }: { message: string }) {
  if (!message) return null
  return <div role="status" data-testid="success" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{message}</div>
}

export function Loading({ text = 'Loading…' }: { text?: string }) {
  return <div role="status" data-testid="loading" className="flex items-center justify-center gap-2 py-16 text-slate-500"><Spinner />{text}</div>
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div data-testid="empty-state" className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-slate-300 bg-white py-12 text-center">
      <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
      {children && <div className="max-w-xl text-sm text-slate-500">{children}</div>}
      {action}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
        {subtitle && <div className="mt-1 max-w-3xl text-sm text-slate-500">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Spinner() {
  return <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" aria-hidden />
}

const TIER: Record<string, string> = { A: 'bg-emerald-100 text-emerald-800', B: 'bg-amber-100 text-amber-800', C: 'bg-slate-200 text-slate-700' }
export function TierBadge({ tier }: { tier: string | null }) {
  if (!tier) return <span className="text-slate-400">—</span>
  return <span className={`badge ${TIER[tier]}`} data-testid="tier-badge">Tier {tier}</span>
}

const STATUS: Record<string, string> = {
  new: 'bg-slate-100 text-slate-700', scored: 'bg-sky-100 text-sky-800', drafted: 'bg-violet-100 text-violet-800',
  approved: 'bg-indigo-100 text-indigo-800', synced: 'bg-emerald-100 text-emerald-800', unsubscribed: 'bg-rose-100 text-rose-800',
  invalid: 'bg-rose-100 text-rose-800', pending: 'bg-amber-100 text-amber-800', succeeded: 'bg-emerald-100 text-emerald-800',
  failed: 'bg-rose-100 text-rose-800', cancelled: 'bg-slate-200 text-slate-600', pending_approval: 'bg-amber-100 text-amber-800',
  rejected: 'bg-rose-100 text-rose-800', granted: 'bg-emerald-100 text-emerald-800', withdrawn: 'bg-rose-100 text-rose-800',
  unknown: 'bg-slate-200 text-slate-700',
}
export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${STATUS[status] ?? 'bg-slate-100 text-slate-700'}`}>{status.replace(/_/g, ' ')}</span>
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt className="text-xs uppercase tracking-wide text-slate-500">{label}</dt><dd className="mt-0.5 break-words text-sm text-slate-900">{children ?? '—'}</dd></div>
}
