import { chromium } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const DIST_DIR = path.resolve(process.cwd(), 'dist');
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

async function run() {
  const { server, base } = await startServer();
  const browser = await chromium.launch();
  const failures = [];

  try {
    // 1. Desktop 1440x900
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
      await dPage.waitForTimeout(300);
      if (errors.length > 0) failures.push(`Desktop ${route}: ${errors.join('; ')}`);
    }
    await dCtx.close();

    // 2. Mobile 390x844 across all 12 core routes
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
  } finally {
    await browser.close();
    server.close();
  }

  if (failures.length > 0) {
    console.error('PLAYWRIGHT E2E FAILURES:\n' + failures.join('\n'));
    process.exit(1);
  }
  console.log(`PLAYWRIGHT E2E PASS: ${CORE_ROUTES.length} routes x (1440, 390) + ${REFLOW_320_ROUTES.length} x 320`);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
