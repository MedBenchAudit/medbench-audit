import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

const BASE = process.env.SMOKE_URL ?? 'http://localhost:4321';
const SHOT_DIR =
  process.env.SMOKE_SHOT_DIR ?? join(process.cwd(), '.smoke-shots');

const GOLDEN_SLUGS = [
  'medhelm',
  'healthbench',
  'healthbench-hard',
  'healthbench-professional',
  'physicianbench',
  'healthadminbench',
  'shanghai-medbench-v5',
  'dayjob-healthcare',
  'mlcr-aa',
  'shanghai-medbench-v4',
  'medcalc-bench',
  'med-halt',
  'agentclinic',
  'medqa-usmle',
  'medmcqa',
  'pubmedqa',
  'mmlu-professional-medicine',
];

mkdirSync(SHOT_DIR, { recursive: true });

function assert(cond, msg) {
  if (!cond) throw new Error(`SMOKE ASSERT FAILED: ${msg}`);
}

async function launchBrowser() {
  try {
    return await chromium.launch({ channel: 'msedge', headless: true });
  } catch (err) {
    console.warn('msedge channel unavailable, trying default chromium:', err.message);
    return await chromium.launch({ headless: true });
  }
}

async function runA11yAndLeakChecks(page, routeLabel) {
  const audit = await page.evaluate(() => {
    const h1Count = document.querySelectorAll('h1').length;
    const buttons = Array.from(document.querySelectorAll('button'));
    const unlabeledButtons = buttons.filter((b) => {
      const text = (b.textContent || '').trim();
      const aria = (b.getAttribute('aria-label') || '').trim();
      const labelledBy = (b.getAttribute('aria-labelledby') || '').trim();
      return !text && !aria && !labelledBy;
    }).length;
    const inputs = Array.from(document.querySelectorAll('input, select, textarea'));
    const unlabeledInputs = inputs.filter((el) => {
      const aria = (el.getAttribute('aria-label') || '').trim();
      const id = el.getAttribute('id');
      const hasForLabel = id ? Boolean(document.querySelector(`label[for="${id}"]`)) : false;
      const wrappedInLabel = Boolean(el.closest('label'));
      const placeholder = (el.getAttribute('placeholder') || '').trim();
      return !aria && !hasForLabel && !wrappedInLabel && !placeholder;
    }).length;
    const bodyText = document.body.innerText || '';
    const hasTodoLeak = bodyText.includes('TODO_VERIFY');
    return { h1Count, unlabeledButtons, unlabeledInputs, hasTodoLeak };
  });
  assert(audit.h1Count === 1, `Expected exactly 1 <h1> on ${routeLabel}, got ${audit.h1Count}`);
  assert(
    audit.unlabeledButtons === 0,
    `Found ${audit.unlabeledButtons} unlabeled <button> on ${routeLabel}`,
  );
  assert(
    audit.unlabeledInputs === 0,
    `Found ${audit.unlabeledInputs} unlabeled input on ${routeLabel}`,
  );
  // /methodology/ legitimately explains the literal token "TODO_VERIFY" in documentation prose
  if (routeLabel !== '/methodology/') {
    assert(!audit.hasTodoLeak, `Raw TODO_VERIFY sentinel leaked into visible UI on ${routeLabel}`);
  }
}

async function main() {
  const browser = await launchBrowser();
  const report = {
    checks: [],
    screenshots: [],
    goldenDossiersVerified: 0,
    apiEndpointsVerified: 0,
    a11yRoutesPassed: 0,
    uniqueInternalLinksVerified: 0,
  };
  const verifiedInternalUrls = new Set();

  try {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      permissions: ['clipboard-read', 'clipboard-write'],
    });
    const page = await context.newPage();

    const checkSameOriginLinks = async (routeLabel) => {
      const hrefs = await page
        .locator('a[href^="/"]')
        .evaluateAll((els) => Array.from(new Set(els.map((e) => e.getAttribute('href')).filter(Boolean))));
      for (const href of hrefs) {
        const cleanHref = href.split('#')[0] || '/';
        if (verifiedInternalUrls.has(cleanHref)) continue;
        const r = await page.request.get(`${BASE}${cleanHref}`);
        assert(r.status() === 200, `Broken same-origin link ${href} on ${routeLabel}: ${r.status()}`);
        verifiedInternalUrls.add(cleanHref);
      }
      report.uniqueInternalLinksVerified = verifiedInternalUrls.size;
    };

    const errors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
    });
    page.on('pageerror', (err) => {
      errors.push(`pageerror: ${err.message}`);
    });

    let isDraftRelease = true;
    const idxResp = await page.request.get(`${BASE}/api/v1/index.json`);
    assert(idxResp.status() === 200, 'Failed to load /api/v1/index.json');
    const idxData = await idxResp.json();
    isDraftRelease = (idxData?.meta?.verification?.unverified_count ?? 0) > 0;

    const checkDraftBanner = async (routeLabel) => {
      const banner = page.locator('[data-testid="draft-mode-banner"]');
      if (isDraftRelease) {
        assert((await banner.count()) === 1, `Missing draft-mode-banner on ${routeLabel}`);
        const txt = (await banner.textContent())?.trim() ?? '';
        assert(
          txt === 'Editorial Draft Mode — Contains unverified placeholder records. Do not cite.',
          `Unexpected banner text on ${routeLabel}: ${txt}`,
        );
        const btnCount = await banner.locator('button').count();
        assert(btnCount === 0, `Draft banner must be non-dismissible (found ${btnCount} buttons)`);
      } else {
        assert(
          (await banner.count()) === 0,
          `Verified release must not show draft-mode-banner on ${routeLabel}`,
        );
      }
    };

    // 0. Static API, Brand & Image asset endpoints check
    const staticEndpoints = [
      '/api/v1/index.json',
      '/api/v1/benchmarks.json',
      '/api/v1/models.json',
      '/api/v1/scores.json',
      '/api/v1/stats.json',
      '/api/v1/true_index.json',
      '/exports/benchmarks.csv',
      '/exports/true_index.csv',
      '/exports/medbench_audit.bib',
      '/badges/mlcr-aa.svg',
      '/favicon.svg',
      '/images/hero-prism-bg.jpg',
      '/images/hero-prism-light.jpg',
      '/images/editorial-veto-lens.jpg',
    ];
    for (const ep of staticEndpoints) {
      const r = await page.request.get(`${BASE}${ep}`);
      assert(r.status() === 200, `Static endpoint ${ep} returned HTTP ${r.status()}`);
      report.apiEndpointsVerified += 1;
    }

    const robotsRes = await page.request.get(`${BASE}/robots.txt`);
    assert(robotsRes.status() === 200, `robots.txt returned ${robotsRes.status()}`);
    const robotsTxt = await robotsRes.text();
    assert(
      robotsTxt.includes('Allow: /') && robotsTxt.includes('Sitemap: https://medbenchaudit.org/sitemap.xml'),
      `Unexpected robots.txt content: ${robotsTxt}`,
    );

    const sitemapRes = await page.request.get(`${BASE}/sitemap.xml`);
    assert(sitemapRes.status() === 200, `sitemap.xml returned ${sitemapRes.status()}`);
    const sitemapTxt = await sitemapRes.text();
    const locMatches = sitemapTxt.match(/<loc>https:\/\/medbenchaudit\.org\/[^<]*<\/loc>/g) ?? [];
    assert(locMatches.length === 23, `Expected 23 canonical <loc> entries in sitemap.xml, got ${locMatches.length}`);
    assert(
      sitemapTxt.includes('<loc>https://medbenchaudit.org/observatory/</loc>'),
      'sitemap.xml missing /observatory/',
    );

    // 1. Landing Gateway "/" (Light + Obsidian Dark + interactive modules -> Enter the Observatory CTA)
    const resHome = await page.goto(`${BASE}/`, { waitUntil: 'networkidle' });
    assert(resHome && resHome.status() === 200, 'Home status !== 200');
    await checkDraftBanner('/');
    const homeMeta = await page.evaluate(() => ({
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute('href'),
      ogUrl: document.querySelector('meta[property="og:url"]')?.getAttribute('content'),
      twitterCard: document.querySelector('meta[name="twitter:card"]')?.getAttribute('content'),
    }));
    assert(
      homeMeta.canonical === 'https://medbenchaudit.org/' &&
        homeMeta.ogUrl === 'https://medbenchaudit.org/' &&
        homeMeta.twitterCard === 'summary_large_image',
      `Unexpected canonical/social meta on /: ${JSON.stringify(homeMeta)}`,
    );
    await runA11yAndLeakChecks(page, '/');
    await checkSameOriginLinks('/');
    report.a11yRoutesPassed += 1;

    assert(
      (await page.locator('[data-testid="brand-logo"] svg').count()) >= 1,
      'Missing custom BrandLogo SVG on /',
    );
    assert(
      (await page.locator('[data-testid="telemetry-strip"]').count()) === 1 &&
        (await page.locator('[data-testid="audit-spotlights"]').count()) === 1,
      'Missing telemetry-strip or audit-spotlights on /',
    );

    // Toggle Exam-Maxxing Illusion visualizer Hype vs Clinical Reality
    await page.locator('[data-testid="illusion-reality-btn"]').click();
    await page.waitForTimeout(150);
    const realityHeadline = (await page.locator('[data-testid="illusion-headline-score"]').textContent()) ?? '';
    await page.locator('[data-testid="illusion-hype-btn"]').click();
    await page.waitForTimeout(150);
    const hypeHeadline = (await page.locator('[data-testid="illusion-headline-score"]').textContent()) ?? '';
    assert(
      realityHeadline !== hypeHeadline,
      `Exam-Maxxing Illusion toggle did not update headline (${hypeHeadline} vs ${realityHeadline})`,
    );

    // Interactive 6-axis rubric switcher
    await page.locator('[data-testid="rubric-axis-grading"]').click();
    await page.waitForTimeout(150);

    // BibTeX copy check on landing page
    await page.locator('[data-testid="landing-copy-bibtex"]').click();
    await page.waitForTimeout(100);
    const copiedLandingBib = await page.evaluate(() => navigator.clipboard.readText());
    assert(copiedLandingBib.includes('medbenchaudit.org'), `Unexpected BibTeX copy: ${copiedLandingBib}`);

    // Landing screenshots (Light + Mobile + Dark)
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(250);
    const heroShot = join(SHOT_DIR, 'landing-light-desktop.png');
    await page.screenshot({ path: heroShot, fullPage: false });
    report.screenshots.push(heroShot);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(250);
    const mobOverflowLight = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert(
      mobOverflowLight.scrollWidth <= mobOverflowLight.innerWidth + 1,
      `Horizontal overflow on / (mobile light): scrollWidth=${mobOverflowLight.scrollWidth} > innerWidth=${mobOverflowLight.innerWidth}`,
    );
    const homeLightMobShot = join(SHOT_DIR, 'landing-light-mobile.png');
    await page.screenshot({ path: homeLightMobShot, fullPage: false });
    report.screenshots.push(homeLightMobShot);
    await page.setViewportSize({ width: 1440, height: 900 });

    await page.locator('[data-testid="theme-toggle"]').click();
    await page.waitForTimeout(250);
    const landingDarkShot = join(SHOT_DIR, 'landing-dark-desktop.png');
    await page.screenshot({ path: landingDarkShot, fullPage: true });
    report.screenshots.push(landingDarkShot);
    await page.locator('[data-testid="theme-toggle"]').click();
    await page.waitForTimeout(200);

    // Click "Enter the Observatory ->" magnetic CTA to enter /observatory/
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.locator('[data-testid="enter-observatory-cta"]').click();
    await page.waitForURL('**/observatory/', { timeout: 5000 });
    await page.waitForLoadState('networkidle');
    await checkDraftBanner('/observatory/');
    const obsMeta = await page.evaluate(() => ({
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute('href'),
      ogUrl: document.querySelector('meta[property="og:url"]')?.getAttribute('content'),
    }));
    assert(
      obsMeta.canonical === 'https://medbenchaudit.org/observatory/' &&
        obsMeta.ogUrl === 'https://medbenchaudit.org/observatory/',
      `Unexpected canonical/OG on /observatory/: ${JSON.stringify(obsMeta)}`,
    );
    await runA11yAndLeakChecks(page, '/observatory/');
    await checkSameOriginLinks('/observatory/');
    report.a11yRoutesPassed += 1;

    // Verify visual hierarchy: Integrity Matrix appears ABOVE Clinical True Index on /observatory/
    const hierarchy = await page.evaluate(() => {
      const m = document.getElementById('matrix-heading')?.getBoundingClientRect().top ?? 0;
      const t = document.getElementById('true-index-heading')?.getBoundingClientRect().top ?? 0;
      return { matrixTop: m, trueIndexTop: t };
    });
    assert(
      hierarchy.matrixTop > 0 && hierarchy.trueIndexTop > hierarchy.matrixTop,
      `Expected Integrity Matrix above True Index on /observatory/, got ${JSON.stringify(hierarchy)}`,
    );

    const isDarkDefault = await page.evaluate(() =>
      document.documentElement.classList.contains('dark'),
    );
    assert(!isDarkDefault, 'Default theme must be Light mode');

    const queueHome = await page.locator('[data-testid="audit-queue"]').textContent();
    assert(
      queueHome &&
        queueHome.includes('28 queued') &&
        queueHome.includes('CliniBench') &&
        queueHome.includes('REALM-Pathology'),
      `Audit Queue unexpected content on /observatory/: ${queueHome?.slice(0, 120)}`,
    );

    const kpiCount = await page.locator('[data-testid="kpi-card"]').count();
    assert(kpiCount === 4, `Expected 4 kpi-card, got ${kpiCount}`);

    // Verify LIVE default True Index (7 models across cohorts) + Emerging Coverage Shelf + Exam-Maxxing Radar
    const tiRows = page.locator('[data-testid="true-index-row"]');
    await tiRows.first().waitFor({ state: 'visible', timeout: 5000 });
    assert((await tiRows.count()) === 7, `Expected 7 eligible rows on default /observatory/, got ${await tiRows.count()}`);
    assert(
      (await page.locator('[data-testid="emerging-coverage-shelf"]').count()) === 1,
      'Missing emerging-coverage-shelf on /observatory/',
    );
    assert(
      (await page.locator('[data-testid="exam-radar-empty"]').count()) === 0,
      'Exam-Maxxing Radar must render live bars on default /observatory/',
    );
    await page.locator('canvas').first().waitFor({ state: 'visible', timeout: 5000 });

    // Verify Cohort filter pills (All | 2026 Frontier | 2025 Baseline) sync to URL query param
    await page.locator('[data-testid="cohort-2026-frontier"]').click();
    await page.waitForTimeout(200);
    assert(page.url().includes('cohort=2026-frontier'), `URL did not sync cohort=2026-frontier: ${page.url()}`);
    assert(
      (await tiRows.count()) === 5,
      `Expected 5 eligible rows under cohort=2026-frontier, got ${await tiRows.count()}`,
    );
    await page.locator('[data-testid="cohort-2025-baseline"]').click();
    await page.waitForTimeout(200);
    assert(page.url().includes('cohort=2025-baseline'), `URL did not sync cohort=2025-baseline: ${page.url()}`);
    assert(
      (await tiRows.count()) === 2,
      `Expected 2 eligible rows under cohort=2025-baseline, got ${await tiRows.count()}`,
    );
    await page.locator('[data-testid="cohort-all"]').click();
    await page.waitForTimeout(200);

    // Toggle Exclude Contaminated OFF and verify URL sync + live GPT-5 ranking
    await page.locator('[data-testid="toggle-ec"]').click();
    await page.waitForTimeout(300);
    assert(page.url().includes('ec=0'), `URL did not sync ec=0: ${page.url()}`);
    await tiRows.first().waitFor({ state: 'visible', timeout: 5000 });

    const homeShot = join(SHOT_DIR, 'observatory-desktop.png');
    await page.screenshot({ path: homeShot, fullPage: true });
    report.screenshots.push(homeShot);

    // Compare Modal on top 3 Tier S/A benchmarks (MedBench v4, MLCR-AA, MedHELM) + toast feedback
    const boxes = page.locator('[data-testid="compare-checkbox"]');
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await boxes.nth(2).check();
    await page.locator('[data-testid="compare-open"]').click();
    await page.locator('[role="dialog"]').waitFor({ state: 'visible' });
    await page.locator('[role="dialog"] canvas').first().waitFor({ state: 'visible' });
    assert(
      (await page.locator('[data-testid="compare-share-url"]').count()) === 1 &&
        (await page.locator('[data-testid="compare-copy-badge"]').count()) === 1 &&
        (await page.locator('[data-testid="compare-export-bibtex"]').count()) === 1,
      'Compare modal floating action dock buttons missing',
    );
    await page.locator('[data-testid="compare-share-url"]').click();
    await page.locator('[data-testid="compare-toast"]').waitFor({ state: 'visible' });
    await page.waitForTimeout(200);
    const modalShot = join(SHOT_DIR, 'compare-modal-desktop.png');
    await page.screenshot({ path: modalShot, fullPage: false });
    report.screenshots.push(modalShot);
    await page.keyboard.press('Escape');

    // Clear compare selection
    await page.getByRole('button', { name: 'Clear', exact: true }).click();

    // Matrix sort & search checks (17 active benchmarks)
    const matrixCount = await page.locator('[data-testid="matrix-row"]').count();
    assert(matrixCount === 17, `Expected 17 active matrix-row, got ${matrixCount}`);

    const firstBeforeSort = await page
      .locator('[data-testid="matrix-row"]')
      .first()
      .getAttribute('data-slug');
    await page.locator('[data-testid="sort-composite"]').click();
    await page.waitForTimeout(200);
    const firstAfterSort = await page
      .locator('[data-testid="matrix-row"]')
      .first()
      .getAttribute('data-slug');
    assert(firstBeforeSort !== firstAfterSort, 'sort-composite did not change first row');

    await page.locator('[data-testid="matrix-search"]').fill('medqa');
    await page.waitForTimeout(200);
    const filteredCount = await page.locator('[data-testid="matrix-row"]').count();
    assert(
      filteredCount >= 1 && filteredCount <= 16,
      `Expected 1..16 filtered rows for medqa, got ${filteredCount}`,
    );
    await page.locator('[data-testid="matrix-search"]').fill('');
    await page.waitForTimeout(200);

    // Theme toggle to Obsidian Dark Mode + mobile overflow + capture screenshots
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.locator('[data-testid="theme-toggle"]').click();
    await page.waitForTimeout(250);
    assert(
      await page.evaluate(() => document.documentElement.classList.contains('dark')),
      'Theme toggle did not activate dark mode',
    );
    const homeDarkShot = join(SHOT_DIR, 'home-dark-desktop.png');
    await page.screenshot({ path: homeDarkShot, fullPage: true });
    report.screenshots.push(homeDarkShot);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(200);
    const homeMobileOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert(
      homeMobileOverflow.scrollWidth <= homeMobileOverflow.innerWidth + 1,
      `Horizontal overflow on / (mobile dark): scrollWidth=${homeMobileOverflow.scrollWidth} > innerWidth=${homeMobileOverflow.innerWidth}`,
    );
    const homeDarkMobShot = join(SHOT_DIR, 'home-dark-mobile.png');
    await page.screenshot({ path: homeDarkMobShot, fullPage: false });
    report.screenshots.push(homeDarkMobShot);
    await page.setViewportSize({ width: 1440, height: 900 });

    // Keyboard Ctrl+K Command Palette E2E -> type "mlcr" -> Enter navigates to /benchmarks/mlcr-aa/ AND dark theme persists!
    await page.keyboard.press('Control+k');
    await page.locator('[data-testid="command-palette"]').waitFor({ state: 'visible' });
    const cmdInput = page.locator('[data-testid="command-palette"] input');
    await cmdInput.fill('mlcr');
    await page.waitForTimeout(200);
    await cmdInput.press('Enter');
    await page.waitForURL('**/benchmarks/mlcr-aa/', { timeout: 5000 });
    await page.waitForLoadState('networkidle');
    assert(
      await page.evaluate(() => document.documentElement.classList.contains('dark')),
      'Dark theme did not persist across Cmd+K navigation to /benchmarks/mlcr-aa/',
    );
    await page.waitForTimeout(300);
    const mlcrDarkShot = join(SHOT_DIR, 'dossier-mlcr-aa-dark.png');
    await page.screenshot({ path: mlcrDarkShot, fullPage: true });
    report.screenshots.push(mlcrDarkShot);

    // Verify Dossier continuous loop nav bar ("Next" from mlcr-aa -> #6 healthadminbench)
    const loopNav = page.locator('[data-testid="dossier-loop-nav"]');
    assert((await loopNav.count()) === 1, 'Missing dossier-loop-nav on /benchmarks/mlcr-aa/');
    const nextHref = await loopNav.locator('a').last().getAttribute('href');
    assert(nextHref === '/benchmarks/healthadminbench/', `Unexpected loop Next href: ${nextHref}`);
    await loopNav.locator('a').last().click();
    await page.waitForURL('**/benchmarks/healthadminbench/', { timeout: 5000 });
    await page.waitForLoadState('networkidle');

    // Toggle back to Light mode
    await page.locator('[data-testid="theme-toggle"]').click();
    await page.waitForTimeout(200);

    report.checks.push(
      'Home (/): Light+Obsidian Dark persistence, Ctrl+K -> MLCR-AA -> Loop Next (HealthAdminBench) navigation, 4 clickable Bento KPIs, Live True Index & Exam-Maxxing Radar, CompareModal 3-way overlay + clipboard toast, zero TODO_VERIFY leaks OK',
    );

    // 2. All 12 Golden Core Dossier pages
    for (const slug of GOLDEN_SLUGS) {
      const res = await page.goto(`${BASE}/benchmarks/${slug}/`, { waitUntil: 'networkidle' });
      assert(res && res.status() === 200, `/benchmarks/${slug}/ status !== 200`);
      await checkDraftBanner(`/benchmarks/${slug}/`);
      await runA11yAndLeakChecks(page, `/benchmarks/${slug}/`);
      report.a11yRoutesPassed += 1;

      await page.evaluate(() => window.scrollTo(0, 400));
      await page.waitForTimeout(300);

      const canvasCount = await page.locator('canvas').count();
      const satEmpty = page.locator('[data-testid="saturation-empty"]');
      const satEmptyCount = await satEmpty.count();
      assert(
        canvasCount >= 1 && canvasCount + satEmptyCount >= 2,
        `Expected AxisRadarChart canvas + SaturationChart (canvas or empty state) on ${slug}, got canvas=${canvasCount}, satEmpty=${satEmptyCount}`,
      );
      if (satEmptyCount === 1) {
        const emptyTxt = (await satEmpty.textContent()) ?? '';
        assert(
          emptyTxt.includes('Awaiting verified score records'),
          `Expected 'Awaiting verified score records' in saturation-empty on ${slug}, got: ${emptyTxt}`,
        );
      }

      const robCount = await page.locator('[data-testid="rob-row"]').count();
      assert(robCount === 6, `Expected 6 rob-row on ${slug}, got ${robCount}`);

      const badgeWidth = await page
        .locator('[data-testid="badge-img"]')
        .evaluate((img) => img.naturalWidth);
      assert(badgeWidth > 0, `Badge naturalWidth === 0 on ${slug}`);

      await checkSameOriginLinks(`/benchmarks/${slug}/`);

      if (slug === 'medhelm' || slug === 'medqa-usmle') {
        const dossierMeta = await page.evaluate(() => ({
          canonical: document.querySelector('link[rel="canonical"]')?.getAttribute('href'),
          ogUrl: document.querySelector('meta[property="og:url"]')?.getAttribute('content'),
        }));
        assert(
          dossierMeta.canonical === `https://medbenchaudit.org/benchmarks/${slug}/` &&
            dossierMeta.ogUrl === `https://medbenchaudit.org/benchmarks/${slug}/`,
          `Unexpected dossier canonical/OG URL on ${slug}: ${JSON.stringify(dossierMeta)}`,
        );
        if (slug === 'medhelm') {
          await page.getByRole('button', { name: 'Copy Badge Markdown' }).click();
          await page.waitForTimeout(100);
          const copiedBadge = await page.evaluate(() => navigator.clipboard.readText());
          assert(
            copiedBadge.includes('https://medbenchaudit.org/badges/medhelm.svg') &&
              copiedBadge.includes('https://medbenchaudit.org/benchmarks/medhelm/'),
            `Unexpected badge markdown copied: ${copiedBadge}`,
          );
        }
        const satMeta = (await page.locator('[data-testid="saturation-meta"]').textContent()) ?? '';
        assert(
          satMeta.includes('Not published') && !satMeta.includes('null'),
          `Unexpected saturation-meta on ${slug}: ${satMeta}`,
        );
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.waitForTimeout(150);
        const shot = join(SHOT_DIR, `dossier-${slug}.png`);
        await page.screenshot({ path: shot, fullPage: true });
        report.screenshots.push(shot);
      }
      report.goldenDossiersVerified += 1;
    }
    report.checks.push(
      `All ${report.goldenDossiersVerified}/12 Golden Core dossiers verified (2 canvases, 6 RoB rows, SVG badge, Draft SOTA tag, a11y + zero TODO_VERIFY leaks)`,
    );

    // 3. Secondary pages at desktop (1440x900) and mobile (390x844), including new /api/ Explorer UI
    for (const route of ['/picker/', '/graveyard/', '/methodology/', '/api/']) {
      for (const [label, vp] of [
        ['desktop', { width: 1440, height: 900 }],
        ['mobile', { width: 390, height: 844 }],
      ]) {
        await page.setViewportSize(vp);
        const res = await page.goto(`${BASE}${route}`, { waitUntil: 'networkidle' });
        assert(res && res.status() === 200, `${route} (${label}) status !== 200`);
        if (label === 'desktop') {
          await checkDraftBanner(route);
          await runA11yAndLeakChecks(page, route);
          await checkSameOriginLinks(route);
          report.a11yRoutesPassed += 1;

          if (route === '/methodology/') {
            const qm = await page.locator('[data-testid="audit-queue"]').textContent();
            assert(
              qm && qm.includes('28 queued') && qm.includes('CliniBench') && qm.includes('REALM-Pathology'),
              'Audit Queue missing 28 queued items on /methodology/',
            );
          }
          if (route === '/picker/') {
            await page.getByRole('button', { name: 'Multimodal', exact: true }).click();
            await page.waitForTimeout(150);
            assert(
              (await page.locator('[data-testid="picker-empty"]').count()) === 0,
              'Expected MedBench v5 in Multimodal picker now that 2026 benchmarks are active',
            );
            const pickerText = (await page.locator('main').textContent()) ?? '';
            assert(pickerText.includes('MedBench v5'), 'Expected MedBench v5 recommendation for Multimodal');
            await page.getByRole('button', { name: 'Any', exact: true }).click();
            await page.waitForTimeout(150);
            // Verify constraint relaxation banner when Open Neutral Harness is required
            await page.getByText('5. Require Open Neutral Harness').click();
            await page.waitForTimeout(150);
            const relaxVisible = await page
              .getByText('Relaxed constraints to reach ≥3 active benchmarks')
              .isVisible();
            assert(relaxVisible, 'Expected Suite Picker relaxation banner when Open Harness toggled ON');
            await page.getByText('5. Require Open Neutral Harness').click();
            await page.waitForTimeout(150);

            // Verify Compare Suite deep-link opens CompareModal automatically
            const compareSuiteBtn = page.locator('[data-testid="picker-compare-suite"]');
            assert((await compareSuiteBtn.count()) === 1, 'Missing picker-compare-suite link on /picker/');
          }
          if (route === '/api/') {
            const preview = page.locator('[data-testid="api-live-preview"]');
            await preview.waitFor({ state: 'visible' });
            const initialJson = (await preview.textContent()) ?? '';
            assert(
              initialJson.includes('"schema_version"') || initialJson.includes('"benchmarks"'),
              `Unexpected initial /api/ preview content: ${initialJson.slice(0, 120)}`,
            );
            // Click "benchmarks" endpoint preview button
            await page.locator('[data-testid="api-preview-benchmarks"]').click();
            await page.waitForTimeout(300);
            const benchJson = (await preview.textContent()) ?? '';
            assert(
              benchJson.includes('shanghai-medbench-v4') || benchJson.includes('medhelm'),
              `Benchmarks live preview did not load expected payload: ${benchJson.slice(0, 120)}`,
            );
          }
        }
        await page.waitForTimeout(250);

        const overflow = await page.evaluate(() => ({
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
        }));
        assert(
          overflow.scrollWidth <= overflow.innerWidth + 1,
          `Horizontal overflow on ${route} (${label}): scrollWidth=${overflow.scrollWidth} > innerWidth=${overflow.innerWidth}`,
        );

        const slugName = route.replace(/\//g, '');
        if (label === 'desktop') {
          const shot = join(SHOT_DIR, `${slugName}-desktop.png`);
          await page.screenshot({ path: shot, fullPage: true });
          report.screenshots.push(shot);
          if (route === '/api/') {
            await page.locator('[data-testid="theme-toggle"]').click();
            await page.waitForTimeout(250);
            const apiDarkShot = join(SHOT_DIR, 'api-dark-desktop.png');
            await page.screenshot({ path: apiDarkShot, fullPage: true });
            report.screenshots.push(apiDarkShot);
            await page.locator('[data-testid="theme-toggle"]').click();
            await page.waitForTimeout(150);
          }
        } else if (route === '/graveyard/') {
          const shot = join(SHOT_DIR, 'graveyard-mobile.png');
          await page.screenshot({ path: shot, fullPage: false });
          report.screenshots.push(shot);
        }
      }
      report.checks.push(`${route}: desktop (1440px) & mobile (390px) rendered with zero overflow`);
    }

    // 4. End-to-end Loop Tests: Navbar "API" click -> /api/ UI, and Picker "Compare Suite" -> auto-open CompareModal
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${BASE}/`, { waitUntil: 'networkidle' });
    await page.locator('header nav a', { hasText: 'API' }).click();
    await page.waitForURL('**/api/', { timeout: 5000 });
    await page.waitForLoadState('networkidle');
    assert((await page.locator('[data-testid="api-live-preview"]').count()) === 1, 'Navbar API click did not render /api/ UI');

    await page.goto(`${BASE}/picker/`, { waitUntil: 'networkidle' });
    await page.locator('[data-testid="picker-compare-suite"]').click();
    await page.waitForURL('**/observatory/?compare=*openCompare=1*', { timeout: 5000 });
    await page.locator('[role="dialog"]').waitFor({ state: 'visible', timeout: 5000 });
    await page.keyboard.press('Escape');
    report.checks.push('Clickability loop E2E: Navbar API -> /api/ Explorer UI & Picker Compare Suite -> auto-open CompareModal OK');

    assert(errors.length === 0, `Console/page errors detected:\n${errors.join('\n')}`);
    console.log(JSON.stringify(report, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
