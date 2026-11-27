import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { Empty, ErrorBox, Kpi, Loading, PageHeader, Section } from '../components/ui'
import { useLoad } from '../hooks'
import { money, num, pct } from '../format'

const TIER_COLORS = { A: '#10b981', B: '#f59e0b', C: '#94a3b8' }
const CONSENT_COLORS = { granted: '#10b981', unknown: '#94a3b8', withdrawn: '#f43f5e' }

export default function Dashboard() {
  const { data: p, error, loading } = useLoad(api.pipeline)
  if (loading && !p) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!p) return null
  if (p.totals.leads === 0) {
    return (
      <>
        <PageHeader title="Pipeline dashboard" />
        <Empty title="No leads yet" action={<Link to="/leads" className="btn-primary">Go to lead intake</Link>}>
          Import a CSV, send a webhook, or load the 100 synthetic demo leads to populate the pipeline.
        </Empty>
      </>
    )
  }
  const tierData = (['A', 'B', 'C'] as const).map((t) => ({ name: `Tier ${t}`, value: p.tiers[t], fill: TIER_COLORS[t] }))
  const consentData = (['granted', 'unknown', 'withdrawn'] as const).map((k) => ({ name: k, value: p.consent[k], fill: CONSENT_COLORS[k] }))
  return (
    <div className="space-y-6">
      <PageHeader title="Pipeline dashboard" subtitle={<>All figures are computed from stored records ({p.data_label}). Generated {new Date(p.generated_at).toLocaleString()}.</>} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi testId="kpi-leads" label="Valid leads" value={num(p.totals.valid_leads)} hint={`${num(p.totals.rows_received)} rows received`} />
        <Kpi testId="kpi-duplicates" label="Duplicate rate" value={pct(p.totals.duplicate_rate)} hint={`${p.totals.duplicates_merged} duplicates merged · ${p.totals.invalid_rows} invalid`} />
        <Kpi testId="kpi-score" label="Average score" value={num(p.average_score, 1)} hint={`Tier A ${p.tiers.A} · B ${p.tiers.B} · C ${p.tiers.C}`} />
        <Kpi testId="kpi-approvals" label="Awaiting approval" value={num(p.drafts.pending_approval)} hint={`Approval rate ${pct(p.drafts.approval_rate)}`} />
        <Kpi testId="kpi-crm" label="CRM writes succeeded" value={num(p.crm.succeeded)} hint={`${p.crm.pending} pending · ${p.crm.failed} failed`} />
        <Kpi testId="kpi-followups" label="Follow-ups scheduled" value={num(p.follow_ups.scheduled)} hint={`${p.follow_ups.due_now} due now`} />
        <Kpi testId="kpi-processing" label="Import time per row" value={p.processing.import_ms_per_row === null ? '—' : `${p.processing.import_ms_per_row.toFixed(2)} ms`} hint="Measured server-side" />
        <Kpi testId="kpi-cost" label="Cost per lead (estimate)" value={money(p.cost_per_lead.value)} hint="From configured assumptions" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Leads by stage" subtitle="Current status of every lead record">
          <div className="h-64" role="img" aria-label="Bar chart of leads by stage">
            <ResponsiveContainer><BarChart data={p.stages}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="stage" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip /><Bar dataKey="count" fill="#6366f1" isAnimationActive={false} /></BarChart></ResponsiveContainer>
          </div>
        </Section>
        <Section title="Score distribution" subtitle="Latest explainable score per lead (0–100)">
          <div className="h-64" role="img" aria-label="Histogram of lead scores">
            <ResponsiveContainer><BarChart data={p.score_histogram}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="bucket" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip /><Bar dataKey="count" fill="#0ea5e9" isAnimationActive={false} /></BarChart></ResponsiveContainer>
          </div>
        </Section>
        <Section title="Priority tiers" subtitle="A ≥ 65, B 40–64.9, C < 40">
          <div className="h-64" role="img" aria-label="Pie chart of tiers">
            <ResponsiveContainer><PieChart><Pie data={tierData} dataKey="value" nameKey="name" outerRadius={90} label isAnimationActive={false}>{tierData.map((d) => <Cell key={d.name} fill={d.fill} />)}</Pie><Legend /><Tooltip /></PieChart></ResponsiveContainer>
          </div>
        </Section>
        <Section title="Consent status" subtitle="Only 'granted' leads can receive outreach drafts">
          <div className="h-64" role="img" aria-label="Pie chart of consent status">
            <ResponsiveContainer><PieChart><Pie data={consentData} dataKey="value" nameKey="name" outerRadius={90} label isAnimationActive={false}>{consentData.map((d) => <Cell key={d.name} fill={d.fill} />)}</Pie><Legend /><Tooltip /></PieChart></ResponsiveContainer>
          </div>
        </Section>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="How these numbers are calculated">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
            <li><strong>Duplicate rate</strong> = duplicate rows merged ÷ rows received.</li>
            <li><strong>Import time per row</strong>: {p.processing.method}</li>
            <li><strong>Cost per lead</strong> = {p.cost_per_lead.formula}. {p.cost_per_lead.note}</li>
          </ul>
        </Section>
        <Section title="Conversion" testId="conversion">
          <p className="text-sm text-slate-600"><strong>Not reported.</strong> {p.conversion.note} This dashboard shows operational metrics only.</p>
        </Section>
      </div>
    </div>
  )
}
