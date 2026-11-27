import type { Batch, CrmEvent, Draft, Evaluation, FollowUp, LeadDetail, LeadSummary, Meta, Pipeline, SyncResult } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

const apiKey = () => sessionStorage.getItem('sales_api_key') ?? ''

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (!(init.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  if (apiKey()) headers['X-API-Key'] = apiKey()
  let res: Response
  try {
    res = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as Record<string, string>) } })
  } catch {
    throw new ApiError(0, 'Cannot reach the API server. Is the backend running on port 8110?')
  }
  if (!res.ok) {
    let body: { detail?: string; errors?: { loc: string[]; msg: string }[] } = {}
    try { body = await res.json() } catch { /* non-JSON error */ }
    const extra = body.errors?.length ? ': ' + body.errors.map((e) => `${e.loc.slice(1).join('.')} ${e.msg}`).join('; ') : ''
    throw new ApiError(res.status, (body.detail ?? `Request failed (${res.status})`) + extra)
  }
  return res.json() as Promise<T>
}

const post = <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export const api = {
  meta: () => request<Meta>('/api/meta'),
  pipeline: () => request<Pipeline>('/api/pipeline'),
  leads: (params: Record<string, string> = {}) => request<LeadSummary[]>('/api/leads?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v))),
  lead: (id: string) => request<LeadDetail>(`/api/leads/${id}`),
  batches: () => request<Batch[]>('/api/batches'),
  importCsv: (file: File) => { const fd = new FormData(); fd.append('file', file); return request<Batch>('/api/leads/import', { method: 'POST', body: fd }) },
  webhook: (lead: Record<string, unknown>) => post<Batch>('/api/leads/webhook', lead),
  loadDemo: () => post<Batch>('/api/demo/load'),
  resetDemo: () => post<{ status: string }>('/api/demo/reset'),
  scoreAll: () => post<{ scored: number }>('/api/leads/score-all'),
  score: (id: string) => post<LeadDetail>(`/api/leads/${id}/score`),
  draft: (id: string) => post<Draft>(`/api/leads/${id}/drafts`),
  unsubscribe: (id: string) => post<LeadDetail>(`/api/leads/${id}/unsubscribe`),
  grantConsent: (id: string, evidence: string) => post<LeadDetail>(`/api/leads/${id}/consent`, { evidence }),
  drafts: (status?: string) => request<Draft[]>('/api/drafts' + (status ? `?status=${status}` : '')),
  approve: (id: string, body: { reviewer: string; comment?: string; subject?: string; body?: string }) => post<Draft>(`/api/drafts/${id}/approve`, body),
  reject: (id: string, body: { reviewer: string; comment: string }) => post<Draft>(`/api/drafts/${id}/reject`, body),
  crmEvents: () => request<CrmEvent[]>('/api/crm/events'),
  sync: (force = false) => post<SyncResult>('/api/crm/sync', { force }),
  retry: (id: string) => post<CrmEvent>(`/api/crm/events/${id}/retry`),
  mockRecords: () => request<{ external_id: string; object_type: string; created_at: string; summary: string }[]>('/api/crm/mock-records'),
  faults: (failures: number) => post<{ remaining_failures: number }>('/api/demo/crm-faults', { failures }),
  followUps: () => request<FollowUp[]>('/api/follow-ups'),
  evaluation: () => request<Evaluation>('/api/scoring/evaluation'),
  model: () => request<Record<string, unknown>>('/api/scoring/model'),
}
