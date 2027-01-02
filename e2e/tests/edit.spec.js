import { test, expect } from '@playwright/test';

// M49 F: a wall and a corridor are dragged in the plan, the readings follow, and every drag can be taken back. Needs the API.
const plan = (page) => page.evaluate(() => window.__volumePlan());
const drag = async (page, from, by) => {
  const at = (p) => page.evaluate(([x, y]) => window.__volumeAt(x, y), p);
  const a = await at(from); const b = await at([from[0] + by[0], from[1] + by[1]]);
  await page.mouse.move(a[0], a[1]);
  await page.mouse.down();
  await page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, { steps: 4 });
  await page.mouse.move(b[0], b[1], { steps: 4 });
  await page.mouse.up();
};
const middle = (p, q) => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];

test('a wall and a corridor are dragged, and undone', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('mode-volume').click();
  await page.getByTestId('volume-fixture').selectOption('sets/overlap');
  await expect(page.getByTestId('set-verdict')).toHaveText('passes', { timeout: 45_000 });
  await page.getByTestId('edit-walls').click();
  await expect(page.getByTestId('edit-bar')).toBeVisible();
  await page.waitForFunction(() => window.__volumeAt);

  await page.getByTestId('edit-adjust').uncheck();
  const before = await plan(page);
  const area = (p, n) => p.cells.find((c) => c.name === n).area;
  const w = before.walls.filter((q) => !q.fixed && q.b && ![q.a, q.b].some((n) => n.startsWith('circulation')))
    .sort((a, b) => Math.hypot(b.p[0] - b.q[0], b.p[1] - b.q[1]) - Math.hypot(a.p[0] - a.q[0], a.p[1] - a.q[1]))[0];
  const long = Math.hypot(w.q[0] - w.p[0], w.q[1] - w.p[1]);
  await drag(page, middle(w.p, w.q), [(w.q[1] - w.p[1]) / long, (w.p[0] - w.q[0]) / long]);
  await expect(page.getByTestId('edit-undo')).toHaveText('undo (1)');
  const after = await plan(page);
  expect(area(after, w.a)).toBeGreaterThan(area(before, w.a) + 0.5 * long);
  expect(area(after, w.a) + area(after, w.b)).toBeCloseTo(area(before, w.a) + area(before, w.b), 1);
  await page.getByTestId('edit-undo').click();
  expect(area(await plan(page), w.a)).toBe(area(before, w.a));

  await page.getByTestId('edit-adjust').check();
  await page.getByTestId('style-bend').click();
  const way = before.ways[0];
  const far = ([a, b]) => Math.hypot(way.nodes[a][0] - way.nodes[b][0], way.nodes[a][1] - way.nodes[b][1]);
  const [i, j] = [...way.legs].sort((a, b) => far(b) - far(a))[0];
  const sent = page.waitForRequest((q) => q.url().endsWith('/api/volume/edit'));
  await drag(page, middle(way.nodes[i], way.nodes[j]), [0, 1.2]);
  expect((await sent).postDataJSON().edit.style).toBe('bend');        // what the bar says now, not what it said when the plan was drawn
  await expect(page.getByTestId('edit-undo')).toHaveText('undo (1)');
  await expect(page.getByTestId('set-verdict')).toHaveText((await plan(page)).ok ? 'passes' : 'fails a check');       // a room with one door's width of wall can lose it; tests/test_edit.py has edits that keep everything
  const slanted = (p) => p.walls.filter((q) => Math.abs(q.p[0] - q.q[0]) > 0.3 && Math.abs(q.p[1] - q.q[1]) > 0.1).length;
  expect(slanted(before)).toBe(0);
  expect(slanted(await plan(page))).toBeGreaterThan(1);
  await page.getByTestId('edit-walls').click();
  await expect(page.getByTestId('edit-bar')).toHaveCount(0);
  await expect(page.getByTestId('volume-error')).toHaveCount(0);
});
