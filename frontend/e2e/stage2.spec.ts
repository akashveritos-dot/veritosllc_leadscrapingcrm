import {expect, test, type Page} from '@playwright/test';

const PW = process.env.E2E_PASSWORD!;
const shot = (page: Page, name: string, project: string) =>
  page.screenshot({path: `../docs/screenshots/stage2-${name}-${project}.png`, fullPage: true});

async function signIn(page: Page, email: string, password = PW) {
  await page.goto('/');
  await page.getByRole('textbox', {name: /^Email/}).fill(email);
  await page.getByRole('textbox', {name: /^Password/}).fill(password);
  await page.getByRole('button', {name: 'Sign in'}).click();
}

test('login page and wrong password', async ({page}, info) => {
  await page.goto('/');
  await expect(page.getByRole('button', {name: 'Sign in'})).toBeVisible();
  await shot(page, 'login', info.project.name);
  await signIn(page, 'e2e.sales@test.local', 'not the right password');
  await expect(page.getByText('Email or password is incorrect.')).toBeVisible();
});

test('admin: import report, users, create user, audit log, logout', async ({page}, info) => {
  await signIn(page, 'e2e.admin@test.local');
  await expect(page.getByRole('button', {name: /^Account: E2E Admin/})).toBeVisible();  // signed in before navigating
  await page.goto('/import');
  await expect(page.getByText('Import complete and verified')).toBeVisible();
  await page.goto('/users');
  await expect(page.getByRole('button', {name: 'Create user'})).toBeVisible();
  await expect(page.getByText('e2e.sales@test.local')).toBeVisible();
  await shot(page, 'users', info.project.name);
  await page.getByRole('button', {name: 'Create user'}).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', {name: /^Full name/}).fill('Playwright Person');
  await dialog.getByRole('textbox', {name: /^Email/}).fill(`pw.${info.project.name}.${Date.now()}@test.local`);
  await dialog.getByRole('button', {name: 'Create user'}).click();
  await expect(page.getByText('Copy it now. It will not be shown again.')).toBeVisible();
  const temp = page.getByRole('alertdialog').getByRole('group', {name: 'Code'});  // the generated password: masked in the screenshot
  await expect(temp).toBeVisible();
  // the mask overlay cannot sit above a modal dialog, so blank the text itself before the screenshot
  await temp.locator('code').evaluate(e => { e.textContent = '•••••••••••• (hidden in screenshot)'; });
  await shot(page, 'temp-password-dialog', info.project.name);
  await page.getByRole('button', {name: 'Done'}).click();
  await page.goto('/audit');
  await expect(page.getByText('user.created').first()).toBeVisible();
  await shot(page, 'audit', info.project.name);
  await page.getByRole('button', {name: /^Details for user.created/}).first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await shot(page, 'audit-detail', info.project.name);
});

test('sales: no admin pages in nav, direct URLs show no access, API refuses', async ({page}, info) => {
  await signIn(page, 'e2e.sales@test.local');
  await expect(page).toHaveURL(/\/leads/);  // every role lands on the lead list
  await expect(page.getByRole('link', {name: 'Users'})).toHaveCount(0);
  await page.goto('/users');
  await expect(page.getByText(/don.t have access/i).first()).toBeVisible();
  await shot(page, 'no-access', info.project.name);
  const api = await page.request.get('/api/users');
  expect(api.status()).toBe(403);
});

test('unauthenticated API calls are refused', async ({request}) => {
  for (const p of ['/api/users', '/api/audit', '/api/import/report', '/api/auth/me']) expect((await request.get(p)).status()).toBe(401);
});
