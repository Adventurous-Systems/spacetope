import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// F1-F3 of the affinity front end: SLP letters, what the generator did with each wish, the ledger of one option, and the
// grid that compares wishes across options. Mocked backend: the existing recording with reports added to options 0 and 1.
const here = path.dirname(fileURLToPath(import.meta.url));
const FIX = path.join(here, '..', 'fixtures');
const item = (o) => ({ others: [], weight: 1, met: false, value: null, target: null, unit: null, by: null, ...o });

const R0 = {
  score: 0.6, soft: { met: 1, total: 3 }, hard: { met: 1, total: 1 }, unmeasured: 1,
  items: [
    item({ kind: 'apart', a: 'kitchen', others: ['meeting'], strength: 'must', commitment: 'required', met: true, value: 0, target: 0, unit: 'm2', source: 'k' }),
    item({ kind: 'stack', a: 'wc_1', others: ['wc_0'], strength: 'should', weight: 4, commitment: 'pursued', met: false, value: 0.31, target: 0.5, unit: 'share', by: 'wc_0', source: 's' }),
    item({ kind: 'exterior', a: 'wc_0', strength: 'should', weight: 2, commitment: 'reported', met: true, value: 3, target: 1, unit: 'm', source: 'e' }),
    item({ kind: 'same_level', a: 'wc_2', others: ['wc_0'], strength: 'avoid', commitment: 'reported', met: false, source: 'l' }),
    item({ kind: 'facade', a: 'office_a', strength: 'should', commitment: 'reported', side: 'sun', met: null, source: 'office_a: facade sun' }),
  ],
};
const R1 = structuredClone(R0);
R1.items[1].met = true; R1.items[2].met = false; R1.score = 0.7;

async function open(page, reports) {
  const read = (f) => fs.readFileSync(path.join(FIX, f));
  const rec = JSON.parse(read('recording.json').toString());
  const options = structuredClone(rec.options);
  reports.forEach((r, i) => { options[i].analysis = { affinity: r }; });
  await page.route('**/api/health', (r) => r.fulfill({ json: { ok: true, generators: ['beam'], capabilities: { beam: { multi_level: true } } } }));
  await page.route('**/api/fixtures', (r) => r.fulfill({ json: rec.fixtures }));
  await page.route('**/api/fixtures/*', (r) => r.fulfill({ json: rec.brief }));
  await page.route('**/api/brief', (r) => r.fulfill({ json: { brief_id: 'mock', brief: rec.brief } }));
  await page.route('**/api/generate', (r) => r.fulfill({ json: { ...rec.job, status: 'running' } }));
  await page.route('**/api/jobs/*', (r) => r.fulfill({ json: rec.job }));
  await page.route(/\/api\/options\/[^/]+$/, (r) => r.fulfill({ json: options }));
  await page.route(/\/api\/options\/[^/]+\/\d+$/, (r) => r.fulfill({ json: rec.details[0] }));
  await page.route('**/static/**', (r) => r.fulfill({ body: read('option.glb'), contentType: 'model/gltf-binary' }));
  await page.goto('/');
  await page.getByTestId('fixture-select').selectOption('two_levels_stair');
  await page.getByTestId('generate-button').click();
  const cards = page.getByTestId('option-card');
  await expect(cards.first()).toBeVisible({ timeout: 60_000 });
  return cards;
}

test('missed wishes carry the SLP letter and what the generator did with them', async ({ page }) => {
  const cards = await open(page, [R0, R1]);
  const card = cards.nth(0);
  await expect(card.getByTestId('commitment-summary')).toHaveText('1 checked · 1 searched on · 3 measured afterwards only');
  await expect(card.getByTestId('unmeasured-names')).toHaveText('not measured: office_a facade');
  const rows = card.locator('.card__wishrow');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0).getByTestId('wish-letter')).toHaveText('E');   // should, weight 4
  await expect(rows.nth(0).getByTestId('wish-mark')).toHaveText('pursued');
  await expect(rows.nth(1).getByTestId('wish-letter')).toHaveText('X');   // avoid
  await expect(rows.nth(1).getByTestId('wish-mark')).toHaveText('reported');
  await expect(rows.nth(1).getByTestId('wish-mark')).toHaveAttribute('title', /measured after the search only/);
});

test('a report without commitments looks as before', async ({ page }) => {
  const plain = structuredClone(R0);
  plain.items.forEach((i) => delete i.commitment);
  const cards = await open(page, [plain]);
  await expect(cards.nth(0).getByTestId('commitment-summary')).toHaveCount(0);
  await expect(cards.nth(0).getByTestId('wish-mark')).toHaveCount(0);
});

test('the ledger lists every wish of the open option by space, hard first, and lights the spaces of a wish', async ({ page }) => {
  const cards = await open(page, [R0, R1]);
  const ledger = cards.nth(0).getByTestId('wish-ledger');
  await expect(cards.nth(1).getByTestId('wish-ledger')).toHaveCount(0);   // only the open option shows it
  await ledger.locator('summary').click();
  await expect(ledger.locator('summary')).toHaveText('All wishes (5)');
  const groups = ledger.getByTestId('ledger-group');
  await expect(groups).toHaveCount(5);
  await expect(groups.first().locator('.ledger__space')).toHaveText('kitchen');
  const rows = ledger.getByTestId('ledger-row');
  await expect(rows).toHaveCount(5);
  await expect(ledger.getByTestId('ledger-row').filter({ hasText: 'not measured' })).toHaveCount(1);
  await expect(ledger.getByTestId('ledger-row').filter({ hasText: 'missed' })).toHaveCount(2);
  await ledger.getByTestId('ledger-row').filter({ hasText: 'apart' }).click();
  await expect(page.locator('.space-node--hl').first()).toBeVisible();
});

test('the grid shows which wish each option traded and sorts the options by one wish', async ({ page }) => {
  const cards = await open(page, [R0, R1]);
  await expect(page.getByTestId('wish-grid')).toHaveCount(1);
  await page.getByTestId('wish-grid-toggle').click();
  // only the wishes the two options treat differently: the stack wish and the exterior wish
  const rows = page.getByTestId('wish-grid-row');
  await expect(rows).toHaveCount(2);
  await page.getByTestId('wish-grid-differ').uncheck();
  await expect(rows).toHaveCount(5);
  await page.getByTestId('wish-grid-differ').check();
  const stack = rows.filter({ hasText: 'wc_1' });
  await expect(stack.getByTestId('wish-grid-cell').nth(0)).toHaveText('✗');
  await expect(stack.getByTestId('wish-grid-cell').nth(1)).toHaveText('✓');
  await stack.getByTestId('wish-grid-sort').click();
  await expect(cards.first().locator('.card__head span').first()).toContainText('#1');   // option 1 meets it, so it leads
  await page.getByTestId('wish-sort-clear').click();
  await expect(cards.first().locator('.card__head span').first()).toContainText('#0');
});

test('one option with a report shows no grid', async ({ page }) => {
  await open(page, [R0]);
  await expect(page.getByTestId('wish-grid')).toHaveCount(0);
});
