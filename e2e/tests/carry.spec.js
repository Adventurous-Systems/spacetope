import { test, expect } from '@playwright/test';

// M49 D: an option of rooms goes into volume as it is, and is arranged again only when asked. Needs the API.
test.skip(!process.env.REAL_BACKEND, 'needs the API');

test('an option opens in volume as built, is arranged again, and comes back', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('fixture-select').selectOption('clinic');
  await page.getByTestId('generate-button').click();
  await expect(page.getByTestId('option-card').first()).toBeVisible({ timeout: 60_000 });
  await page.getByTestId('open-in-volume').click();
  await expect(page.getByTestId('volume-panel')).toContainText('as built in rooms');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes');
  await expect.poll(() => page.evaluate(() => window.__volume.cells)).toBe(11);
  await expect(page.getByTestId('kept')).toHaveCount(0);
  await page.getByTestId('arrange-again').click();
  await expect(page.getByTestId('kept')).toContainText('% of the rooms', { timeout: 45_000 });
  await expect(page.getByTestId('set-verdict')).toHaveText('passes');
  await page.getByTestId('back-to-option').click();
  await expect(page.getByTestId('volume-panel')).toContainText('as built in rooms');
  await page.getByTestId('volume-fixture').selectOption('sets/overlap');
  await expect(page.getByTestId('set-row')).toHaveCount(2, { timeout: 45_000 });
  await expect(page.getByTestId('arrange-again')).toHaveCount(0);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});
