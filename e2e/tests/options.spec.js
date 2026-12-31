import { test, expect } from '@playwright/test';

// needs the API on 8100
test('one brief gives several buildings, and a form can be asked for', async ({ page }) => {
  test.setTimeout(90000);
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('sets/overlap');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes', { timeout: 30000 });
  await page.getByTestId('find-options').click();
  await expect(page.getByTestId('option-2')).toBeVisible({ timeout: 45000 });
  const before = await page.getByTestId('option-0').textContent();
  await page.getByTestId('option-1').click();
  expect(await page.getByTestId('option-1').textContent()).not.toBe(before);
  await expect(page.getByTestId('option-1')).toHaveClass(/primary/);
  await page.screenshot({ path: 'test-results/options.png' });
  const sent = page.waitForRequest((q) => q.url().endsWith('/api/volume/solve'));
  await page.getByTestId('form').selectOption('T');
  expect((await sent).postDataJSON().brief.circulation.form).toBe('T');
});
