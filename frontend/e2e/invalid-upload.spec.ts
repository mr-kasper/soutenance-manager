import { expect, test } from '@playwright/test'
import { apiContext, createApprovedStudent, loginThroughUi, minimalPdf, uniqueTitle } from './fixtures'

const PNG = Buffer.from('89504e470d0a1a0a0000000d4948445200000001000000010806000000', 'hex')

test.describe('Student upload UX', () => {
  test.beforeEach(async ({ page }) => {
    const student = await createApprovedStudent(await apiContext())
    await loginThroughUi(page, student)
    await expect(page).toHaveURL(/\/student/)
    await page.goto('/student?page=upload')
    await expect(page.getByRole('heading', { name: 'Submit New Request' })).toBeVisible()
  })

  const fileInput = (page: import('@playwright/test').Page) => page.locator('input[type="file"]')

  test('a PNG renamed to .pdf is rejected by the server with a readable message', async ({ page }) => {
    await page.getByLabel(/Title/).fill(uniqueTitle('Renamed PNG'))
    await fileInput(page).setInputFiles({ name: 'image.pdf', mimeType: 'application/pdf', buffer: PNG })
    await expect(page.getByText('image.pdf')).toBeVisible()
    await page.getByRole('button', { name: 'Submit Request' }).click()
    await expect(page.getByText('The file is not a valid PDF (missing %PDF- header)')).toBeVisible()
  })

  test('a file over 10 MB is refused client-side', async ({ page }) => {
    const big = Buffer.concat([minimalPdf(), Buffer.alloc(11 * 1024 * 1024)])
    await fileInput(page).setInputFiles({ name: 'big.pdf', mimeType: 'application/pdf', buffer: big })
    await expect(page.getByText('File size must be less than 10MB')).toBeVisible()
  })

  test('BUG-11: a .txt file gets an explanation', async ({ page }) => {
    test.fail(true, 'BUG-11: the dropzone filters the file before the custom message can be shown')
    await fileInput(page).setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
    await expect(page.getByText(/PDF file only/)).toBeVisible({ timeout: 3000 })
  })

  test('a valid PDF is accepted and opens through the authenticated endpoint', async ({ page }) => {
    const title = uniqueTitle('Valid upload')
    await page.getByLabel(/Title/).fill(title)
    await page.getByLabel(/Domain/).selectOption('Security')
    await fileInput(page).setInputFiles({ name: 'rapport.pdf', mimeType: 'application/pdf', buffer: minimalPdf() })
    await page.getByRole('button', { name: 'Submit Request' }).click()

    await expect(page.getByRole('heading', { name: 'My Requests' })).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText(title)).toBeVisible()

    const popupPromise = page.waitForEvent('popup')
    await page.getByRole('button', { name: 'View Report' }).first().click()
    const popup = await popupPromise
    await expect.poll(() => popup.url()).toMatch(/^blob:/)
  })
})
