import {defineConfig, devices} from '@playwright/test';
import {randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';

// Browser tests run against the TEST database only (veritos_crm_test), on their own ports.
const env = Object.fromEntries(readFileSync('../.env', 'utf8').split(/\r?\n/).filter(l => l.includes('=') && !l.startsWith('#'))
  .map(l => [l.slice(0, l.indexOf('=')), l.slice(l.indexOf('=') + 1)]));
process.env.E2E_PASSWORD ??= `E2e-${randomBytes(12).toString('base64url')}`;
const api = {...process.env, DATABASE_URL: env.TEST_DATABASE_URL, ALLOWED_ORIGINS: 'http://localhost:5174', COOKIE_SECURE: 'false'};

export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  use: {baseURL: 'http://localhost:5174', trace: 'retain-on-failure'},
  projects: [
    {name: 'desktop', use: {...devices['Desktop Chrome'], viewport: {width: 1440, height: 900}}},
    {name: 'phone', use: {...devices['Pixel 7']}},
  ],
  webServer: [
    {command: 'python scripts/seed_e2e_users.py && python -m uvicorn app.main:app --port 8001', cwd: '../backend', port: 8001, env: api, reuseExistingServer: false},
    {command: 'npx vite --port 5174 --strictPort --bypass-lock', port: 5174, env: {...process.env, API_TARGET: 'http://127.0.0.1:8001', WEB_PORT: '5174'}, reuseExistingServer: false},
  ],
});
