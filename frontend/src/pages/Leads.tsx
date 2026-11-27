import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, Spinner, StatusBadge, Success, TierBadge } from '../components/ui'
import { useLoad } from '../hooks'
import type { Meta } from '../types'

export default function Leads({ meta }: { meta: Meta | null }) {
  const [filters, setFilters] = useState({ status: '', tier: '', consent: '', q: '' })
  const leads = useLoad(() => api.leads(filters), [filters.status, filters.tier, filters.consent, filters.q])
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function act(label: string, fn: () => Promise<string>) {
    setBusy(label); setErr(''); setMsg('')
    try { setMsg(await fn()); await leads.reload() } catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }
  const batchMsg = (b: { rows_received: number; leads_created: number; duplicates: number; invalid: number; duration_ms: number }) =>
    `Imported ${b.rows_received} rows: ${b.leads_created} new leads, ${b.duplicates} duplicates merged, ${b.invalid} invalid (${b.duration_ms.toFixed(1)} ms).`

  return (
    <div className="space-y-6">
      <PageHeader title="Leads & intake" subtitle="Import from CSV or the webhook; rows are validated and deduplicated, then scored with explainable rules."
        actions={<>
          {meta?.mode === 'demo' && <button className="btn-primary" data-testid="load-demo" disabled={!!busy} onClick={() => act('demo', async () => batchMsg(await api.loadDemo()))}>{busy === 'demo' && <Spinner />}Load 100 synthetic leads</button>}
          <button className="btn-secondary" data-testid="score-all" disabled={!!busy} onClick={() => act('score', async () => `Scored ${(await api.scoreAll()).scored} unscored leads.`)}>{busy === 'score' && <Spinner />}Score all unscored</button>
          {meta?.mode === 'demo' && <button className="btn-danger" data-testid="reset-demo" disabled={!!busy} onClick={() => { if (confirm('Delete all demo records?')) act('reset', async () => { await api.resetDemo(); return 'All demo records deleted.' }) }}>Reset demo data</button>}
        </>} />
      <Section title="Import CSV" subtitle="Header row must include 'email'. Optional: first_name, last_name, title, company, domain, industry, employees, country, interest, pages_visited, demo_requested, consent.">
        <label className="label" htmlFor="csv">CSV file (UTF-8, max 2 MB)</label>
        <input id="csv" type="file" accept=".csv,text/csv" data-testid="csv-input" className="block text-sm"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) act('csv', async () => batchMsg(await api.importCsv(f))); e.target.value = '' }} />
      </Section>
      <Success message={msg} />
      <ErrorBox message={err} />
      <Section title="Lead list" subtitle="Sorted by score. Click a lead to see the score explanation, consent ledger, drafts and CRM events.">
        <div className="mb-4 grid gap-3 sm:grid-cols-4">
          <div><label className="label" htmlFor="f-q">Search</label><input id="f-q" className="input" placeholder="Name, email, company" value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} /></div>
          <div><label className="label" htmlFor="f-status">Status</label>
            <select id="f-status" className="input" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
              <option value="">All</option>{['new', 'scored', 'drafted', 'approved', 'synced', 'unsubscribed', 'invalid'].map((s) => <option key={s}>{s}</option>)}
            </select></div>
          <div><label className="label" htmlFor="f-tier">Tier</label>
            <select id="f-tier" className="input" value={filters.tier} onChange={(e) => setFilters({ ...filters, tier: e.target.value })}><option value="">All</option><option>A</option><option>B</option><option>C</option></select></div>
          <div><label className="label" htmlFor="f-consent">Consent</label>
            <select id="f-consent" className="input" value={filters.consent} onChange={(e) => setFilters({ ...filters, consent: e.target.value })}><option value="">All</option><option>granted</option><option>unknown</option><option>withdrawn</option></select></div>
        </div>
        {leads.loading && !leads.data ? <Loading /> : leads.error ? <ErrorBox message={leads.error} /> : !leads.data?.length ? (
          <Empty title="No leads match">Load the synthetic demo leads, import a CSV or change the filters.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200" data-testid="lead-table">
              <thead><tr><th className="th">Lead</th><th className="th">Company</th><th className="th">Score</th><th className="th">Status</th><th className="th">Consent</th><th className="th">Issues</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {leads.data.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50">
                    <td className="td"><Link className="font-medium text-indigo-700 hover:underline" to={`/leads/${l.id}`}>{l.name}</Link><div className="text-xs text-slate-500">{l.email ?? 'no valid email'} · {l.title ?? 'no title'}</div></td>
                    <td className="td">{l.company ?? '—'}<div className="text-xs text-slate-500">{l.industry ?? 'industry missing'}</div></td>
                    <td className="td"><span className="font-semibold">{l.score ?? '—'}</span> <TierBadge tier={l.tier} /></td>
                    <td className="td"><StatusBadge status={l.status} /></td>
                    <td className="td"><StatusBadge status={l.consent} /></td>
                    <td className="td">{l.issues ? <span className="text-amber-700">{l.issues} warning{l.issues > 1 ? 's' : ''}</span> : '—'}{l.duplicate_count > 0 && <div className="text-xs text-slate-500">{l.duplicate_count} duplicate{l.duplicate_count > 1 ? 's' : ''} merged</div>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500">{leads.data.length} leads shown</p>
          </div>
        )}
      </Section>
    </div>
  )
}
