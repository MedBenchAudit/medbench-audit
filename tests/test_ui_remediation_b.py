"""Visual & Mobile UX Remediation Pass B automated regression tests."""

from __future__ import annotations

import gzip
import html
import json
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = REPO_ROOT / "web"
WEB_DIST = WEB_DIR / "dist"
API_V2 = WEB_DIR / "public" / "api" / "v2"


def test_pareto_label_layout_zero_overlaps_zero_clips_zero_raw_slugs() -> None:
    """paretoLabelLayout.mjs produces 0 overlaps, 0 viewport clips, and 0 raw slugs."""
    script = r"""
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root = process.cwd();
const { formatModelDisplayName, solveParetoLabelLayout } = await import(
  pathToFileURL(path.join(root, 'web/src/lib/paretoLabelLayout.mjs')).href
);

const ti = JSON.parse(
  fs.readFileSync(path.join(root, 'web/public/api/v2/true_index.json'), 'utf8')
);
const models = JSON.parse(
  fs.readFileSync(path.join(root, 'web/public/api/v2/models.json'), 'utf8')
);
const byId = new Map(models.map((m) => [m.id, m]));

const points = ti.ranked_models.map((r) => {
  const m = byId.get(r.model_id) || {};
  const inp = m.input_cost_per_1m_usd ?? null;
  const out = m.output_cost_per_1m_usd ?? null;
  const blended = inp !== null && out !== null && 0.75 * inp + 0.25 * out > 0
    ? Number((0.75 * inp + 0.25 * out).toFixed(4))
    : null;
  return {
    model_id: r.model_id,
    name: formatModelDisplayName(r.name, r.model_id),
    bt_index: r.bt_index,
    open_weight: r.open_weight,
    blended_cost: blended,
  };
});

const width = 880, height = 450, padTop = 30, padBottom = 56;
const selfHostX0 = 62, plotX0 = 224, plotX1 = 846;
const selfHost = points.filter(
  (p) => p.open_weight && (p.blended_cost === null || p.blended_cost <= 0)
);
const paid = points
  .filter((p) => p.blended_cost !== null && p.blended_cost > 0)
  .sort((a, b) => a.blended_cost - b.blended_cost || b.bt_index - a.bt_index);

const allY = [...selfHost, ...paid].map((p) => p.bt_index);
const yLo = Math.max(0, Math.floor((Math.min(...allY) - 4) / 5) * 5);
const yHi = Math.min(100, Math.ceil((Math.max(...allY) + 4) / 5) * 5);

const frontier = [];
let best = -Infinity;
for (const p of paid) {
  if (p.bt_index > best) {
    frontier.push(p);
    best = p.bt_index;
  }
}
const fIds = new Set(frontier.map((p) => p.model_id));
const logs = paid.map((p) => Math.log10(Math.max(p.blended_cost, 0.01)));
const minLog = Math.min(-1, Math.floor(Math.min(...logs) * 2) / 2);
const maxLog = Math.max(1.5, Math.ceil(Math.max(...logs) * 2) / 2);
const toX = (cost) =>
  plotX0 +
  ((Math.log10(Math.max(cost, 1e-6)) - minLog) / Math.max(maxLog - minLog, 0.5)) *
    (plotX1 - plotX0);
const toY = (bt) =>
  height - padBottom - ((bt - yLo) / Math.max(yHi - yLo, 10)) * (height - padTop - padBottom);

const selfPts = selfHost.map((p, idx) => ({
  id: p.model_id,
  label: formatModelDisplayName(p.name, p.model_id),
  x: selfHostX0 + 44 + (idx % 2) * 58,
  y: toY(p.bt_index),
  priority: 1,
  preferRight: true,
}));
const paidPts = paid.map((p) => ({
  id: p.model_id,
  label: formatModelDisplayName(p.name, p.model_id),
  x: toX(p.blended_cost),
  y: toY(p.bt_index),
  priority: 2,
  isFrontier: fIds.has(p.model_id),
}));
const labelInputs = [...selfPts, ...paidPts.filter((p) => p.isFrontier)];
const allDots = [...selfPts, ...paidPts].map(({ x, y }) => ({ x, y }));
const obstacles = [
  { left: selfHostX0, top: padTop, right: 192, bottom: padTop + 38 },
  { left: 0, top: 0, right: selfHostX0 + 10, bottom: height },
];
const bounds = { minX: selfHostX0 + 12, maxX: width - 12, minY: 16, maxY: height - padBottom - 4 };
const placed = solveParetoLabelLayout(labelInputs, bounds, allDots, obstacles);

let overlaps = 0;
for (let i = 0; i < placed.length; i++) {
  for (let j = i + 1; j < placed.length; j++) {
    const a = placed[i].box, b = placed[j].box;
    if (!(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom)) {
      overlaps++;
    }
  }
}
let obstacleOverlaps = 0;
for (const lbl of placed) {
  const a = lbl.box;
  for (const b of obstacles) {
    if (!(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom)) {
      obstacleOverlaps++;
    }
  }
}
let clips = 0;
for (const lbl of placed) {
  const b = lbl.box;
  if (
    b.left < bounds.minX - 0.1 ||
    b.right > bounds.maxX + 0.1 ||
    b.top < bounds.minY - 0.1 ||
    b.bottom > bounds.maxY + 0.1
  ) {
    clips++;
  }
}
const rawSlugs = points.filter((p) => /^[a-z0-9]+(?:-[a-z0-9]+)+$/.test(p.name)).map((p) => p.name);
console.log(
  JSON.stringify({ totalLabels: placed.length, overlaps, obstacleOverlaps, clips, rawSlugs })
);
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    res = json.loads(proc.stdout.strip())
    assert res["totalLabels"] >= 10
    assert res["overlaps"] == 0, f"Pareto label overlaps detected: {res}"
    assert res["obstacleOverlaps"] == 0, f"Pareto obstacle overlaps detected: {res}"
    assert res["clips"] == 0, f"Pareto label viewport clips detected: {res}"
    assert res["rawSlugs"] == [], f"Raw lowercase slugs detected: {res['rawSlugs']}"


def test_built_headings_no_backticks_and_route_consistency() -> None:
    """Built HTML headings have 0 literal backticks, /decide/ has 0 ->/<=, and routes match."""
    if not WEB_DIST.exists():
        return

    for route in (
        "atlas/index.html",
        "api/index.html",
        "data/index.html",
        "decide/index.html",
        "observatory/index.html",
    ):
        text = (WEB_DIST / route).read_text(encoding="utf-8")
        for match in re.findall(r"<h[1-4][^>]*>([\s\S]*?)</h[1-4]>", text, re.IGNORECASE):
            visible = html.unescape(re.sub(r"<[^>]+>", "", match))
            assert "`" not in visible, f"Literal backtick in heading on {route}: {visible!r}"

    for route in ("decide/index.html", "compare/index.html"):
        page_html = (WEB_DIST / route).read_text(encoding="utf-8")
        visible = re.sub(r"<script[\s\S]*?</script>", "", page_html, flags=re.IGNORECASE)
        visible = re.sub(r"<style[\s\S]*?</style>", "", visible, flags=re.IGNORECASE)
        visible = html.unescape(re.sub(r"<[^>]+>", " ", visible))
        assert "->" not in visible, f"Raw ASCII '->' in {route} visible text"
        assert "<=" not in visible, f"Raw ASCII '<=' in {route} visible text"

    css_files = list((WEB_DIST / "_astro").glob("*.css"))
    assert css_files and any(
        "scroll-padding-top" in f.read_text(encoding="utf-8") for f in css_files
    )

    meth_html = (WEB_DIST / "methodology" / "index.html").read_text(encoding="utf-8")
    assert "Clinical True Index v2 (Bradley-Terry)" in meth_html

    idx_html = (WEB_DIST / "index.html").read_text(encoding="utf-8")
    assert 'href="/data/"' in idx_html and "Open JSON" in idx_html

    api_html = (WEB_DIST / "api" / "index.html").read_text(encoding="utf-8")
    assert 'href="/data/"' in api_html
    assert 'href="/workbench/"' in api_html

    for rel in ("index.html", "observatory/index.html", "compare/index.html", "atlas/index.html"):
        assert (WEB_DIST / rel).stat().st_size < 350 * 1024

    compiled_gz = gzip.compress((WEB_DIR / "src" / "data" / "compiled.json").read_bytes())
    assert len(compiled_gz) < 150 * 1024
