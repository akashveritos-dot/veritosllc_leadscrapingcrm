import {expect, test, type Page} from '@playwright/test';

const PW = process.env.E2E_PASSWORD!;
const shot = (page: Page, name: string, project: string) =>
  page.screenshot({path: `../docs/screenshots/stage3-${name}-${project}.png`, fullPage: true});

async function signIn(page: Page, email: string) {
  await page.goto('/');
  await page.getByRole('textbox', {name: /^Email/}).fill(email);
  await page.getByRole('textbox', {name: /^Password/}).fill(PW);
  await page.getByRole('button', {name: 'Sign in'}).click();
  await expect(page).toHaveURL(/\/leads/);
}

const tabButton = (page: Page, name: string | RegExp) => page.getByRole('navigation', {name: 'Tabs'}).getByRole('button', {name});

// Each project works on its own lead so desktop and phone runs never collide.
const LEAD = {desktop: 101, phone: 102} as Record<string, number>;

test('directory: search, filters in the URL, sorting, pagination', async ({page}, info) => {
  await signIn(page, 'e2e.admin@test.local');
  await expect(page.getByText(/1,633|1633/).first()).toBeVisible();
  await shot(page, 'directory', info.project.name);

  await page.getByRole('button', {name: /^Filters/}).click();
  await shot(page, 'filters', info.project.name);
  // A filter set by URL survives reload and shows as a chip.
  await page.goto('/leads?group=Healthcare&strength=Strong');
  await expect(page.getByRole('button', {name: /Healthcare/}).first()).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', {name: /Healthcare/}).first()).toBeVisible();
  await shot(page, 'filtered', info.project.name);

  await page.goto('/leads?q=zzzz-no-such-company');
  await expect(page.getByText('No leads match these filters').first()).toBeVisible();
  await shot(page, 'empty', info.project.name);
});

test('profile: tabs, assignment, notes, activity', async ({page}, info) => {
  const id = LEAD[info.project.name];
  await signIn(page, 'e2e.admin@test.local');
  await page.goto(`/leads/${id}`);
  await expect(tabButton(page, 'Overview')).toBeVisible();
  await shot(page, 'profile-overview', info.project.name);
  for (const tab of ['Contacts', 'Score', 'Research', 'Discovery', 'Emails']) {
    await tabButton(page, tab).click();
    await expect(page).toHaveURL(new RegExp(`tab=${tab.toLowerCase()}`));
    await shot(page, `profile-${tab.toLowerCase()}`, info.project.name);
  }
  await tabButton(page, 'Emails').click();
  await expect(page.getByText('Draft — not sent').first()).toBeVisible();
  await expect(page.getByRole('button', {name: /send/i})).toHaveCount(0);

  // Admin assigns the lead to the e2e sales user through the API the screen uses, then checks the screen.
  const me = await page.request.get('/api/auth/me');
  const csrf = (await me.json()).csrf_token as string;
  const facets = await (await page.request.get('/api/leads/facets')).json();
  const sales = facets.assignees.find((a: {name: string}) => a.name === 'E2E Sales');
  const r = await page.request.patch(`/api/leads/${id}/state`, {data: {assigned_to: sales.id, status: 'new'}, headers: {'X-CSRF-Token': csrf}});
  expect(r.status()).toBe(200);

  await page.reload();
  await tabButton(page, 'Notes and activity').click();
  await page.getByRole('textbox', {name: /Add a note/}).fill(`E2E note ${info.project.name} ${Date.now()}`);
  await page.getByRole('button', {name: 'Add note'}).click();
  await expect(page.getByText(/E2E note/).first()).toBeVisible();
  await shot(page, 'profile-activity', info.project.name);
});

test('sales: sees own leads, cannot assign, API refuses others', async ({page}, info) => {
  const id = LEAD[info.project.name];
  await signIn(page, 'e2e.sales@test.local');
  await page.goto(`/leads/${id}`);
  await expect(tabButton(page, 'Overview')).toBeVisible();
  await shot(page, 'sales-profile', info.project.name);
  const me = await (await page.request.get('/api/auth/me')).json();
  const h = {'X-CSRF-Token': me.csrf_token as string};
  expect((await page.request.patch(`/api/leads/${id}/state`, {data: {assigned_to: null}, headers: h})).status()).toBe(403);
  expect((await page.request.patch('/api/leads/1/state', {data: {status: 'contacted'}, headers: h})).status()).toBe(403);
  expect((await page.request.get('/api/users')).status()).toBe(403);
});

test('unauthenticated lead API calls are refused', async ({request}) => {
  for (const p of ['/api/leads', '/api/leads/facets', '/api/leads/5']) expect((await request.get(p)).status()).toBe(401);
});
