const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const htmlPath = path.resolve(__dirname, '../../app/src/main/assets/index.html');
const activityPath = path.resolve(__dirname, '../../app/src/main/java/app/imi/terminal/MainActivity.java');

test('embedded terminal is one complete HTML document with valid inline JavaScript', async () => {
  const html = fs.readFileSync(htmlPath, 'utf8');
  expect((html.match(/<html\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/html\s*>/gi) || []).length).toBe(1);
  expect((html.match(/<body\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/body\s*>/gi) || []).length).toBe(1);
  expect((html.match(/<script\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/script\s*>/gi) || []).length).toBe(1);
});

test('terminal paints and all navigation pages open from their actual buttons', async ({ page }) => {
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.message));
  await page.route('https://**/*', route => route.abort());
  await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'load' });
  await expect(page.locator('.shell')).toBeVisible();
  await expect(page.locator('header.head')).toBeVisible();
  await expect(page.locator('#appUpdateButton')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'MARKET INTELLIGENCE' })).toBeVisible();

  const navButtons = page.locator('.nav button[data-page]');
  const count = await navButtons.count();
  expect(count).toBeGreaterThanOrEqual(15);
  for (let i = 0; i < count; i++) {
    const button = navButtons.nth(i);
    const id = await button.getAttribute('data-page');
    expect(id).toBeTruthy();
    await button.click();
    const target = page.locator('#' + id);
    await expect(target, 'navigation target: ' + id).toHaveClass(/active/);
    await expect(target).toBeVisible();
    await expect(button).toHaveClass(/active/);
    const visiblePages = await page.locator('.page:visible').count();
    expect(visiblePages, 'only one page visible after ' + id).toBe(1);
  }
  await page.locator('.nav button[data-page="overview"]').click();
  await expect(page.locator('#overview')).toHaveClass(/active/);
  expect(pageErrors).toEqual([]);
});

test('mobile and desktop layouts remain inside the viewport', async ({ page }) => {
  await page.route('https://**/*', route => route.abort());
  for (const viewport of [{ width: 360, height: 800 }, { width: 390, height: 844 }, { width: 1440, height: 960 }]) {
    await page.setViewportSize(viewport);
    await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'load' });
    const dimensions = await page.evaluate(() => ({
      viewport: window.innerWidth,
      document: document.documentElement.scrollWidth,
      shell: document.querySelector('.shell')?.getBoundingClientRect().width || 0
    }));
    expect(dimensions.document, 'horizontal overflow at ' + viewport.width).toBeLessThanOrEqual(viewport.width + 1);
    expect(dimensions.shell).toBeGreaterThan(0);
  }
});

test('native WebView readiness and API bridge retain strict security checks', async () => {
  const source = fs.readFileSync(activityPath, 'utf8');
  expect(source).toContain('JSONTokener');
  expect(source).toContain('rootVisible');
  expect(source).toContain('headerVisible');
  expect(source).toContain('setInstanceFollowRedirects(false)');
  expect(source).toContain('approved_api_host');
  expect(source).toContain('API token destination is not the user-approved IMI host');
  expect(source).toContain('path.equals("/api/research/organization/chief/inbox")');
  expect(source).toContain('path.equals("/api/paper-trading/positions/open")');
  expect(source).not.toMatch(/value\.contains\("true"\)/);
});


test('Chief inbox exposes the report link for a pending Qwen system audit', async ({ page }) => {
  await page.route('https://**/*', route => route.abort());
  await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'load' });
  await page.locator('.nav button[data-page="organization"]').click();
  const reportRef = 'https://github.com/yahea365/forex-signal-app/blob/test/IMI_QWEN_AUDIT.md';
  await page.evaluate(async (ref) => {
    window.api = async () => ({
      items: [{
        event_type: 'AI_SYSTEM_AUDIT_REPORT',
        event_id: 'IMI-AI-AUDIT-TEST',
        recorded_at: '2026-12-28T13:00:00Z',
        family: 'AI',
        priority: 'HIGH',
        summary: {
          source: 'QWEN_OLLAMA',
          review_status: 'PENDING_CHIEF_REVIEW',
          audit_summary: 'Read-only audit completed; Chief review is required.',
          report_ref: ref,
          signal_emission: 'DISABLED',
          trading: 'DISABLED'
        }
      }]
    });
    await window.loadChiefInbox(undefined, window.api);
  }, reportRef);
  const link = page.getByRole('link', { name: 'باز کردن گزارش ممیزی AI' });
  await expect(link).toBeVisible();
  await expect(link).toHaveAttribute('href', reportRef);
  await expect(link).toHaveAttribute('target', '_blank');
  await expect(page.locator('#orgChiefInbox')).toContainText('PENDING_CHIEF_REVIEW');
});
