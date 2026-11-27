import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, Spinner, StatusBadge, Success, TierBadge } from '../components/ui'
import { useLoad } from '../hooks'
import { dateTime } from '../format'
import type { Draft, LeadDetail } from '../types'

function Review({ draft, onDone }: { draft: Draft; onDone: (msg: string) => void }) {
  const [lead, setLead] = useState<LeadDetail | null>(null)
  const [subject, setSubject] = useState(draft.subject)
  const [body, setBody] = useState(draft.body)
  const [reviewer, setReviewer] = useState(localStorage.getItem('sales_reviewer') ?? '')
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => { api.lead(draft.lead_id).then(setLead).catch((e) => setErr(e.message)) }, [draft.lead_id])
  const score = lead?.scores.at(-1)

  async function decide(kind: 'approve' | 'reject') {
    setErr('')
    if (reviewer.trim().length < 2) return setErr('Enter your name as the reviewer.')
    if (kind === 'reject' && comment.trim().length < 3) return setErr('A comment is required when rejecting.')
    setBusy(kind)
    localStorage.setItem('sales_reviewer', reviewer)
    try {
      if (kind === 'approve') await api.approve(draft.id, { reviewer, comment: comment || undefined, subject, body })
      else await api.reject(draft.id, { reviewer, comment })
      onDone(kind === 'approve' ? 'Approved. Three CRM writes were queued (contact, outreach task, follow-up task). Run a CRM sync to process them.' : 'Draft rejected. No CRM writes were queued.')
    } catch (e) { setErr((e as Error).message) } finally { setBusy('') }
  }

  return (
    <Section title={`Review: ${subject}`} subtitle={<>For <Link className="text-indigo-700 hover:underline" to={`/leads/${draft.lead_id}`}>{lead ? [lead.first_name, lead.last_name].join(' ') : '…'}</Link> · {draft.generator} · created {dateTime(draft.created_at)}</>} testId="review-panel">
      {lead && <p className="mb-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">Consent <StatusBadge status={lead.consent_status} /> Score <strong>{score?.total ?? '—'}</strong> <TierBadge tier={score?.tier ?? null} /> {lead.company?.name}</p>}
      <div className="space-y-3">
        <div><label className="label" htmlFor="subject">Subject</label><input id="subject" className="input" value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={200} /></div>
        <div><label className="label" htmlFor="body">Body (the unsubscribe footer must stay)</label><textarea id="body" className="input h-72 font-mono text-xs" value={body} onChange={(e) => setBody(e.target.value)} /></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div><label className="label" htmlFor="reviewer">Reviewer name</label><input id="reviewer" className="input" value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Your name" /></div>
          <div><label className="label" htmlFor="comment">Comment (required to reject)</label><input id="comment" className="input" value={comment} onChange={(e) => setComment(e.target.value)} /></div>
        </div>
        <ErrorBox message={err} />
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" data-testid="approve-btn" disabled={!!busy} onClick={() => decide('approve')}>{busy === 'approve' && <Spinner />}Approve & queue CRM writes</button>
          <button className="btn-danger" data-testid="reject-btn" disabled={!!busy} onClick={() => decide('reject')}>{busy === 'reject' && <Spinner />}Reject</button>
        </div>
      </div>
    </Section>
  )
}

export default function Approvals() {
  const { data, error, loading, reload } = useLoad(() => api.drafts())
  const [selected, setSelected] = useState<string | null>(null)
  const [msg, setMsg] = useState('')
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox message={error} />
  const pending = (data ?? []).filter((d) => d.status === 'pending_approval')
  const decided = (data ?? []).filter((d) => d.status !== 'pending_approval').reverse()
  const current = pending.find((d) => d.id === selected) ?? pending[0]
  return (
    <div className="space-y-6">
      <PageHeader title="Approval queue" subtitle="A named human must approve every outreach draft before anything is written to the CRM. Consent is re-checked at approval time." />
      <Success message={msg} />
      {!pending.length ? <Empty title="No drafts awaiting approval">Open a lead with granted consent and click “Draft outreach”.</Empty> : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Section title={`Pending (${pending.length})`}>
            <ul className="space-y-1" data-testid="pending-list">
              {pending.map((d) => (
                <li key={d.id}><button className={`w-full rounded-lg px-3 py-2 text-left text-sm ${current?.id === d.id ? 'bg-indigo-50 text-indigo-800' : 'hover:bg-slate-50'}`} onClick={() => setSelected(d.id)}>{d.subject}<div className="text-xs text-slate-500">{dateTime(d.created_at)}</div></button></li>
              ))}
            </ul>
          </Section>
          <div className="lg:col-span-2">{current && <Review key={current.id} draft={current} onDone={(m) => { setMsg(m); setSelected(null); reload() }} />}</div>
        </div>
      )}
      <Section title="Decision history">
        {decided.length ? (
          <div className="overflow-x-auto"><table className="min-w-full divide-y divide-slate-200" data-testid="decision-table">
            <thead><tr><th className="th">Draft</th><th className="th">Status</th><th className="th">Reviewer</th><th className="th">When</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{decided.map((d) => <tr key={d.id}><td className="td"><Link className="text-indigo-700 hover:underline" to={`/leads/${d.lead_id}`}>{d.subject}</Link></td><td className="td"><StatusBadge status={d.status} /></td><td className="td">{d.approval?.reviewer ?? '—'}{d.approval?.edited ? ' (edited)' : ''}</td><td className="td">{dateTime(d.approval?.created_at ?? d.created_at)}</td></tr>)}</tbody>
          </table></div>
        ) : <p className="text-sm text-slate-500">No decisions yet.</p>}
      </Section>
    </div>
  )
}
