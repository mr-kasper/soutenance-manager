import { expect, test } from '@playwright/test'
import { MANAGER, apiContext, createApprovedStudent, createProfessor, loginThroughUi } from './fixtures'

test.describe('Per-role login and route guards', () => {
  test('manager lands on /dashboard', async ({ page }) => {
    await loginThroughUi(page, MANAGER)
    await expect(page).toHaveURL(/\/dashboard$/)
  })

  test('student lands on /student and cannot open the manager dashboard', async ({ page }) => {
    const student = await createApprovedStudent(await apiContext())
    await loginThroughUi(page, student)
    await expect(page).toHaveURL(/\/student/)
    await page.goto('/dashboard')
    await expect(page).toHaveURL(/\/student/)
  })

  test('professor lands on /professor/dashboard and cannot open /student', async ({ page }) => {
    const professor = await createProfessor(await apiContext())
    await loginThroughUi(page, professor)
    await expect(page).toHaveURL(/\/professor\/dashboard/)
    await page.goto('/student')
    await expect(page).toHaveURL(/\/professor\/dashboard/)
  })

  test('wrong password shows the backend message', async ({ page }) => {
    await loginThroughUi(page, { email: MANAGER.email, password: 'definitely-wrong' })
    await expect(page.getByText(/Incorrect password/)).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
  })

  test('BUG-01: a pending (not yet approved) student cannot log in', async ({ page }) => {
    test.fail(true, 'BUG-01: login does not check is_active')
    const api = await apiContext()
    const email = `e2e.pending.${Date.now()}@example.com`
    const response = await api.post('/api/v1/auth/register/student', {
      data: { first_name: 'P', last_name: 'Ending', cni: `P${Date.now()}`.slice(0, 20), cne: `Q${Date.now()}`.slice(0, 20), email, phone: '0600000000', password: 'Etud!ant2026' },
    })
    expect(response.status()).toBe(201)
    await loginThroughUi(page, { email, password: 'Etud!ant2026' })
    await page.waitForTimeout(1500)
    await expect(page).toHaveURL(/\/login/)
  })
})
