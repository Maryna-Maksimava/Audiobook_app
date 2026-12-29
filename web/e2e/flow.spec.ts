// The main path through the web app, in a real browser (Chromium), against the test stack with the test
// speech worker: upload → text preview → voices → player plays and follows the text → position kept;
// a scanned PDF → failed screen → delete. Each test starts with an empty browser, so a new guest.
import { expect, test } from '@playwright/test'

const BOOK = process.env.E2E_BOOK ?? '../data/e2e/test.epub'
const SCAN = process.env.E2E_SCAN ?? '../data/e2e/scan.pdf'

test('upload, choose a voice, listen, come back to the same sentence', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Здесь появятся ваши книги')).toBeVisible()

  await page.goto('/new')
  await page.locator('input[type=file]').setInputFiles(BOOK)
  await expect(page).toHaveURL(/\/books\/[0-9a-f-]+\/setup$/)
  // text preview: the three chapters with their first lines
  await expect(page.getByText('Деревня у реки')).toBeVisible()
  await expect(page.getByText('Первый снег')).toBeVisible()
  await expect(page.getByRole('radio', { name: /Райан/ })).toBeChecked()
  await page.getByRole('button', { name: 'Начать озвучивание' }).click()

  await expect(page).toHaveURL(/\/books\/[0-9a-f-]+$/)
  const current = page.locator('.s.cur')
  await expect(current).toHaveText('Деревня у реки')
  // wait until the first chapter has audio (tones), then play
  await expect(page.locator('.s.pending')).toHaveCount(0)
  await page.getByRole('button', { name: 'Слушать' }).click()
  await expect(current).not.toHaveText('Деревня у реки', { timeout: 20_000 })   // moved on by itself
  await expect(page.getByRole('slider', { name: 'Позиция в главе' })).not.toHaveAttribute('aria-valuenow', '0')

  // keys: → next sentence, space pause
  const before = await current.textContent()
  await page.keyboard.press('ArrowRight')
  await expect(current).not.toHaveText(before!)
  // the position is saved on pause: a reload opens the same sentence, the library offers to continue
  const saved = page.waitForResponse((r) => r.url().endsWith('/position') && r.request().method() === 'PUT')
  await page.keyboard.press(' ')
  await expect(page.getByRole('button', { name: 'Слушать' })).toBeVisible()
  const stopped = await current.textContent()
  expect((await saved).status()).toBe(204)
  await page.reload()
  await expect(current).toHaveText(stopped!)
  await page.goto('/')
  await expect(page.getByRole('link', { name: /Продолжить/ })).toBeVisible()
  await expect(page.getByText('Готова к прослушиванию')).toBeVisible()
})

test('a scanned PDF explains why and can be deleted', async ({ page }) => {
  await page.goto('/new')
  await page.locator('input[type=file]').setInputFiles(SCAN)
  await expect(page).toHaveURL(/\/failed$/)
  await expect(page.getByRole('heading', { name: 'В PDF нет текста' })).toBeVisible()
  await page.getByRole('button', { name: 'Удалить книгу' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Удалить', exact: true }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByText('Здесь появятся ваши книги')).toBeVisible()
})
