const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const htmlPath = path.resolve(__dirname, '../../app/src/main/assets/index.html');
const activityPath = path.resolve(__dirname, '../../app/src/main/java/app/imi/terminal/MainActivity.java');

test('embedded terminal HTML has exactly one complete document and script', async () => {
  const html = fs.readFileSync(htmlPath, 'utf8');
  expect((html.match(/<script\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/script\s*>/gi) || []).length).toBe(1);
  expect((html.match(/<body\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/body\s*>/gi) || []).length).toBe(1);
  expect((html.match(/<html\b[^>]*>/gi) || []).length).toBe(1);
  expect((html.match(/<\/html\s*>/gi) || []).length).toBe(1);
});

test('WebView terminal paints real UI without JavaScript runtime errors', async ({ page }) => {
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(error.message));
  await page.route('https://**/*', route => route.abort());
  await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'domcontentloaded' });
  await expect(page.locator('.shell')).toBeVisible();
  await expect(page.locator('header.head')).toBeVisible();
  await expect(page.locator('#appUpdateButton')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'MARKET INTELLIGENCE' })).toBeVisible();
  await expect(page.locator('#overview')).toHaveClass(/active/);
  const rendered = await page.evaluate(() => {
    const root = document.querySelector('.shell');
    const header = document.querySelector('.head');
    const button = document.querySelector('#appUpdateButton');
    const rect = root && root.getBoundingClientRect();
    return {
      readyState: document.readyState,
      title: document.title,
      rootVisible: !!root && !!rect && rect.width > 0 && rect.height > 0,
      headerVisible: !!header && header.getBoundingClientRect().height > 0,
      updateVisible: !!button && button.getBoundingClientRect().width > 0,
      bodyTextLength: (document.body?.innerText || '').trim().length
    };
  });
  expect(rendered.readyState).toBe('complete');
  expect(rendered.rootVisible).toBe(true);
  expect(rendered.headerVisible).toBe(true);
  expect(rendered.updateVisible).toBe(true);
  expect(rendered.bodyTextLength).toBeGreaterThan(100);
  expect(pageErrors).toEqual([]);
  expect(await page.evaluate(() => typeof window.page)).toBe('function');
  await page.getByRole('button', { name: 'سیگنال‌ها' }).click();
  await expect(page.locator('#signals')).toHaveClass(/active/);
  expect(pageErrors).toEqual([]);
});

test('native startup readiness check parses exact boolean fields', async () => {
  const source = fs.readFileSync(activityPath, 'utf8');
  expect(source).toContain('JSONTokener');
  expect(source).toContain('rootVisible');
  expect(source).toContain('headerVisible');
  expect(source).not.toMatch(/value\.contains\("true"\)/);
});


test('local Android signal candidates cannot bypass Chief approval or enter paper trading', async () => {
  const html = fs.readFileSync(htmlPath, 'utf8');
  expect(html).toContain("const families=[['SCALP','M5'],['SWING','H1'],['MULTI_DAY','D1'],['FUTURE_TURNING_POINT','M15']]");
  expect(html).toContain("status:'PENDING_CHIEF_REVIEW',candidate_state:'PENDING_CHIEF_REVIEW',chief_decision_required:true");
  expect(html).toContain("organization_output:'PENDING_CHIEF_APPROVAL'");
  expect(html).toContain("legacy_status:row.legacy_status||row.status,status:'PENDING_CHIEF_REVIEW'");
  expect(html).toContain("const activeStatus=s.status==='ACTIVE'||s.status==='ACTIVE_RULE_BASED_SIGNAL'");
});

test('local scan status reports measured progress and never fabricates twelve completed scans', async () => {
  const html = fs.readFileSync(htmlPath, 'utf8');
  expect(html).toContain("requested_scans:jobs.length,completed_scans:completedScans,failed_scans:failedScans");
  expect(html).toContain("diagnostics.push({...saved,status:'PENDING_CHIEF_REVIEW',reason:'SETUP_CONFIRMED'})");
  expect(html).toContain("status:'NOT_FOUND',completed_scans:0,failed_scans:0,requested_scans:0");
  expect(html).not.toContain("return {status:'COMPLETED',completed_scans:12,failed_scans:0}");
});

test('Android local quote and candle adapters reject future timestamps outside tolerance', async () => {
  const html = fs.readFileSync(htmlPath, 'utf8');
  expect(html).toContain("futureTimestampValid=Number.isFinite(stampMs)&&computedAge>=-120");
  expect(html).toContain("if(age< -120)throw Error");
});

test('native API token requests require explicit exact-host approval and disable redirects', async () => {
  const source = fs.readFileSync(activityPath, 'utf8');
  expect(source).toContain('public void approveApiHost(String base, String callbackId)');
  expect(source).toContain('approved_api_host');
  expect(source).toContain('InetAddress.getAllByName(host)');
  expect(source).toContain('requirePublicDnsTarget(host)');
  expect(source).toContain('API token destination is not the user-approved IMI host');
  expect(source).toContain('path.equals("/api/chief/signal-decisions")');
  expect(source).toContain('setInstanceFollowRedirects(false)');
});
