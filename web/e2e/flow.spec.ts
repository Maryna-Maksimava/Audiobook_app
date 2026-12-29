// The main path through the web app, in a real browser (Chromium), against the test stack with the test
// speech worker: upload → text preview → voices → player plays and follows the text → position kept;
// a scanned PDF → failed screen → delete; sign-in as a guest and sign-out (S5). Each test starts with an
// empty browser: no session, so the app first shows the sign-in screen.
import { expect, test, type Page } from '@playwright/test'

const BOOK = process.env.E2E_BOOK ?? '../data/e2e/test.epub'
const SCAN = process.env.E2E_SCAN ?? '../data/e2e/scan.pdf'

/** Open `path`; the app sends a new browser to sign-in first and comes back after "try without signing in". */
async function asGuest(page: Page, path: string) {
  await page.goto(path)
  await expect(page).toHaveURL(/\/signin/)
  await expect(page.getByRole('heading', { name: 'Ваши книги — вслух' })).toBeVisible()
  await page.getByRole('button', { name: 'Попробовать без входа' }).click()
  await expect(page).toHaveURL(new RegExp(path.replace('/', '\\/') + '$'))
}

test('upload, choose a voice, listen, come back to the same sentence', async ({ page }) => {
  await asGuest(page, '/')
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
  await page.reload()                     // the access token was in memory: the refresh cookie brings it back
  await expect(current).toHaveText(stopped!)
  await page.goto('/')
  await expect(page.getByRole('link', { name: /Продолжить/ })).toBeVisible()
  await expect(page.getByText('Готова к прослушиванию')).toBeVisible()
})

test('a scanned PDF explains why and can be deleted', async ({ page }) => {
  await asGuest(page, '/new')
  await page.locator('input[type=file]').setInputFiles(SCAN)
  await expect(page).toHaveURL(/\/failed$/)
  await expect(page.getByRole('heading', { name: 'В PDF нет текста' })).toBeVisible()
  await page.getByRole('button', { name: 'Удалить книгу' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Удалить', exact: true }).click()
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByText('Здесь появятся ваши книги')).toBeVisible()
})

test('a guest who signs out is warned and lands on sign-in', async ({ page }) => {
  await asGuest(page, '/')
  await page.goto('/about')
  await expect(page.getByText('Гость', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Выйти' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Выйти' }).click()
  await expect(page).toHaveURL(/\/signin$/)
  await page.goto('/')                    // no session any more: back to sign-in
  await expect(page).toHaveURL(/\/signin/)
})
