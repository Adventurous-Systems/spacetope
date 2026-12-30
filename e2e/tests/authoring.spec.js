import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// F4: wishes written by sentence in the brief editor. Mocked by default; REAL_BACKEND=1 runs the authoring flow against the
// real API. What the editor sends is pinned in fixtures/f4/sent.json, which tests/gates/test_f4.py compares with YAML.
const here = path.dirname(fileURLToPath(import.meta.url));
const FIX = path.join(here, '..', 'fixtures');
const REAL = !!process.env.REAL_BACKEND;
const readJson = (f) => JSON.parse(fs.readFileSync(path.join(FIX, f)).toString());
const SHOTS = 'test-results';

/** Mocked API that serves `brief` for any fixture and answers each posted brief with `check(brief)`. Returns the posts. */
async function mockBackend(page, brief, check = () => null) {
  const rec = readJson('recording.json');
  const posts = [];
  await page.route('**/api/health', (r) => r.fulfill({ json: { ok: true, generators: ['beam'], capabilities: { beam: { multi_level: true } } } }));
  await page.route('**/api/fixtures', (r) => r.fulfill({ json: rec.fixtures }));
  await page.route('**/api/fixtures/*', (r) => r.fulfill({ json: brief }));
  await page.route('**/api/brief', (r) => {
    const body = JSON.parse(r.request().postData());
    posts.push(body);
    const problems = check(body);
    return problems?.some((p) => p.severity === 'error')
      ? r.fulfill({ status: 422, json: { detail: { message: 'invalid brief', problems } } })
      : r.fulfill({ json: { brief_id: 'mock', brief: rec.brief, warnings: problems || [] } });
  });
  await page.route('**/api/generate', (r) => r.fulfill({ json: { ...rec.job, status: 'running' } }));
  await page.route('**/api/jobs/*', (r) => r.fulfill({ json: rec.job }));
  await page.route(/\/api\/options\/[^/]+$/, (r) => r.fulfill({ json: rec.options }));
  await page.route(/\/api\/options\/[^/]+\/\d+$/, (r) => r.fulfill({ json: rec.details[0] }));
  await page.route('**/static/**', (r) => r.fulfill({ body: fs.readFileSync(path.join(FIX, 'option.glb')), contentType: 'model/gltf-binary' }));
  return posts;
}

async function load(page, name) {
  await page.goto('/');
  await page.getByTestId('fixture-select').selectOption(name);
  await expect(page.getByTestId('space-row').first()).toBeVisible();
}
const openWishes = (page) => page.getByTestId('wishes').locator('> summary').click();
const sentences = (page) => page.getByTestId('wish-sentence');
const check = (page) => page.getByTestId('wish-check');
const CHECKED = /can read every wish/;

/** Fills the row builder: field test id -> value, in order, then adds the wish. */
async function addWish(page, fields, preview) {
  await page.getByTestId('add-wish').click();
  for (const [id, value] of fields) {
    const el = page.getByTestId(`wish-${id}`);
    if (id === 'param') await el.fill(value); else await el.selectOption(value);
  }
  await expect(page.getByTestId('wish-preview')).toHaveText(preview);
  await page.getByTestId('wish-save').click();
  await expect(page.getByTestId('wish-form')).toHaveCount(0);
}

async function authorAll(page) {
  await openWishes(page);
  await page.getByTestId('tags').locator('summary').click();
  for (const [space, tags] of [['office_a', 'quiet'], ['office_b', 'quiet'], ['meeting', 'noisy'], ['kitchen', 'noisy']]) {
    await page.getByTestId('tags').getByLabel(space, { exact: true }).fill(tags);
  }
  await expect(page.getByTestId('tags').locator('summary')).toHaveText('Tags on spaces: noisy (2), quiet (2)');
  await page.getByTestId('site-north').fill('30');
  await page.getByTestId('site-hemisphere').selectOption('S');
  await addWish(page, [['a', 'office_a'], ['strength', 'E'], ['kind', 'facade'], ['side', 'sun']], 'office_a should face the sun side (north)');
  await addWish(page, [['a', 'office_b'], ['strength', 'I'], ['kind', 'near'], ['other', 'kitchen'], ['param', '3']], 'office_b should be within 3 doors of kitchen');
  await addWish(page, [['a', 'wc'], ['strength', 'A'], ['kind', 'apart'], ['other', 'meeting']], 'wc must stay apart from meeting');
  await addWish(page, [['a', 'storage'], ['strength', 'A'], ['kind', 'touch'], ['other', 'wc']], 'storage must share a wall with wc');
  await addWish(page, [['a', 'storage'], ['strength', 'X'], ['kind', 'touch'], ['other', 'kitchen']], 'storage should not share a wall with kitchen');
  await addWish(page, [['about', 'group'], ['tag', 'quiet'], ['rule', 'apart:2'], ['tag2', 'noisy']], 'every quiet space should stay apart from every noisy space');
}

test('wishes written in the editor are sent as the brief the YAML says, and generate', async ({ page, request }) => {
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  if (!REAL) await mockBackend(page, readJson('f4/eight_rooms_corridor.json'));
  await load(page, REAL ? 'eight_rooms_corridor' : 'two_levels_stair');   // mocked, any listed name serves the brief above
  await authorAll(page);
  await expect(sentences(page)).toHaveCount(6);
  await expect(check(page)).toHaveText(CHECKED, { timeout: 15_000 });
  await expect(page.getByTestId('wish-problem')).toHaveCount(0);

  const post = page.waitForRequest((r) => r.url().endsWith('/api/brief') && r.method() === 'POST');
  const started = page.waitForResponse((r) => r.url().endsWith('/api/generate'));
  await page.getByTestId('generate-button').click();
  const sent = JSON.parse((await post).postData());
  if (process.env.RECORD) fs.writeFileSync(path.join(FIX, 'f4/sent.json'), `${JSON.stringify(sent, null, 1)}\n`);
  expect(sent).toEqual(readJson('f4/sent.json'));
  await expect(page.getByTestId('option-card').first()).toBeVisible({ timeout: 60_000 });

  if (REAL) {
    // the cards read the wishes back in the words of the editor
    const written = (await sentences(page).allTextContents());
    await page.getByTestId('wish-ledger').first().locator('summary').click();
    const said = await page.getByTestId('ledger-row').allTextContents();
    for (const s of written.filter((x) => !x.startsWith('every '))) {
      const own = s.slice(s.indexOf(' ') + 1);
      expect(said.some((t) => t.includes(own)), own).toBe(true);
    }
    // and the same brief posted without the editor gives the same options
    const jobId = (await (await started).json()).job_id;
    const shape = (opts) => opts.map((o) => [o.ok, o.placement, o.scores]);
    const api = async (p, data) => (await (data ? request.post(p, { data }) : request.get(p))).json();
    const again = await api('/api/brief', readJson('f4/sent.json'));
    const job = await api('/api/generate', { brief_id: again.brief_id, generator: 'beam', seed: 0, wait: true });
    expect(shape(await api(`/api/options/${jobId}`))).toEqual(shape(await api(`/api/options/${job.job_id}`)));
  }
  expect(errors).toEqual([]);
});

test('a brief with wishes loads as sentences and goes back unchanged', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  const brief = readJson('f4/affinity_play.json');
  const posts = await mockBackend(page, brief);
  await load(page, 'two_levels_stair');
  await expect(sentences(page)).toHaveCount(9);
  await expect(sentences(page).nth(0)).toHaveText('office_a should face the sun side (north)');
  await expect(page.getByTestId('wish-row').nth(0)).toContainText('especially important (should), weight 3');
  await expect(sentences(page).nth(2)).toHaveText('office_c should have a wall facing north');
  await expect(sentences(page).nth(6)).toHaveText('every quiet space should stay apart from every noisy space');
  await expect(sentences(page).nth(8)).toHaveText('kitchen should not share a wall with storage');
  await expect(check(page)).toHaveText(CHECKED);
  expect(posts.at(-1)).toEqual(brief);
  // opening a wish and saving it as it is, unusual weight included, changes nothing
  await page.getByTestId('wish-edit').nth(0).click();
  await page.getByTestId('wish-save').click();
  await expect.poll(() => posts.length).toBe(2);
  expect(posts.at(-1)).toEqual(brief);
});

test('what the editor cannot show is named, kept and sent back as written', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  const brief = readJson('f4/eight_rooms_corridor.json');
  const later = { near: 'kitchen', strength: 'should', by_night: true };
  brief.spaces[1].affinities = [later];
  brief.affinities = [{ tag: 'wet', rule: 'braid' }, 'plain text'];
  brief.site = { north: 10, boundary: [[0, 0], [9, 0], [9, 9]] };
  const posts = await mockBackend(page, brief);
  await load(page, 'two_levels_stair');
  await expect(page.getByTestId('wish-kept')).toHaveCount(3);
  await expect(page.getByTestId('wish-kept').first()).toContainText('by_night');
  await expect(page.getByTestId('site-kept')).toContainText('boundary');
  await expect(page.getByTestId('wish-legacy')).toContainText('office_a, office_b, office_c, office_d should have an outside wall');
  await addWish(page, [['a', 'office_a'], ['kind', 'ground']], 'office_a should be on the ground level');
  await page.getByTestId('site-north').fill('20');
  await expect(check(page)).toHaveText(CHECKED);
  const sent = posts.at(-1);
  expect(sent.spaces[1].affinities).toEqual([later, { ground: true, strength: 'should' }]);
  expect(sent.affinities).toEqual(brief.affinities);
  expect(sent.site).toEqual({ ...brief.site, north: 20 });
});

test('the engine\'s message stands beside the wish it is about', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  const message = 'office_b: near kitchen: depth must be a whole number of doors, 1 or more, got 0';
  const posts = await mockBackend(page, readJson('f4/eight_rooms_corridor.json'), (b) => (
    b.spaces[2].affinities?.[0]?.depth === 0 ? [{ code: 'affinity_entry', message, severity: 'error', where: [{ space: 2, index: 0 }] }] : null));
  await load(page, 'two_levels_stair');
  await openWishes(page);
  await addWish(page, [['a', 'office_a'], ['kind', 'exterior']], 'office_a should have an outside wall');
  await addWish(page, [['a', 'office_b'], ['other', 'kitchen'], ['param', '0']], 'office_b should be within 0 doors of kitchen');
  const rows = page.getByTestId('wish-row');
  await expect(rows.nth(1).getByTestId('wish-problem')).toHaveText(message);
  await expect(rows.nth(0).getByTestId('wish-problem')).toHaveCount(0);
  await expect(page.getByTestId('brief-problem')).toHaveCount(0);   // said once, beside the wish
  await expect(page.getByTestId('wish-errors')).toContainText('1 problem under Wishes and site');
  // putting it right clears the message without generating
  await rows.nth(1).getByTestId('wish-edit').click();
  await page.getByTestId('wish-param').fill('1');
  await expect(page.getByTestId('wish-preview')).toHaveText('office_b should be within 1 door of kitchen');
  await page.getByTestId('wish-save').click();
  await expect(check(page)).toHaveText(CHECKED);
  await expect(page.getByTestId('wish-problem')).toHaveCount(0);
  expect(posts.at(-1).spaces[2].affinities).toEqual([{ near: 'kitchen', strength: 'should', depth: 1 }]);
});

test('real API: every fixture with wishes reads as sentences, goes back unchanged, and a bad wish is answered in place', async ({ page, request }) => {
  test.skip(!REAL, 'needs the real API');
  for (const name of ['small_hospital', 'school_three_levels', 'apartments_four_levels', 'eight_rooms_hard']) {
    const served = await (await request.get(`/api/fixtures/${name}`)).json();
    const post = page.waitForRequest((r) => r.url().endsWith('/api/brief') && r.method() === 'POST');
    await load(page, name);
    expect(JSON.parse((await post).postData()), name).toEqual(served);
    await expect(check(page)).toHaveText(CHECKED, { timeout: 15_000 });
    await expect(page.getByTestId('wish-kept')).toHaveCount(0);
    expect(await sentences(page).count(), name).toBe((served.affinities || []).length + served.spaces.flatMap((s) => s.affinities || []).length);
  }
  // eight_rooms_hard is open: office_a near kitchen within 0 doors
  await addWish(page, [['a', 'office_a'], ['other', 'kitchen'], ['param', '0']], 'office_a should be within 0 doors of kitchen');
  await expect(page.getByTestId('wish-row').first().getByTestId('wish-problem')).toContainText('depth must be a whole number of doors, 1 or more, got 0', { timeout: 15_000 });
});

test('a brief without wishes stays closed, is not checked while it is edited, and is sent as it was', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  const brief = readJson('f4/eight_rooms_corridor.json');
  const posts = await mockBackend(page, brief);
  await load(page, 'two_levels_stair');
  await expect(page.getByTestId('wishes')).not.toHaveAttribute('open', '');
  await expect(page.getByTestId('add-wish')).toBeHidden();
  // a wish, a tag and a site that are taken out again leave no trace
  await openWishes(page);
  await addWish(page, [['a', 'wc'], ['other', 'kitchen']], 'wc should be within 2 doors of kitchen');
  await page.getByTestId('wish-remove').click();
  await page.getByTestId('tags').locator('summary').click();
  await page.getByTestId('tag-input').first().fill('wet, ');
  await page.getByTestId('tag-input').first().fill('');
  await page.getByTestId('site-north').fill('5');
  await page.getByTestId('site-north').fill('');
  await page.waitForTimeout(800);   // longer than the check delay
  expect(posts).toEqual([]);
  await page.getByTestId('generate-button').click();
  await expect(page.getByTestId('option-card').first()).toBeVisible();
  expect(posts).toEqual([brief]);
});

test('U takes a wish out, a removed space takes its wishes along, and the letters lead', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  const posts = await mockBackend(page, readJson('f4/affinity_play.json'));
  await load(page, 'two_levels_stair');
  await page.getByTestId('wish-edit').nth(0).click();
  await expect(page.getByTestId('wish-strength').locator('option')).toHaveText([
    'A · absolutely necessary (must)', 'E · especially important (should)', 'I · important (should)', 'O · ordinary (should)',
    'U · unimportant (no wish)', 'X · undesirable (should not)', 'XX · prohibited (must not)']);
  await expect(page.getByTestId('wish-side').locator('option').last()).toHaveText('the sun side (orientation only)');
  await expect(page.getByTestId('wish-kind').locator('option').first()).toHaveText('be near (in doors)');
  await page.getByTestId('wish-strength').selectOption('U');
  await page.getByTestId('wish-save').click();
  await expect(sentences(page)).toHaveCount(8);
  await page.getByTestId('space-row').nth(8).getByTitle('remove').click();   // storage
  await expect(sentences(page)).toHaveCount(6);
  await expect.poll(() => posts.at(-1)?.affinities?.length).toBe(3);
  expect('affinities' in posts.at(-1).spaces[1]).toBe(false);
});

test('a wish can be written with the keyboard alone', async ({ page }) => {
  test.skip(REAL, 'mocked only');
  await mockBackend(page, readJson('f4/eight_rooms_corridor.json'));
  await load(page, 'two_levels_stair');
  await page.getByTestId('wishes').locator('> summary').focus();
  await page.keyboard.press('Enter');
  await page.getByTestId('add-wish').focus();
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('wish-about')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByTestId('wish-a')).toBeFocused();
  expect(await page.getByTestId('wish-a').evaluate((e) => getComputedStyle(e).outlineStyle)).toBe('solid');
  await page.keyboard.type('wc');
  await page.getByTestId('wish-save').focus();
  await page.keyboard.press('Enter');
  await expect(sentences(page)).toHaveText(['wc should be within 2 doors of office_a']);
  await expect(page.getByTestId('add-wish')).toBeFocused();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('wish-form')).toHaveCount(0);
  await expect(page.getByTestId('add-wish')).toBeFocused();
});

for (const [size, width, height] of [['wide', 1400, 1000], ['narrow', 820, 1000]]) {
  test(`the wishes fit the brief panel (${size})`, async ({ page }) => {
    test.skip(REAL, 'mocked only');
    await page.setViewportSize({ width, height });
    await mockBackend(page, readJson('f4/affinity_play.json'));
    await load(page, 'two_levels_stair');
    await page.getByTestId('tags').locator('summary').click();
    await page.getByTestId('wish-edit').nth(3).click();
    await page.getByTestId('wishes').evaluate((e) => e.scrollIntoView());
    await page.screenshot({ path: `${SHOTS}/f4-${size}-edit.png` });
    await page.getByTestId('tags').locator('summary').click();
    await page.getByTestId('wish-cancel').click();
    await page.getByTestId('add-wish').click();
    await page.getByTestId('wish-about').selectOption('group');
    await page.getByTestId('site-control').evaluate((e) => e.scrollIntoView({ block: 'end' }));
    await page.screenshot({ path: `${SHOTS}/f4-${size}-new.png` });
    const over = await page.locator('.app__left').evaluate((e) => {
      const right = e.getBoundingClientRect().right;
      return [...e.querySelectorAll('.wishes *')].filter((x) => x.getBoundingClientRect().right > right).length;
    });
    expect(over).toBe(0);
  });
}
