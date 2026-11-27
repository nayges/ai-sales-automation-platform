import { api } from '../api'
import { ErrorBox, Field, Loading, PageHeader, Section } from '../components/ui'
import { useLoad } from '../hooks'
import type { Meta } from '../types'

export default function Settings({ meta }: { meta: Meta | null }) {
  const model = useLoad(api.model)
  const p = useLoad(api.pipeline)
  return (
    <div className="space-y-6">
      <PageHeader title="Settings & scoring model" subtitle="Configuration is read from environment variables on the server; this page is read-only." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Runtime">
          {meta ? <dl className="grid grid-cols-2 gap-3">
            <Field label="Mode">{meta.mode}</Field><Field label="Version">{meta.version}</Field>
            <Field label="Draft generator">{meta.draft_generator}</Field><Field label="AI model enabled">{meta.ai_enabled ? 'yes' : 'no'}</Field>
            <Field label="CRM adapter">{meta.crm_label}</Field><Field label="External writes">{meta.external_writes}</Field>
          </dl> : <Loading />}
        </Section>
        <Section title="Cost-per-lead assumptions" subtitle="Estimates used by the dashboard (configure via environment variables)">
          {p.error ? <ErrorBox message={p.error} /> : p.data ? <dl className="grid grid-cols-2 gap-3">
            {Object.entries(p.data.cost_per_lead.inputs).map(([k, v]) => <Field key={k} label={k.replace(/_/g, ' ')}>{v}</Field>)}
          </dl> : <Loading />}
        </Section>
      </div>
      <Section title="Scoring model (deterministic rules)" subtitle="Exactly what the scorer uses. No machine learning or AI model is involved in scoring.">
        {model.error ? <ErrorBox message={model.error} /> : model.data ? <pre className="overflow-x-auto rounded bg-slate-50 p-3 text-xs text-slate-700" data-testid="model-json">{JSON.stringify(model.data, null, 2)}</pre> : <Loading />}
      </Section>
    </div>
  )
}
