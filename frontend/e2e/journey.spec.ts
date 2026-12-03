import { execFileSync } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

const backend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../backend')
const py = path.join(backend, '.venv', 'Scripts', 'python.exe')

/** Independent read straight from MySQL (not through the API) to prove persistence. */
function db(name: string, arg?: string): unknown[][] {
  const out = execFileSync(py, [path.join(backend, 'scripts', 'db_query.py'), name, ...(arg ? [arg] : [])], {
    cwd: backend,
    env: { ...process.env, PYTHONPATH: backend },
    encoding: 'utf8',
  })
  return JSON.parse(out.trim().split('\n').pop()!)
}

const PASSWORD = 'Demo@12345'
const SUBJECT = `E2E account takeover ${Date.now()}`
const COMPLAINT =
  'My account has been accessed by someone else. I received a login notification from an unknown location and I can no longer access my account.'

test('full support journey on the real stack (React + Flask + MySQL + Gemini)', async ({ page }) => {
  const nav = page.getByRole('navigation', { name: 'Main navigation' })
  // 1. log in
  await page.goto('/')
  await page.getByLabel('Email').fill('manager1@supportdesk.example')
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()

  // 2. dashboard with real statistics
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
  const stats = page.getByLabel('Key statistics')
  await expect(stats.getByText('Total requests')).toBeVisible()
  const totalBefore = db('total_count')[0][0] as number
  await expect(stats).toContainText(String(totalBefore))
  await expect(page.getByRole('region', { name: 'Overdue requests' })).toBeVisible()

  // 3. support requests table
  await nav.getByRole('link', { name: 'Support Requests', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Support Requests', exact: true })).toBeVisible()
  await expect(page.getByRole('table')).toBeVisible()
  expect(await page.getByRole('row').count()).toBeGreaterThan(5)

  // 4. create the "account compromised" ticket (Demo 1)
  await page.getByRole('button', { name: 'New request' }).click()
  const dialog = page.getByRole('dialog', { name: 'New support request' })
  await dialog.getByLabel('Search customers').fill('102')
  await dialog.getByRole('button', { name: /^#102/ }).click()
  await dialog.getByLabel('Subject').fill(SUBJECT)
  await dialog.getByLabel('Complaint description').fill(COMPLAINT)
  await dialog.getByRole('button', { name: /preview ai analysis/i }).click()
  await expect(dialog.getByRole('region', { name: /ai analysis preview/i })).toContainText('Critical', { timeout: 60_000 })
  await dialog.getByRole('button', { name: 'Create request' }).click()

  // 6. ticket details: Critical + reasoning + suggested action
  await expect(page.getByRole('heading', { name: SUBJECT })).toBeVisible({ timeout: 60_000 })
  const ai = page.getByRole('region', { name: 'AI recommendation' })
  await expect(ai).toContainText('Critical')
  await expect(ai).toContainText('Security')
  await expect(ai).toContainText('Why:')
  await expect(ai).toContainText('Suggested action:')
  const id = Number(page.url().split('/').pop())

  // 5. verify the ticket is stored in MySQL
  const [row] = db('ticket_by_subject', SUBJECT)
  expect(row[0]).toBe(id)
  expect(row[1]).toBe('New')
  expect(row[2]).toBe('Critical')
  expect(row[3]).toBe('Security')
  expect(db('ai_for_ticket', String(id))[0][0]).toBe('Critical')

  // 7-8. assign, update status, add internal note (Demo 4)
  await page.getByLabel('Assign to').selectOption({ label: 'Aisha Khan (agent)' })
  await page.getByRole('button', { name: 'Assign', exact: true }).click()
  await expect(page.getByText('Assignment updated')).toBeVisible()
  await page.getByLabel('New status').selectOption('In Progress')
  await page.getByRole('button', { name: 'Update status' }).click()
  await expect(page.getByText('Status updated')).toBeVisible()
  await page.getByLabel('Add internal note').fill('Contacted security team, account locked.')
  await page.getByRole('button', { name: 'Add note' }).click()
  await expect(page.getByText('Note added')).toBeVisible()
  const history = page.getByRole('list', { name: 'Activity history' })
  await expect(history).toContainText('Status changed: Assigned → In Progress')
  await expect(history).toContainText('Assigned to Aisha Khan')
  await expect(history).toContainText('Contacted security team')
  const [after] = db('ticket_by_subject', SUBJECT)
  expect(after[1]).toBe('In Progress')
  expect(after[4]).not.toBeNull()
  expect(db('history_types', String(id)).map((r) => r[0])).toEqual(['created', 'assignment', 'status_change', 'comment'])

  // dashboard reflects the new unresolved count straight from MySQL
  await nav.getByRole('link', { name: 'Dashboard', exact: true }).click()
  const unresolved = db('unresolved_count')[0][0] as number
  await expect(page.getByLabel('Key statistics')).toContainText(String(totalBefore + 1))
  await expect(page.getByLabel('Key statistics')).toContainText(String(unresolved))

  // 9. customer history
  await nav.getByRole('link', { name: 'Customers', exact: true }).click()
  await page.getByLabel('Search customers').fill('102')
  await page.getByRole('link', { name: /Fatima Ibrahim/ }).click()
  await expect(page.getByRole('heading', { name: 'Fatima Ibrahim' })).toBeVisible()
  await expect(page.getByRole('region', { name: /current unresolved problems/i })).toContainText(SUBJECT)

  // 10-11. AI assistant answers from real DB records
  await nav.getByRole('link', { name: 'AI Assistant', exact: true }).click()
  await page.getByRole('button', { name: 'Show all critical unresolved tickets.' }).click()
  await expect(page.getByText(/data source: get_/i)).toBeVisible({ timeout: 90_000 })
  const bubbles = page.getByLabel('Conversation').locator('div.bg-slate-100')
  const text = await bubbles.last().innerText()
  const mentioned = [...text.matchAll(/#(\d+)/g)].map((m) => Number(m[1]))
  const critical = new Set(db('critical_open_ids').map((r) => r[0] as number))
  expect(mentioned.length).toBeGreaterThan(0)
  for (const m of mentioned) expect(critical.has(m), `ticket #${m} must be an open Critical ticket in MySQL`).toBe(true)

  // 12. log out; protected routes are closed again
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
  await page.goto('/tickets')
  await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible()
})
