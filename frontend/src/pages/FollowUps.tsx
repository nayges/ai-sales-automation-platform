import { Link } from 'react-router-dom'
import { api } from '../api'
import { Empty, ErrorBox, Loading, PageHeader, Section, StatusBadge, TierBadge } from '../components/ui'
import { useLoad } from '../hooks'
import { date } from '../format'

export default function FollowUps() {
  const { data, error, loading } = useLoad(api.followUps)
  if (loading && !data) return <Loading />
  if (error) return <ErrorBox message={error} />
  return (
    <div className="space-y-6">
      <PageHeader title="Follow-ups" subtitle="Scheduled when a draft is approved: Tier A +2, Tier B +3, Tier C +5 business days (weekends skipped; public holidays are not modelled). Each follow-up is also queued as a CRM task." />
      {!data?.length ? <Empty title="No follow-ups scheduled">Approve a draft to schedule a follow-up.</Empty> : (
        <Section title={`${data.length} scheduled`}>
          <div className="overflow-x-auto"><table className="min-w-full divide-y divide-slate-200" data-testid="followup-table">
            <thead><tr><th className="th">Due</th><th className="th">Lead</th><th className="th">Company</th><th className="th">Tier</th><th className="th">CRM task</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{data.map((f) => (
              <tr key={f.lead_id}>
                <td className="td">{date(f.follow_up_at)} {f.due && <span className="badge bg-rose-100 text-rose-800">due</span>}</td>
                <td className="td"><Link className="text-indigo-700 hover:underline" to={`/leads/${f.lead_id}`}>{f.name}</Link></td>
                <td className="td">{f.company ?? '—'}</td>
                <td className="td"><TierBadge tier={f.tier} /></td>
                <td className="td">{f.crm_task_status ? <StatusBadge status={f.crm_task_status} /> : '—'}</td>
              </tr>))}</tbody>
          </table></div>
        </Section>
      )}
    </div>
  )
}
