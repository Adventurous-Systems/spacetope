import { test, expect } from '@playwright/test';

// M49 C: a brief of departments. They are laid out as wings; each has a colour, and a storey can be shown alone.
test('departments are laid out, listed and lit', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('groups/school');
  await expect(page.getByTestId('group-verdict')).toHaveText('passes', { timeout: 30_000 });
  await expect(page.getByTestId('group-row')).toHaveCount(4);
  await expect(page.getByTestId('overhang-row')).toContainText('at most');
  expect(await page.evaluate(() => window.__volume.cells)).toBeGreaterThan(40);
  await page.getByTestId('group-row').filter({ hasText: 'science' }).click();
  await page.getByTestId('storey-1').click();
  await expect(page.getByTestId('storey-1')).toHaveClass(/primary/);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});
