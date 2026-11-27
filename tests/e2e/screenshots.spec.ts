// Captures README screenshots from the running app: CAPTURE_SCREENSHOTS=1 npx playwright test screenshots.spec.ts
import { expect, test } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../screenshots')
test.skip(!process.env.CAPTURE_SCREENSHOTS, 'set CAPTURE_SCREENSHOTS=1 to capture screenshots')

test('capture screenshots of a seeded demo', async ({ page, request }) => {
  test.setTimeout(120_000)
  await request.post('/api/demo/reset')
  await request.post('/api/demo/load')
  await request.post('/api/leads/score-all')
  const leads = await (await request.get('/api/leads?consent=granted&status=scored')).json()
  const drafts = []
  for (const l of leads.slice(0, 7)) drafts.push(await (await request.post(`/api/leads/${l.id}/drafts`)).json())
  for (const d of drafts.slice(0, 4)) await request.post(`/api/drafts/${d.id}/approve`, { data: { reviewer: 'Erin Reviewer' } })
  await request.post(`/api/drafts/${drafts[4].id}/reject`, { data: { reviewer: 'Erin Reviewer', comment: 'Too generic for a Tier A lead' } })
  await request.post('/api/demo/crm-faults', { data: { failures: 2 } })
  await request.post('/api/crm/sync')

  const shot = async (url: string, name: string, ready: string) => {
    await page.goto(url)
    await expect(page.getByText(ready).first()).toBeVisible()
    await page.waitForTimeout(700)
    await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  }
  await shot('/', '01-pipeline-dashboard', 'Leads by stage')
  await shot('/leads', '02-leads-intake', 'Lead list')
  await shot(`/leads/${leads[0].id}`, '03-lead-score-explanation', 'Score explanation')
  await shot('/approvals', '04-approval-queue', 'Review:')
  await shot('/crm', '05-crm-sync-retries', 'Outbox events')
  await shot('/follow-ups', '06-follow-ups', 'scheduled')
  await shot('/evaluation', '07-scoring-evaluation', 'Ranked examples')
  await shot('/settings', '08-settings-model', 'Scoring model')
  const withdrawn = await (await request.get('/api/leads?consent=withdrawn')).json()
  await shot(`/leads/${withdrawn.find((l: { status: string }) => l.status === 'unsubscribed').id}`, '09-consent-blocked', 'Outreach is blocked')
  await page.setViewportSize({ width: 390, height: 844 })
  await shot('/', '10-mobile-dashboard', 'Valid leads')
})
