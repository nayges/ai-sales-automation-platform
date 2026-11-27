import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Kpi, Loading, PageHeader, Section, Spinner, StatusBadge, Success } from '../components/ui'
import { useLoad } from '../hooks'
import { dateTime } from '../format'
import type { Meta, SyncResult } from '../types'

export default function Crm({ meta }: { meta: Meta | null }) {
  const events = useLoad(api.crmEvents)
  const records = useLoad(api.mockRecords)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [failures, setFailures] = useState(1)
  const reloadAll = () => Promise.all([events.reload(), records.reload()])

  async function act(label: string, fn: () => Promise<string>) {
    setBusy(label); setErr(''); setMsg('')
    try { setMsg(await fn()); await reloadAll() } catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }
  const summary = (r: SyncResult) => `Sync run: ${r.attempted} attempted, ${r.succeeded} succeeded, ${r.retry_scheduled} scheduled for retry, ${r.failed} failed permanently, ${r.skipped_backoff} waiting for backoff, ${r.cancelled} cancelled (consent), ${r.waiting_for_contact} waiting for their contact write.`
  const ev = events.data ?? []
  const count = (s: string) => ev.filter((e) => e.status === s).length
  return (
    <div className="space-y-6">
      <PageHeader title="CRM synchronisation" subtitle={<>Outbox of CRM writes created by approvals. Each write has a unique idempotency key; failures retry with exponential backoff (2ⁿ s) up to the configured attempt limit. Adapter: <strong>{meta?.crm_label ?? '…'}</strong>.</>}
        actions={<>
          <button className="btn-primary" data-testid="sync-btn" disabled={!!busy} onClick={() => act('sync', async () => summary(await api.sync()))}>{busy === 'sync' && <Spinner />}Run sync</button>
          <button className="btn-secondary" data-testid="force-sync-btn" disabled={!!busy} onClick={() => act('force', async () => summary(await api.sync(true)))}>Retry now (ignore backoff)</button>
        </>} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Pending" value={count('pending')} testId="crm-pending" />
        <Kpi label="Succeeded" value={count('succeeded')} testId="crm-succeeded" />
        <Kpi label="Failed (needs action)" value={count('failed')} testId="crm-failed" />
        <Kpi label="Cancelled (consent)" value={count('cancelled')} />
      </div>
      <Success message={msg} />
      <ErrorBox message={err} />
      {meta?.mode === 'demo' && meta.crm_adapter === 'mock' && (
        <Section title="Demo: simulate a CRM outage" subtitle="Makes the simulated CRM return HTTP 503 for the next N write attempts so you can watch retries and idempotency.">
          <div className="flex flex-wrap items-end gap-2">
            <div><label className="label" htmlFor="failures">Failures</label><input id="failures" type="number" min={0} max={20} className="input w-24" value={failures} onChange={(e) => setFailures(Number(e.target.value))} /></div>
            <button className="btn-secondary" data-testid="fault-btn" disabled={!!busy} onClick={() => act('fault', async () => `Simulated CRM will fail the next ${(await api.faults(failures)).remaining_failures} write attempt(s).`)}>Inject failures</button>
          </div>
        </Section>
      )}
      <Section title="Outbox events">
        {events.loading && !events.data ? <Loading /> : events.error ? <ErrorBox message={events.error} /> : !ev.length ? <Empty title="No CRM events">Approve a draft to queue CRM writes.</Empty> : (
          <div className="overflow-x-auto"><table className="min-w-full divide-y divide-slate-200" data-testid="crm-table">
            <thead><tr><th className="th">Event</th><th className="th">Status</th><th className="th">Attempts</th><th className="th">External id</th><th className="th">Last error / next attempt</th><th className="th">Lead</th><th className="th" /></tr></thead>
            <tbody className="divide-y divide-slate-100">{ev.map((e) => (
              <tr key={e.id}>
                <td className="td">{e.event_type.replace(/_/g, ' ')}<div className="text-xs text-slate-500">{dateTime(e.created_at)}</div></td>
                <td className="td"><StatusBadge status={e.status} /></td>
                <td className="td">{e.attempts}</td>
                <td className="td font-mono text-xs">{e.external_id ?? '—'}</td>
                <td className="td text-xs">{e.last_error && <span className="text-rose-700">{e.last_error}</span>}{e.next_attempt_at && e.status === 'pending' && <div>next attempt after {dateTime(e.next_attempt_at)}</div>}</td>
                <td className="td"><Link className="text-indigo-700 hover:underline" to={`/leads/${e.lead_id}`}>open</Link></td>
                <td className="td">{e.status === 'failed' && <button className="btn-secondary px-2 py-1 text-xs" onClick={() => act('retry', async () => { await api.retry(e.id); return 'Event re-queued.' })}>Re-queue</button>}</td>
              </tr>))}</tbody>
          </table></div>
        )}
      </Section>
      {meta?.crm_adapter === 'mock' && (
        <Section title={`Simulated CRM records (${records.data?.length ?? 0})`} subtitle="What the mock CRM holds. Replayed writes return the existing record instead of creating a duplicate.">
          {records.data?.length ? (
            <ul className="grid gap-1 text-sm sm:grid-cols-2" data-testid="mock-records">{records.data.map((r) => <li key={r.external_id + r.created_at} className="truncate"><span className="font-mono text-xs">{r.external_id}</span> · {r.object_type} · {r.summary}</li>)}</ul>
          ) : <p className="text-sm text-slate-500">Empty.</p>}
        </Section>
      )}
    </div>
  )
}
