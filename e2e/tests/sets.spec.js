import { test, expect } from '@playwright/test';

// M49 J: a brief of sets. A space can be in several; every set lists the bodies it makes and lights all its spaces.
test('sets are laid out, listed and lit', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('sets/overlap');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes', { timeout: 45_000 });
  await expect(page.getByTestId('set-row')).toHaveCount(2);
  await expect(page.getByTestId('set-row').first()).toContainText('whole · 5 spaces · 1 body');
  await expect(page.getByTestId('atom-row')).toContainText('A ∩ B: ab1, ab2');
  await page.getByTestId('set-row').first().click();
  await expect(page.getByTestId('set-row').first()).toHaveClass(/primary/);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});

test('any void brief can be read as sets, and read back', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('affinity_play');
  await expect(page.getByTestId('body-name').first()).toBeVisible({ timeout: 30_000 });
  await page.getByTestId('vkind-sets').click();
  await expect(page.getByTestId('set-row')).toHaveCount(2, { timeout: 45_000 });
  await page.getByTestId('vkind-power').click();
  await expect(page.getByTestId('body-name').first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});

// M49 E: on a site that is not square the walls can take its directions, or stay square.
test('an irregular plot with an inner corner is followed too', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('sets/plot');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes', { timeout: 60_000 });
  await expect(page.getByTestId('walls-follow')).toHaveClass(/primary/);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});

test('walls follow a splayed site, and can be made square again', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('sets/splayed');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes', { timeout: 45_000 });
  await expect(page.getByTestId('walls-follow')).toHaveClass(/primary/);
  const regular = async () => parseFloat(await page.getByTestId('vscore-regularity').innerText().then((t) => t.match(/[\d.]+$/)[0]));
  const askew = await regular();
  await page.getByTestId('walls-square').click();
  await expect(page.getByTestId('walls-square')).toHaveClass(/primary/);
  await expect.poll(regular, { timeout: 45_000 }).not.toBe(askew);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
  await page.getByTestId('volume-fixture').selectOption('sets/overlap');
  await expect(page.getByTestId('walls-follow')).toHaveCount(0);
});
