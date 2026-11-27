export interface Meta {
  app_name: string; mode: 'demo' | 'production'; draft_generator: string; ai_enabled: boolean
  crm_adapter: string; crm_label: string; external_writes: string; version: string
}
export interface Batch { id: string; source: string; rows_received: number; leads_created: number; duplicates: number; invalid: number; with_missing_fields: number; duration_ms: number; created_at: string }
export interface LeadSummary {
  id: string; email: string | null; name: string; title: string | null; company: string | null; industry: string | null
  source: string; status: string; consent: string; score: number | null; tier: string | null; issues: number
  duplicate_count: number; follow_up_at: string | null; created_at: string
}
export interface Component { group: 'fit' | 'interest'; factor: string; points: number; max_points: number; reason: string }
export interface Score { id: string; total: number; fit_score: number; interest_score: number; tier: string; components: Component[]; model_version: string; created_at: string }
export interface Approval { id: string; decision: string; reviewer: string; comment: string | null; edited: boolean; created_at: string }
export interface Draft { id: string; lead_id: string; subject: string; body: string; generator: string; status: string; created_at: string; approval: Approval | null }
export interface CrmEvent { id: string; lead_id: string; draft_id: string | null; event_type: string; status: string; attempts: number; last_error: string | null; external_id: string | null; adapter: string; next_attempt_at: string | null; created_at: string; updated_at: string }
export interface Consent { id: string; channel: string; status: string; basis: string; evidence: string | null; created_at: string }
export interface Issue { field: string; code: string; message: string; severity: string }
export interface LeadDetail {
  id: string; email: string | null; first_name: string | null; last_name: string | null; title: string | null; source: string
  interest_text: string | null; pages_visited: number; demo_requested: boolean; status: string; consent_status: string
  validation_issues: Issue[]; duplicate_count: number; follow_up_at: string | null; is_synthetic: boolean; created_at: string
  company: { id: string; name: string; domain: string | null; industry: string | null; employee_count: number | null; country: string | null } | null
  consents: Consent[]; scores: Score[]; drafts: Draft[]; crm_events: CrmEvent[]
}
export interface FollowUp { lead_id: string; name: string; company: string | null; tier: string | null; follow_up_at: string; due: boolean; crm_task_status: string | null }
export interface Pipeline {
  generated_at: string; data_label: string
  totals: { leads: number; valid_leads: number; rows_received: number; duplicates_merged: number; invalid_rows: number; rows_with_missing_fields: number; duplicate_rate: number | null; invalid_rate: number | null }
  stages: { stage: string; count: number }[]; tiers: Record<'A' | 'B' | 'C', number>
  score_histogram: { bucket: string; count: number }[]; average_score: number | null
  drafts: { total: number; pending_approval: number; approved: number; rejected: number; approval_rate: number | null }
  crm: Record<'pending' | 'succeeded' | 'failed' | 'cancelled', number>
  follow_ups: { scheduled: number; due_now: number }; consent: Record<'granted' | 'withdrawn' | 'unknown', number>
  sources: Record<string, number>
  processing: { import_ms_total: number; import_ms_per_row: number | null; method: string }
  cost_per_lead: { value: number | null; is_estimate: boolean; formula: string; inputs: Record<string, number>; note: string }
  conversion: { value: null; note: string }
}
export interface EvalItem { ref: string; company: string | null; title: string | null; score: number; tier: string; label: number; rationale: string }
export interface Threshold { threshold: number; predicted_positive: number; true_positive: number; precision: number | null; recall: number | null }
export interface Evaluation { dataset: string; sample_size: number; positives: number; tier_a: Threshold; tier_a_or_b: Threshold; precision_at_10: number | null; ranking_auc: number | null; items: EvalItem[]; caveat: string }
export interface SyncResult { attempted: number; succeeded: number; retry_scheduled: number; failed: number; skipped_backoff: number; cancelled: number; replayed: number; waiting_for_contact: number }
