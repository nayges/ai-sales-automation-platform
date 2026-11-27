import { expect, test, type Page } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const SAMPLE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../sample-data/leads_100.csv')

test.beforeEach(async ({ request }) => {
  expect((await request.post('/api/demo/reset')).ok()).toBeTruthy()
})

async function loadDemo(page: Page) {
  await page.goto('/leads')
  await page.getByTestId('load-demo').click()
  await expect(page.getByTestId('success')).toContainText('100 rows: 84 new leads, 12 duplicates merged, 4 invalid')
  await page.getByTestId('score-all').click()
  await expect(page.getByTestId('success')).toContainText('Scored 84')
}

test('dashboard shows empty state and demo labelling', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('demo-banner')).toContainText('simulated CRM')
  await expect(page.getByTestId('demo-banner')).toContainText('deterministic template')
  await expect(page.getByTestId('empty-state')).toContainText('No leads yet')
})

test('core workflow: import, score, draft, approve, CRM sync with retry, follow-up, dashboard', async ({ page }) => {
  await loadDemo(page)
  await page.getByLabel('Consent').selectOption('granted')
  await page.getByLabel('Status').selectOption('scored')
  const first = page.getByTestId('lead-table').locator('tbody tr').first()
  await first.getByRole('link').click()
  await expect(page.getByTestId('score-explanation')).toBeVisible()
  await expect(page.getByTestId('score-explanation')).toContainText('industry')
  await page.getByTestId('draft-btn').click()
  await expect(page.getByTestId('success')).toContainText('approval queue')
  await expect(page.getByTestId('draft')).toContainText('opt out')

  await page.getByTestId('nav-approvals').click()
  await expect(page.getByTestId('review-panel')).toBeVisible()
  await page.getByLabel('Reviewer name').fill('Erin Reviewer')
  await page.getByTestId('approve-btn').click()
  await expect(page.getByTestId('success')).toContainText('Three CRM writes were queued')
  await expect(page.getByTestId('decision-table')).toContainText('Erin Reviewer')

  await page.getByTestId('nav-crm').click()
  await expect(page.getByTestId('crm-pending')).toContainText('3')
  await page.getByLabel('Failures').fill('1')
  await page.getByTestId('fault-btn').click()
  await expect(page.getByTestId('success')).toContainText('fail the next 1')
  await page.getByTestId('sync-btn').click()
  await expect(page.getByTestId('success')).toContainText('0 succeeded, 1 scheduled for retry')
  await expect(page.getByTestId('crm-table')).toContainText('Simulated CRM outage')
  await page.getByTestId('force-sync-btn').click()
  await expect(page.getByTestId('success')).toContainText('3 attempted, 3 succeeded')
  await expect(page.getByTestId('crm-succeeded')).toContainText('3')
  await expect(page.getByTestId('mock-records').locator('li')).toHaveCount(3)

  await page.getByTestId('nav-follow-ups').click()
  await expect(page.getByTestId('followup-table').locator('tbody tr')).toHaveCount(1)

  await page.getByTestId('nav-dashboard').click()
  await expect(page.getByTestId('kpi-leads')).toContainText('84')
  await expect(page.getByTestId('kpi-duplicates')).toContainText('12.0%')
  await expect(page.getByTestId('kpi-crm')).toContainText('3')
  await expect(page.getByTestId('conversion')).toContainText('Not reported')
})

test('outreach is blocked for withdrawn consent', async ({ page }) => {
  await loadDemo(page)
  await page.getByLabel('Consent').selectOption('withdrawn')
  await page.getByTestId('lead-table').locator('tbody tr').first().getByRole('link').click()
  await expect(page.getByTestId('consent-warning')).toContainText('unsubscribed')
  await expect(page.getByTestId('draft-btn')).toBeDisabled()
})

test('unsubscribe cancels the pending draft; rejection needs a comment', async ({ page }) => {
  await loadDemo(page)
  await page.getByLabel('Consent').selectOption('granted')
  await page.getByLabel('Status').selectOption('scored')
  const rows = page.getByTestId('lead-table').locator('tbody tr')
  await rows.nth(1).getByRole('link').click()
  await page.getByTestId('draft-btn').click()
  await expect(page.getByTestId('draft')).toContainText('pending approval')
  const leadUrl = page.url()

  await page.getByTestId('nav-approvals').click()
  await page.getByLabel('Reviewer name').fill('Erin Reviewer')
  await page.getByTestId('reject-btn').click()
  await expect(page.getByTestId('error')).toContainText('comment is required')

  await page.goto(leadUrl)
  await page.getByTestId('unsubscribe-btn').click()
  await expect(page.getByTestId('success')).toContainText('unsubscribed')
  await expect(page.getByTestId('draft')).toContainText('cancelled')
  await expect(page.getByTestId('consent-ledger')).toContainText('operator recorded request')
  await page.getByTestId('nav-approvals').click()
  await expect(page.getByTestId('empty-state')).toBeVisible()
})

test('CSV upload reports duplicates and invalid rows; bad CSV shows an error', async ({ page }) => {
  await page.goto('/leads')
  await page.getByTestId('csv-input').setInputFiles(SAMPLE)
  await expect(page.getByTestId('success')).toContainText('84 new leads, 12 duplicates merged, 4 invalid')
  await page.getByTestId('csv-input').setInputFiles({ name: 'bad.csv', mimeType: 'text/csv', buffer: Buffer.from('name,phone\nA,1\n') })
  await expect(page.getByTestId('error')).toContainText("'email' column")
})

test('scoring evaluation shows labelled-set metrics with caveat', async ({ page }) => {
  await page.goto('/evaluation')
  await expect(page.getByTestId('eval-caveat')).toContainText('synthetic')
  await expect(page.getByTestId('eval-precision-a')).toContainText('%')
  await expect(page.getByTestId('eval-table').locator('tbody tr')).toHaveCount(40)
})

test('mobile navigation works', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByTestId('menu-button').click()
  await page.getByRole('dialog').getByRole('link', { name: 'Scoring evaluation' }).click()
  await expect(page.getByRole('heading', { name: 'Scoring evaluation' })).toBeVisible()
})
