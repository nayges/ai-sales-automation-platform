import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { ErrorBox, Field, Loading, PageHeader, Section, Spinner, StatusBadge, Success, TierBadge } from '../components/ui'
import { useLoad } from '../hooks'
import { date, dateTime } from '../format'

export default function LeadDetail() {
  const { id = '' } = useParams()
  const { data: lead, error, loading, reload } = useLoad(() => api.lead(id), [id])
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [evidence, setEvidence] = useState('')

  async function act(label: string, fn: () => Promise<string>) {
    setBusy(label); setErr(''); setMsg('')
    try { setMsg(await fn()); await reload() } catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }
  if (loading && !lead) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!lead) return null
  const score = lead.scores.at(-1)
  const name = [lead.first_name, lead.last_name].filter(Boolean).join(' ') || '(no name)'
  const contactable = lead.consent_status === 'granted' && !['unsubscribed', 'invalid'].includes(lead.status)

  return (
    <div className="space-y-6">
      <p className="text-sm"><Link to="/leads" className="text-indigo-700 hover:underline">← All leads</Link></p>
      <PageHeader title={name} subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={lead.status} /> consent: <StatusBadge status={lead.consent_status} /> {lead.is_synthetic && <span className="badge bg-amber-100 text-amber-800">synthetic record</span>}</span>}
        actions={<>
          <button className="btn-secondary" data-testid="score-btn" disabled={!!busy || lead.status === 'invalid'} onClick={() => act('score', async () => { await api.score(id); return 'Lead re-scored.' })}>{busy === 'score' && <Spinner />}{score ? 'Re-score' : 'Score lead'}</button>
          <button className="btn-primary" data-testid="draft-btn" disabled={!!busy || !contactable} title={contactable ? '' : 'Outreach requires granted consent'}
            onClick={() => act('draft', async () => { await api.draft(id); return 'Draft created and sent to the approval queue.' })}>{busy === 'draft' && <Spinner />}Draft outreach</button>
          <button className="btn-danger" data-testid="unsubscribe-btn" disabled={!!busy || lead.status === 'unsubscribed'} onClick={() => act('unsub', async () => { await api.unsubscribe(id); return 'Lead unsubscribed: pending drafts and CRM writes cancelled.' })}>Record unsubscribe</button>
        </>} />
      {!contactable && <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" data-testid="consent-warning">Outreach is blocked: {lead.status === 'invalid' ? 'the record is invalid.' : lead.consent_status === 'withdrawn' ? 'this lead unsubscribed / withdrew consent.' : 'no consent to contact has been recorded.'}</div>}
      <Success message={msg} />
      <ErrorBox message={err} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Section title="Lead record">
          <dl className="grid grid-cols-2 gap-3">
            <Field label="Email"><span className="break-all">{lead.email ?? 'invalid / missing'}</span></Field>
            <Field label="Title">{lead.title}</Field>
            <Field label="Company">{lead.company?.name}</Field>
            <Field label="Domain">{lead.company?.domain}</Field>
            <Field label="Industry">{lead.company?.industry}</Field>
            <Field label="Employees">{lead.company?.employee_count}</Field>
            <Field label="Country">{lead.company?.country}</Field>
            <Field label="Source">{lead.source}</Field>
            <Field label="Pages visited">{lead.pages_visited}</Field>
            <Field label="Demo requested">{lead.demo_requested ? 'yes' : 'no'}</Field>
            <Field label="Follow-up">{date(lead.follow_up_at)}</Field>
            <Field label="Duplicates merged">{lead.duplicate_count}</Field>
          </dl>
          <div className="mt-4">
            <div className="text-xs uppercase tracking-wide text-slate-500">Message (untrusted text, shown as data)</div>
            <p className="mt-1 whitespace-pre-wrap rounded bg-slate-50 p-2 text-sm text-slate-700" data-testid="interest-text">{lead.interest_text ?? '—'}</p>
          </div>
        </Section>
        <Section title="Score explanation" subtitle={score ? `${score.model_version} · scored ${dateTime(score.created_at)}` : 'Not scored yet'}>
          {score ? (
            <div data-testid="score-explanation">
              <div className="mb-3 flex items-baseline gap-3"><span className="text-4xl font-bold text-slate-900" data-testid="score-total">{score.total}</span><TierBadge tier={score.tier} /></div>
              <p className="mb-3 text-sm text-slate-600">Fit {score.fit_score}/60 · Interest {score.interest_score}/40</p>
              <ul className="space-y-2">
                {score.components.map((c, i) => (
                  <li key={i} className="text-sm">
                    <div className="flex justify-between gap-2"><span className="font-medium text-slate-800">{c.factor.replace(/_/g, ' ')}</span><span className={c.points < 0 ? 'text-rose-700' : 'text-slate-700'}>{c.points > 0 ? '+' : ''}{c.points}{c.max_points ? ` / ${c.max_points}` : ''}</span></div>
                    {c.max_points > 0 && <div className="mt-1 h-1.5 rounded bg-slate-100"><div className={`h-1.5 rounded ${c.group === 'fit' ? 'bg-indigo-500' : 'bg-sky-500'}`} style={{ width: `${Math.max(0, (c.points / c.max_points) * 100)}%` }} /></div>}
                    <div className="text-xs text-slate-500">{c.reason}</div>
                  </li>
                ))}
              </ul>
            </div>
          ) : <p className="text-sm text-slate-500">Click “Score lead”.</p>}
        </Section>
        <Section title="Validation & consent">
          <h3 className="mb-1 text-sm font-semibold text-slate-800">Validation issues</h3>
          {lead.validation_issues.length ? (
            <ul className="mb-4 space-y-1 text-sm" data-testid="issues">{lead.validation_issues.map((i, n) => <li key={n}><span className={`badge mr-1 ${i.severity === 'error' ? 'bg-rose-100 text-rose-800' : i.severity === 'warning' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-700'}`}>{i.severity}</span>{i.message}</li>)}</ul>
          ) : <p className="mb-4 text-sm text-slate-500">None</p>}
          <h3 className="mb-1 text-sm font-semibold text-slate-800">Consent ledger (append-only)</h3>
          <ol className="space-y-1 text-sm" data-testid="consent-ledger">{lead.consents.map((c) => <li key={c.id}><StatusBadge status={c.status} /> {c.basis.replace(/_/g, ' ')} · <span className="text-xs text-slate-500">{dateTime(c.created_at)}</span>{c.evidence && <div className="text-xs text-slate-500">{c.evidence}</div>}</li>)}</ol>
          {lead.consent_status === 'unknown' && lead.status !== 'invalid' && (
            <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); act('consent', async () => { await api.grantConsent(id, evidence); setEvidence(''); return 'Consent recorded.' }) }}>
              <label className="label" htmlFor="evidence">Record documented opt-in (evidence required)</label>
              <input id="evidence" className="input" required minLength={5} value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="e.g. signed booth form ref TS-12" />
              <button className="btn-secondary" disabled={!!busy}>Record consent</button>
            </form>
          )}
        </Section>
      </div>
      <Section title="Drafts" subtitle="Drafts are never sent by this app. Approved text is logged to the CRM as a task for a rep.">
        {lead.drafts.length ? lead.drafts.map((d) => (
          <article key={d.id} className="mb-3 rounded-lg border border-slate-200 p-3" data-testid="draft">
            <div className="flex flex-wrap items-center gap-2"><StatusBadge status={d.status} /><span className="font-medium">{d.subject}</span><span className="text-xs text-slate-500">{d.generator}</span></div>
            <pre className="mt-2 whitespace-pre-wrap font-sans text-sm text-slate-700">{d.body}</pre>
            {d.approval && <p className="mt-2 text-xs text-slate-500">{d.approval.decision} by {d.approval.reviewer} · {dateTime(d.approval.created_at)}{d.approval.edited ? ' · edited by reviewer' : ''}{d.approval.comment ? ` · “${d.approval.comment}”` : ''}</p>}
            {d.status === 'pending_approval' && <Link to="/approvals" className="mt-2 inline-block text-sm text-indigo-700 hover:underline">Review in approval queue →</Link>}
          </article>
        )) : <p className="text-sm text-slate-500">No drafts.</p>}
      </Section>
      <Section title="CRM events">
        {lead.crm_events.length ? (
          <ul className="space-y-1 text-sm" data-testid="lead-crm-events">{lead.crm_events.map((e) => <li key={e.id}><StatusBadge status={e.status} /> {e.event_type.replace(/_/g, ' ')} · attempts {e.attempts}{e.external_id && ` · ${e.external_id}`}{e.last_error && <span className="text-rose-700"> · {e.last_error}</span>}</li>)}</ul>
        ) : <p className="text-sm text-slate-500">Nothing queued. CRM writes are created only when a reviewer approves a draft.</p>}
      </Section>
    </div>
  )
}
