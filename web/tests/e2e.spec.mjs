import { chromium } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const DIST_DIR = path.resolve(process.cwd(), 'dist');
const COMPILED_JSON = path.resolve(process.cwd(), 'src', 'data', 'compiled.json');
const CORE_ROUTES = [
  '/',
  '/observatory/',
  '/compare/',
  '/decide/',
  '/atlas/',
  '/workbench/',
  '/data/',
  '/api/',
  '/methodology/',
  '/graveyard/',
  '/picker/',
  '/disputes/',
];
const REFLOW_320_ROUTES = ['/', '/observatory/', '/data/', '/workbench/'];

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.parquet': 'application/octet-stream',
  '.csv': 'text/csv; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
};

function startServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
      let filePath = path.join(DIST_DIR, urlPath);
      if (urlPath.endsWith('/')) filePath = path.join(filePath, 'index.html');
      if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        filePath = path.join(DIST_DIR, '404.html');
        res.statusCode = 404;
      }
      const ext = path.extname(filePath);
      res.setHeader('Content-Type', MIME[ext] || 'application/octet-stream');
      fs.createReadStream(filePath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, base: `http://127.0.0.1:${addr.port}` });
    });
  });
}

async function auditSvgLabels(page, svgSelector, label) {
  return page.evaluate(
    ({ sel, name }) => {
      const svg = document.querySelector(sel);
      if (!svg) return { ok: false, errors: [`${name}: SVG not found (${sel})`] };
      const sRect = svg.getBoundingClientRect();
      const nodes = [...svg.querySelectorAll('text[data-svg-label="true"]')];
      const errors = [];
      const boxes = nodes.map((el) => {
        const r = el.getBoundingClientRect();
        const text = (el.textContent || '').trim();
        if (/^[a-z0-9]+(-[a-z0-9]+){2,}$/.test(text)) {
          errors.push(`${name}: raw slug label "${text}"`);
        }
        if (
          r.left < sRect.left - 2 ||
          r.right > sRect.right + 2 ||
          r.top < sRect.top - 2 ||
          r.bottom > sRect.bottom + 2
        ) {
          errors.push(`${name}: clipped label "${text}"`);
        }
        return { text, left: r.left, right: r.right, top: r.top, bottom: r.bottom };
      });
      for (let i = 0; i < boxes.length; i++) {
        for (let j = i + 1; j < boxes.length; j++) {
          const a = boxes[i];
          const b = boxes[j];
          const overlapX = Math.min(a.right, b.right) - Math.max(a.left, b.left);
          const overlapY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
          if (overlapX > 1 && overlapY > 1) {
            errors.push(`${name}: overlap "${a.text}" <-> "${b.text}"`);
          }
        }
      }
      return { ok: errors.length === 0, count: boxes.length, errors };
    },
    { sel: svgSelector, name: label },
  );
}

async function checkStickyClearance(page, selector, label) {
  return page.evaluate(
    ({ sel, name }) => {
      const target = document.querySelector(sel);
      const header = document.querySelector('header');
      if (!target) return { ok: false, error: `${name}: target not found (${sel})` };
      target.scrollIntoView({ behavior: 'instant', block: 'start' });
      const tRect = target.getBoundingClientRect();
      const hBottom = header ? header.getBoundingClientRect().bottom : 0;
      if (tRect.top < hBottom - 1) {
        return {
          ok: false,
          error: `${name}: sticky header covers target (header.bottom=${hBottom.toFixed(1)}, target.top=${tRect.top.toFixed(1)})`,
        };
      }
      return { ok: true };
    },
    { sel: selector, name: label },
  );
}

async function run() {
  const { server, base } = await startServer();
  const browser = await chromium.launch();
  const failures = [];
  let svgSummary = [];
  let duckdbPostQueryChecked = false;
  const compiledData = JSON.parse(fs.readFileSync(COMPILED_JSON, 'utf-8'));
  const benchmarkSlugs = (compiledData.benchmarks || []).map((b) => b.slug).filter(Boolean);
  const activeDiscrepancyCount = (compiledData.discrepancies || []).length;

  try {
    // 1. Desktop 1440x900: console errors + SVG geometry + sticky-header clearance
    const dCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const dPage = await dCtx.newPage();
    for (const route of CORE_ROUTES) {
      const errors = [];
      dPage.removeAllListeners('console');
      dPage.removeAllListeners('pageerror');
      dPage.on('console', (msg) => {
        if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
      });
      dPage.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
      await dPage.goto(`${base}${route}`, { waitUntil: 'domcontentloaded' });
      await dPage.waitForTimeout(350);
      if (errors.length > 0) failures.push(`Desktop ${route}: ${errors.join('; ')}`);

      if (route === '/') {
        if (activeDiscrepancyCount === 0) {
          const spotlightCount = await dPage.locator('[data-testid="audit-spotlights"]').count();
          if (spotlightCount !== 0) {
            failures.push(
              `Desktop /: expected 0 [data-testid="audit-spotlights"] when discrepancies is empty, found ${spotlightCount}`,
            );
          }
        }
        const hasLegacyPrimary = await dPage.evaluate(() =>
          (document.body.innerText || '').includes('100% primary-sourced'),
        );
        if (hasLegacyPrimary) {
          failures.push('Desktop /: found disallowed literal "100% primary-sourced"');
        }
      }

      if (route === '/compare/') {
        const res = await auditSvgLabels(
          dPage,
          'svg[aria-label*="Pareto frontier"]',
          'Pareto SVG (1440px)',
        );
        svgSummary.push(`Pareto:${res.count ?? 0}`);
        if (!res.ok) failures.push(...res.errors);
        const sc = await checkStickyClearance(dPage, '#pareto-frontier', '#pareto-frontier');
        if (!sc.ok) failures.push(sc.error);
      }

      if (route === '/atlas/') {
        const res = await auditSvgLabels(
          dPage,
          'svg[aria-label="Dense Core PCA Biplot"]',
          'PCA Biplot SVG (1440px)',
        );
        svgSummary.push(`PCA:${res.count ?? 0}`);
        if (!res.ok) failures.push(...res.errors);
      }

      if (route === '/workbench/') {
        const sc = await checkStickyClearance(dPage, '#sql-editor', '#sql-editor');
        if (!sc.ok) failures.push(sc.error);
      }

      if (route === '/data/') {
        const hasCroissant = await dPage.locator('main a[href="/api/v3/croissant.json"]').count();
        if (hasCroissant < 1) {
          failures.push('Desktop /data/: missing visible <a href="/api/v3/croissant.json"> inside <main>');
        }
      }

      if (route === '/observatory/') {
        const govBtn = dPage.getByRole('button', { name: /Governance Card/i }).first();
        if ((await govBtn.count()) > 0) {
          await govBtn.click();
          await dPage.waitForTimeout(250);
          const dialog = dPage.locator('[data-testid="governance-audit-card"][role="dialog"]');
          if ((await dialog.count()) !== 1 || !(await dialog.isVisible())) {
            failures.push('Desktop /observatory/: Governance Card did not open as a visible modal dialog');
          } else {
            const box = await dialog.boundingBox();
            if (!box || box.height < 120) {
              failures.push('Desktop /observatory/: Governance Card dialog rendered empty');
            }
            await dPage.keyboard.press('Escape');
            await dPage.waitForTimeout(150);
            if ((await dialog.count()) > 0) {
              failures.push('Desktop /observatory/: Governance Card dialog did not close on Escape');
            }
          }
        }
      }
    }
    await dCtx.close();

    // 2. Mobile 390x844 across all 12 core routes + post-DuckDB /workbench/ check
    const mCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    const mPage = await mCtx.newPage();
    for (const route of CORE_ROUTES) {
      await mPage.goto(`${base}${route}`, { waitUntil: 'domcontentloaded' });
      await mPage.waitForTimeout(350);
      const overflow = await mPage.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 1) {
        failures.push(`Mobile 390px overflow on ${route}: +${overflow}px`);
      }

      if (route === '/workbench/') {
        const runBtn = mPage.getByRole('button', { name: /Run Query/i });
        const enabled = await runBtn
          .waitFor({ state: 'visible', timeout: 8000 })
          .then(async () => {
            await mPage.waitForFunction(
              () => {
                const btns = [...document.querySelectorAll('button')];
                const b = btns.find((el) => /Run Query/i.test(el.textContent || ''));
                return b && !b.disabled;
              },
              { timeout: 15000 },
            );
            return true;
          })
          .catch(() => false);
        if (enabled) {
          await runBtn.click();
          await mPage.waitForTimeout(1000);
          duckdbPostQueryChecked = true;
        }
        const postOverflow = await mPage.evaluate(() => {
          const btn = [...document.querySelectorAll('button')].find((el) =>
            /Run Query/i.test(el.textContent || ''),
          );
          const bRect = btn ? btn.getBoundingClientRect() : null;
          return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            btnRight: bRect ? bRect.right : 0,
            vw: window.innerWidth,
          };
        });
        if (postOverflow.overflow > 1) {
          failures.push(`Mobile 390px post-query /workbench/ overflow: +${postOverflow.overflow}px`);
        }
        if (postOverflow.btnRight > postOverflow.vw + 1) {
          failures.push(
            `Mobile 390px /workbench/ Run Query clipped: right=${postOverflow.btnRight.toFixed(1)} > vw=${postOverflow.vw}`,
          );
        }
      }
    }
    await mCtx.close();

    // 3. Reflow 320x568 spot-check
    const rCtx = await browser.newContext({
      viewport: { width: 320, height: 568 },
      isMobile: true,
      hasTouch: true,
    });
    const rPage = await rCtx.newPage();
    for (const route of REFLOW_320_ROUTES) {
      await rPage.goto(`${base}${route}`, { waitUntil: 'domcontentloaded' });
      await rPage.waitForTimeout(300);
      const overflow = await rPage.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 1) {
        failures.push(`Reflow 320px overflow on ${route}: +${overflow}px`);
      }
    }
    await rCtx.close();

    // 4. All active benchmark dossiers at 390x844 mobile viewport
    const dossCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    const dossPage = await dossCtx.newPage();
    for (const slug of benchmarkSlugs) {
      const errors = [];
      dossPage.removeAllListeners('console');
      dossPage.removeAllListeners('pageerror');
      dossPage.on('console', (msg) => {
        if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
      });
      dossPage.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
      const resp = await dossPage.goto(`${base}/benchmarks/${slug}/`, { waitUntil: 'domcontentloaded' });
      const status = resp ? resp.status() : 0;
      if (status !== 200) {
        failures.push(`Mobile 390px /benchmarks/${slug}/: expected HTTP 200, got ${status}`);
      }
      await dossPage.waitForTimeout(150);
      if (errors.length > 0) {
        failures.push(`Mobile 390px /benchmarks/${slug}/: ${errors.join('; ')}`);
      }
      const overflow = await dossPage.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      if (overflow > 1) {
        failures.push(`Mobile 390px overflow on /benchmarks/${slug}/: +${overflow}px`);
      }
    }
    await dossCtx.close();
  } finally {
    await browser.close();
    server.close();
  }

  if (failures.length > 0) {
    console.error('PLAYWRIGHT E2E FAILURES:\n' + failures.join('\n'));
    process.exit(1);
  }
  console.log(
    `PLAYWRIGHT E2E PASS: ${CORE_ROUTES.length} routes x (1440, 390) + ${REFLOW_320_ROUTES.length} x 320 + ${benchmarkSlugs.length}/${benchmarkSlugs.length} dossiers @390px | SVG(${svgSummary.join(',')}) | DuckDBPostQuery=${duckdbPostQueryChecked}`,
  );
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
