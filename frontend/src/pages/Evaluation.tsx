import { api } from '../api'
import { ErrorBox, Kpi, Loading, PageHeader, Section, TierBadge } from '../components/ui'
import { useLoad } from '../hooks'
import { num, pct } from '../format'

export default function Evaluation() {
  const { data: ev, error, loading } = useLoad(api.evaluation)
  if (loading && !ev) return <Loading />
  if (error) return <ErrorBox message={error} />
  if (!ev) return null
  return (
    <div className="space-y-6">
      <PageHeader title="Scoring evaluation" subtitle={`The rules model ranks ${ev.sample_size} labelled synthetic leads (${ev.dataset}); metrics are recomputed on every page load.`} />
      <div role="note" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900" data-testid="eval-caveat">{ev.caveat}</div>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi testId="eval-precision-a" label="Precision (Tier A)" value={pct(ev.tier_a.precision)} hint={`${ev.tier_a.true_positive}/${ev.tier_a.predicted_positive} predicted · recall ${pct(ev.tier_a.recall)}`} />
        <Kpi testId="eval-precision-ab" label="Precision (Tier A or B)" value={pct(ev.tier_a_or_b.precision)} hint={`${ev.tier_a_or_b.true_positive}/${ev.tier_a_or_b.predicted_positive} · recall ${pct(ev.tier_a_or_b.recall)}`} />
        <Kpi label="Precision @10" value={pct(ev.precision_at_10)} hint="Top 10 by score" />
        <Kpi testId="eval-auc" label="Ranking AUC" value={num(ev.ranking_auc, 3)} hint={`${ev.positives} positives of ${ev.sample_size}`} />
      </div>
      <Section title="Ranked examples" subtitle="Label = rubric outcome (1 = qualified). Rows where the tier disagrees with the label are highlighted.">
        <div className="overflow-x-auto"><table className="min-w-full divide-y divide-slate-200" data-testid="eval-table">
          <thead><tr><th className="th">#</th><th className="th">Ref</th><th className="th">Company / title</th><th className="th">Score</th><th className="th">Label</th><th className="th">Rubric rationale</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{ev.items.map((i, n) => {
            const miss = (i.tier === 'A') !== (i.label === 1)
            return (
              <tr key={i.ref} className={miss ? 'bg-amber-50' : ''}>
                <td className="td">{n + 1}</td><td className="td font-mono text-xs">{i.ref}</td>
                <td className="td">{i.company}<div className="text-xs text-slate-500">{i.title}</div></td>
                <td className="td">{i.score} <TierBadge tier={i.tier} /></td>
                <td className="td">{i.label ? <span className="badge bg-emerald-100 text-emerald-800">qualified</span> : <span className="badge bg-slate-200 text-slate-700">not qualified</span>}</td>
                <td className="td text-xs">{i.rationale}</td>
              </tr>)
          })}</tbody>
        </table></div>
      </Section>
    </div>
  )
}
