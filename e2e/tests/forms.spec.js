import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// M50 C: the generator `forms` on the canvas. Its options differ in their circulation, and each has corridor pieces, and so contacts, of its own.
const here = path.dirname(fileURLToPath(import.meta.url));
const FIX = path.join(here, '..', 'fixtures');

test('options with different forms of circulation', async ({ page }) => {
  const rec = JSON.parse(fs.readFileSync(path.join(FIX, 'recording.json')).toString());
  const met = ([a, , b]) => [a, b];
  const options = rec.options.slice(0, 3).map((o, i) => ({
    ...o,
    analysis: { forms: { 0: ['L', 'T', 'tree'][i], 1: i === 2 ? 'L' : ['L', 'T'][i] }, coherence: { share: 0.1 + i / 20, cost: 1 } },
    // the recorded brief asks for contacts to corridor_0; these options say themselves what they were asked for
    contacts: i === 1 ? [['corridor_0_2', 'kitchen']] : [met(o.signature[0])],
  }));
  let asked = null;
  await page.route('**/api/health', (r) => r.fulfill({ json: { ok: true, generators: ['beam', 'forms'],
    capabilities: { beam: { multi_level: true }, forms: { multi_level: true } } } }));
  await page.route('**/api/fixtures', (r) => r.fulfill({ json: rec.fixtures }));
  await page.route('**/api/fixtures/*', (r) => r.fulfill({ json: rec.brief }));
  await page.route('**/api/brief', (r) => r.fulfill({ json: { brief_id: 'mock', brief: rec.brief } }));
  await page.route('**/api/generate', (r) => { asked = r.request().postDataJSON(); return r.fulfill({ json: { ...rec.job, status: 'running' } }); });
  await page.route('**/api/jobs/*', (r) => r.fulfill({ json: rec.job }));
  await page.route(/\/api\/options\/[^/]+$/, (r) => r.fulfill({ json: options }));
  await page.route(/\/api\/options\/[^/]+\/\d+$/, (r) => r.fulfill({ json: rec.details[0] }));
  await page.route('**/static/**', (r) => r.fulfill({ body: fs.readFileSync(path.join(FIX, 'option.glb')), contentType: 'model/gltf-binary' }));

  await page.goto('/');
  await page.getByTestId('fixture-select').selectOption('two_levels_stair');
  await page.getByTestId('generator-select').selectOption('forms');
  await page.getByTestId('generate-button').click();
  await expect(page.getByTestId('option-card')).toHaveCount(3);
  expect(asked.generator).toBe('forms');
  await expect(page.getByTestId('option-form')).toHaveText(['circulation: L · 10 % of the floor', 'circulation: T · 15 % of the floor', 'circulation: tree, L · 20 % of the floor']);
  const cards = page.getByTestId('option-card');
  await expect(cards.nth(0)).not.toContainText('corridor_0_2');
  await expect(cards.nth(1)).toContainText('corridor_0_2');       // the contact that this option alone was asked for, and lacks
});
