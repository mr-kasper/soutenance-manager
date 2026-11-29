import { APIRequestContext, Page, expect, request as playwrightRequest } from '@playwright/test'

export const API_URL = process.env.E2E_API_URL ?? 'http://localhost:8000'
export const MANAGER = {
  email: process.env.E2E_MANAGER_EMAIL ?? 'manager@example.com',
  password: process.env.E2E_MANAGER_PASSWORD ?? 'password',
}

const runId = `${Date.now()}${Math.floor(Math.random() * 1000)}`
let counter = 0
const unique = () => `${runId}${++counter}`

export type Account = { email: string; password: string; id?: number }

export async function apiContext(): Promise<APIRequestContext> {
  return playwrightRequest.newContext({ baseURL: API_URL })
}

export async function tokenFor(api: APIRequestContext, account: Account): Promise<string> {
  const response = await api.post('/api/v1/auth/login', { form: { username: account.email, password: account.password } })
  expect(response.status(), await response.text()).toBe(200)
  return (await response.json()).access_token
}

export async function bearer(api: APIRequestContext, account: Account) {
  return { Authorization: `Bearer ${await tokenFor(api, account)}` }
}

/** Register a student through the public API and approve it as the manager. */
export async function createApprovedStudent(api: APIRequestContext): Promise<Account> {
  const id = unique()
  const account = { email: `e2e.student.${id}@example.com`, password: 'Etud!ant2026' }
  const registration = await api.post('/api/v1/auth/register/student', {
    data: {
      first_name: 'E2E', last_name: `Student${id}`, cni: `E${id}`.slice(0, 20), cne: `C${id}`.slice(0, 20),
      email: account.email, phone: '0600000000', password: account.password,
    },
  })
  expect(registration.status(), await registration.text()).toBe(201)

  const mgr = await bearer(api, MANAGER)
  const pending = await (await api.get('/api/v1/manager/pending-students', { headers: mgr })).json()
  const user = pending.find((u: any) => u.email === account.email)
  const approve = await api.patch(`/api/v1/manager/pending-students/${user.id}/approve`, { headers: mgr })
  expect(approve.status()).toBe(200)
  return { ...account, id: user.id }
}

export async function createProfessor(api: APIRequestContext, specialty = 'Security'): Promise<Account> {
  const id = unique()
  const account = { email: `e2e.prof.${id}@example.com`, password: 'Pr0f!2026' }
  const mgr = await bearer(api, MANAGER)
  const response = await api.post('/api/v1/manager/professors', {
    headers: mgr,
    data: { first_name: 'E2E', last_name: `Prof${id}`, email: account.email, phone: '0600000001', password: account.password, specialty },
  })
  expect(response.status(), await response.text()).toBe(201)
  return { ...account, id: (await response.json()).id }
}

export async function loginThroughUi(page: Page, account: Account) {
  await page.goto('/login')
  await page.getByLabel('Email Address').fill(account.email)
  await page.getByLabel('Password').fill(account.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

export function uniqueTitle(prefix = 'E2E thesis') {
  return `${prefix} ${unique()}`
}

/** Minimal valid one-page PDF (same structure as backend/tests/pdf_factory.py). */
export function minimalPdf(text = 'This thesis proposes a secure IoT architecture for smart homes.'): Buffer {
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [4 0 R] /Count 1 >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>',
  ]
  const stream = `BT /F1 12 Tf 72 720 Td (${text}) Tj ET`
  objects.push(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`)
  let body = '%PDF-1.4\n'
  const offsets: number[] = []
  objects.forEach((obj, index) => {
    offsets.push(body.length)
    body += `${index + 1} 0 obj\n${obj}\nendobj\n`
  })
  const xref = body.length
  body += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  body += offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')
  body += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  return Buffer.from(body, 'latin1')
}
