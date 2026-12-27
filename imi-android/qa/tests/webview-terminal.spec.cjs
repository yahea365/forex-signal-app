const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

const htmlPath = path.resolve(__dirname, '../../app/src/main/assets/index.html');
const activityPath = path.resolve(__dirname, '../../app/src/main/java/app/imi/terminal/MainActivity.java');

async function renderSignalFixture(page, fixture, options = {}) {
  await page.evaluate(({ fixture, options }) => {
    let host = document.querySelector('#imi-qa-card-host');
    if (!host) {
      host = document.createElement('div');
      host.id = 'imi-qa-card-host';
      host.className = 'signals';
      host.style.maxWidth = '1540px';
      host.style.margin = '18px auto';
      const firstPage = document.querySelector('.page');
      if (firstPage?.parentNode) firstPage.parentNode.insertBefore(host, firstPage);
      else document.querySelector('.shell').appendChild(host);
    }
    host.innerHTML = window.renderSignalCard(fixture, options);
  }, { fixture, options });
}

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
  expect(html).not.toContain("PAPER_ACCOUNT_KEY");
  expect(html).toContain("/api/paper-trading/account");
  expect(html).toContain("/api/paper-trading/positions/open");
  expect(html).toContain("SERVER PAPER LEDGER");
  expect(html).not.toContain("generateLocalSignals");
  expect(html).not.toContain("signal_emission:'DISABLED'");
  expect(html).toContain("هیچ داده محلی یا شبیه‌سازی‌شده");
  expect(html).toContain("paper_trading_eligible===true");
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


test('IMI premium signal card enforces Chief gate and derives directional R multiples', async ({ page }) => {
  await page.route('https://**/*', route => route.abort());
  await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'domcontentloaded' });
  const pendingBuy = {
    signal_id: 'ui-fixture-buy',
    symbol: 'USDJPY',
    direction: 'BUY',
    family: 'MULTI_DAY',
    timeframe: 'D1',
    status: 'PENDING_CHIEF_REVIEW',
    candidate_state: 'PENDING_CHIEF_REVIEW',
    entry: 161.482,
    stop_loss: 161.212,
    take_profits: [161.753, 162.024, 162.294],
    created_at: '2026-12-18T01:00:37Z',
    market_timestamp: '2026-12-18T00:00:00Z',
    source: 'BiQuote',
    snapshot_id: 'snapshot-ui-fixture',
    snapshot_sha256: 'fixture-checksum',
    chief_decision_status: 'PENDING',
    paper_trading_eligible: true
  };

  await renderSignalFixture(page, pendingBuy, { showReview: true });

  await expect(page.locator('.signal-card__state')).toHaveText('RESEARCH ONLY');
  await expect(page.locator('.signal-card__gate-copy')).toContainText('PENDING CHIEF REVIEW');
  await expect(page.locator('.signal-card__r')).toHaveText(['1.00R', '2.01R', '3.01R']);
  await expect(page.getByText('Paper Trading قفل است', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: /ثبت در Paper Trading/ })).toHaveCount(0);

  const pendingSell = {
    ...pendingBuy,
    direction: 'SELL',
    entry: 1.1000,
    stop_loss: 1.1020,
    take_profits: [1.0980, 1.0960, 1.0940]
  };
  await renderSignalFixture(page, pendingSell);
  await expect(page.locator('.signal-card__r')).toHaveText(['1.00R', '2.00R', '3.00R']);
  await expect(page.locator('.signal-card__price.entry .signal-card__price-value')).toHaveText('1.100');

  const approved = {
    ...pendingBuy,
    chief_decision_status: 'APPROVE',
    chief_decision_id: 'chief-decision-fixture',
    chief_approval_id: 'chief-approval-fixture',
    paper_trading_eligible: true
  };
  await renderSignalFixture(page, approved, { showReview: true });
  await expect(page.locator('.signal-card__state')).toHaveText('APPROVED');
  await expect(page.locator('.signal-card__gate')).toHaveClass(/approved/);
  await expect(page.getByRole('button', { name: /ثبت در Paper Trading/ })).toBeVisible();

  const unverifiedApproval = { ...approved, chief_approval_id: '' };
  await renderSignalFixture(page, unverifiedApproval, { showReview: true });
  await expect(page.locator('.signal-card__gate-copy')).toContainText('APPROVAL UNVERIFIED');
  await expect(page.getByRole('button', { name: /ثبت در Paper Trading/ })).toHaveCount(0);
});

test('IMI signal card and five-item bottom navigation fit mobile and desktop viewports', async ({ page }) => {
  await page.route('https://**/*', route => route.abort());
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('http://127.0.0.1:4173/index.html', { waitUntil: 'domcontentloaded' });
  const fixture = {
    signal_id: 'ui-fixture-mobile',
    symbol: 'EURUSD',
    direction: 'BUY',
    family: 'SWING',
    timeframe: 'H1',
    status: 'PENDING_CHIEF_REVIEW',
    candidate_state: 'PENDING_CHIEF_REVIEW',
    entry: 1.1000,
    stop_loss: 1.0980,
    take_profits: [1.1020, 1.1040, 1.1060],
    created_at: '2026-12-18T01:00:37Z',
    source: 'BiQuote',
    snapshot_id: 'mobile-fixture',
    chief_decision_status: 'PENDING'
  };
  await renderSignalFixture(page, fixture, { showReview: true });
  await expect(page.locator('#imi-qa-card-host .signal-card__price.entry .signal-card__price-value')).toHaveText('1.10000');
  await expect(page.locator('#imi-qa-card-host .signal-card__price.target .signal-card__price-value')).toHaveText(['1.10200', '1.10400', '1.10600']);

  await expect(page.locator('.imi-bottom-nav')).toBeVisible();
  await expect(page.locator('.imi-bottom-nav button')).toHaveCount(5);
  const mobileLayout = await page.evaluate(() => {
    const card = document.querySelector('#imi-qa-card-host .signal-card');
    const rect = card.getBoundingClientRect();
    return {
      viewportWidth: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      cardLeft: rect.left,
      cardRight: rect.right,
      cardClientWidth: card.clientWidth,
      cardScrollWidth: card.scrollWidth
    };
  });
  expect(mobileLayout.documentWidth).toBeLessThanOrEqual(375);
  expect(mobileLayout.cardLeft).toBeGreaterThanOrEqual(-1);
  expect(mobileLayout.cardRight).toBeLessThanOrEqual(376);
  expect(mobileLayout.cardScrollWidth).toBeLessThanOrEqual(mobileLayout.cardClientWidth + 1);

  const mobileOutput = path.resolve(__dirname, '../test-results/imi-signal-card-mobile.png');
  fs.mkdirSync(path.dirname(mobileOutput), { recursive: true });
  await page.locator('#imi-qa-card-host .signal-card').scrollIntoViewIfNeeded();
  await page.screenshot({ path: mobileOutput, fullPage: false });

  await page.locator('.imi-bottom-nav button[data-page="overview"]').click();
  await expect(page.locator('#overview')).toHaveClass(/active/);
  await page.locator('.imi-bottom-nav button[data-page="signals"]').click();
  await expect(page.locator('#signals')).toHaveClass(/active/);
  await expect(page.locator('.imi-bottom-nav button[data-page="signals"]')).toHaveClass(/active/);
  await expect(page.locator('#imi-qa-card-host .signal-card')).toBeVisible();

  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(page.locator('.imi-bottom-nav')).toBeHidden();
  const desktopLayout = await page.locator('#imi-qa-card-host .signal-card').evaluate(el => {
    const rect = el.getBoundingClientRect();
    return { right: rect.right, width: rect.width, viewport: window.innerWidth };
  });
  expect(desktopLayout.right).toBeLessThanOrEqual(1441);
  const desktopOutput = path.resolve(__dirname, '../test-results/imi-signal-card-desktop.png');
  await page.locator('#imi-qa-card-host .signal-card').scrollIntoViewIfNeeded();
  const desktopViewport = await page.locator('#imi-qa-card-host .signal-card').evaluate(el => el.getBoundingClientRect().width);
  expect(desktopViewport).toBeGreaterThan(450);
  await page.screenshot({ path: desktopOutput, fullPage: false });
});
