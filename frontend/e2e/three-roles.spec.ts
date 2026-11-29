import { APIRequestContext, expect, test } from '@playwright/test'
import {
  Account, MANAGER, apiContext, bearer, createApprovedStudent, createProfessor, loginThroughUi, minimalPdf, uniqueTitle,
} from './fixtures'

// student (étudiant) -> manager (responsable) -> professor (professeur)
test.describe.serial('Three-role journey', () => {
  let api: APIRequestContext
  let student: Account
  let professor: Account
  const title = uniqueTitle('Parcours 3 rôles')
  let defenseId: number

  test.beforeAll(async () => {
    api = await apiContext()
    student = await createApprovedStudent(api)
    professor = await createProfessor(api, 'Security')
  })

  test('1. student submits a request from the UI', async ({ page }) => {
    await loginThroughUi(page, student)
    await expect(page).toHaveURL(/\/student/)
    await page.goto('/student?page=upload')
    await page.getByLabel(/Title/).fill(title)
    await page.getByLabel(/Domain/).selectOption('Security')
    await page.locator('input[type="file"]').setInputFiles({ name: 'rapport.pdf', mimeType: 'application/pdf', buffer: minimalPdf() })
    await page.getByRole('button', { name: 'Submit Request' }).click()
    await expect(page.getByText(title)).toBeVisible({ timeout: 30_000 })

    const mine = await (await api.get('/api/v1/students/soutenance-requests', { headers: await bearer(api, student) })).json()
    defenseId = mine.find((d: any) => d.title === title).id
    expect(defenseId).toBeTruthy()
  })

  test('2. manager sees it, accepts it, builds the jury and schedules it', async ({ page }) => {
    await loginThroughUi(page, MANAGER)
    await page.goto('/dashboard/requests')
    await expect(page.getByText(title)).toBeVisible()

    const mgr = await bearer(api, MANAGER)
    expect((await api.patch(`/api/v1/thesis-defenses/${defenseId}`, { headers: mgr, data: { status: 'accepted' } })).status()).toBe(200)
    const jury = await api.post(`/api/v1/thesis-defenses/${defenseId}/jury`, {
      headers: mgr, data: { thesis_defense_id: defenseId, professor_id: professor.id, role: 'president' },
    })
    expect(jury.status(), await jury.text()).toBe(200)
    const room = await (await api.post('/api/v1/manager/rooms', { headers: mgr, data: { name: `E2E ${title}`.slice(0, 100) } })).json()
    const date = new Date(Date.now() + 14 * 24 * 3600 * 1000).toISOString().slice(0, 10)
    const scheduled = await api.patch(`/api/v1/thesis-defenses/${defenseId}`, {
      headers: mgr, data: { status: 'scheduled', defense_date: date, defense_time: '09:30:00', room_id: room.id },
    })
    expect(scheduled.status(), await scheduled.text()).toBe(200)
  })

  test('3. BUG-07: professor dashboard shows the real assigned defense', async ({ page }) => {
    test.fail(true, 'BUG-07: /assigned-soutenances is shadowed; the dashboard silently shows mock data')
    await loginThroughUi(page, professor)
    await expect(page).toHaveURL(/\/professor\/dashboard/)
    await expect(page.getByText(title)).toBeVisible({ timeout: 5000 })
  })

  test('4. professor downloads the report and evaluates (API)', async () => {
    const prof = await bearer(api, professor)
    const detail = await api.get(`/api/v1/professors/soutenances/${defenseId}`, { headers: prof })
    expect(detail.status()).toBe(200)
    const pdf = await api.get(`/api/v1/professors/soutenances/${defenseId}/report/download`, { headers: prof })
    expect(pdf.status()).toBe(200)
    expect((await pdf.body()).subarray(0, 5).toString()).toBe('%PDF-')
    const evaluation = await api.post(`/api/v1/professors/soutenances/${defenseId}/evaluation`, {
      headers: prof, data: { score: 16, comments: 'Très bon travail, soutenance claire.' },
    })
    expect(evaluation.status(), await evaluation.text()).toBe(200)
  })

  test('5. student sees the evaluated status', async ({ page }) => {
    await loginThroughUi(page, student)
    await page.goto('/student?page=history')
    await expect(page.getByText(title)).toBeVisible()
    // fresh student -> exactly one request card
    await expect(page.getByText('Evaluated', { exact: true })).toBeVisible()
  })
})
