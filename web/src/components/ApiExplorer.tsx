import { useEffect, useState } from 'react';
import {
  Check,
  Code2,
  Copy,
  Database,
  Download,
  ExternalLink,
  FileJson,
  FileSpreadsheet,
  FileText,
  Terminal,
} from 'lucide-react';
import { SITE_URL, TIER_STYLES } from '../lib/config';
import type { Tier } from '../lib/types';

export interface ApiBenchmarkItem {
  slug: string;
  name: string;
  steward: string;
  tier: Tier;
  effective_score: number;
  access: string;
  modality: string;
  health_status: string;
}

interface ApiExplorerProps {
  benchmarks: ApiBenchmarkItem[];
  modelsCount: number;
  backlogCount: number;
  scenariosCount: number;
  dataAsOf: string;
  dataStatus: 'draft' | 'verified';
}

interface EndpointDef {
  id: string;
  path: string;
  title: string;
  description: string;
  badge: string;
  format: 'json' | 'csv' | 'bib';
}

function copyText(text: string): Promise<void> {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text);
  }
  return new Promise((resolve) => {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    resolve();
  });
}

export default function ApiExplorer({
  benchmarks,
  modelsCount,
  backlogCount,
  scenariosCount,
  dataAsOf,
  dataStatus,
}: ApiExplorerProps) {
  const coreEndpoints: EndpointDef[] = [
    {
      id: 'index',
      path: '/api/v1/index.json',
      title: 'API Manifest & Metadata',
      description: 'Schema version, verification status, counts, and full endpoint directory.',
      badge: 'Manifest',
      format: 'json',
    },
    {
      id: 'benchmarks',
      path: '/api/v1/benchmarks.json',
      title: 'All Active Benchmarks',
      description: `All ${benchmarks.length} Golden Core benchmarks with 6-axis rubrics, veto flags, and BibTeX.`,
      badge: `${benchmarks.length} items`,
      format: 'json',
    },
    {
      id: 'models',
      path: '/api/v1/models.json',
      title: 'Verified Flagship Models',
      description: `${modelsCount} clinical & frontier models with parameter counts, licenses, and official URLs.`,
      badge: `${modelsCount} models`,
      format: 'json',
    },
    {
      id: 'stats',
      path: '/api/v1/stats.json',
      title: 'Observatory KPIs & Tier Shares',
      description: 'Aggregate Tier S/A share, saturation counts, and median exam-maxxing gap.',
      badge: 'Summary',
      format: 'json',
    },
    {
      id: 'true_index',
      path: '/api/v1/true_index.json',
      title: 'Clinical True Index Scenarios',
      description: `All ${scenariosCount} precomputed toggle combinations (clean/exposed pools, CIs, rank shifts).`,
      badge: `${scenariosCount} scenarios`,
      format: 'json',
    },
    {
      id: 'scores',
      path: '/api/v1/scores.json',
      title: 'Model Evaluation Score Records',
      description: 'Normalized primary-source evaluation runs linked to models and benchmarks.',
      badge: 'Scores',
      format: 'json',
    },
  ];

  const exportEndpoints: EndpointDef[] = [
    {
      id: 'csv-benchmarks',
      path: '/exports/benchmarks.csv',
      title: 'Benchmarks Matrix (CSV)',
      description: 'Flat tabular export of ranks, effective scores, 6 axis scores, and veto flags.',
      badge: 'CSV',
      format: 'csv',
    },
    {
      id: 'csv-true-index',
      path: '/exports/true_index.csv',
      title: 'True Index Leaderboard (CSV)',
      description: 'Default Clinical True Index v1 model coverage, rank shifts, and exam-maxxing gaps.',
      badge: 'CSV',
      format: 'csv',
    },
    {
      id: 'bib-all',
      path: '/exports/medbench_audit.bib',
      title: 'Combined Citations (BibTeX)',
      description: `Ready-to-cite BibTeX bibliography covering all ${benchmarks.length} Golden Core benchmarks.`,
      badge: 'BibTeX',
      format: 'bib',
    },
  ];

  const [activePath, setActivePath] = useState<string>('/api/v1/index.json');
  const [activeTitle, setActiveTitle] = useState<string>('API Manifest & Metadata');
  const [previewText, setPreviewText] = useState<string>('Loading live endpoint payload...');
  const [previewStatus, setPreviewStatus] = useState<number | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const loadEndpoint = (path: string, title: string, scrollToPreview = false) => {
    setActivePath(path);
    setActiveTitle(title);
    setLoading(true);
    fetch(path)
      .then(async (res) => {
        setPreviewStatus(res.status);
        const text = await res.text();
        if (path.endsWith('.json')) {
          try {
            const parsed = JSON.parse(text);
            const pretty = JSON.stringify(parsed, null, 2);
            setPreviewText(
              pretty.length > 14000
                ? `${pretty.slice(0, 14000)}\n\n... [truncated preview — click "Open raw" for full ${(pretty.length / 1024).toFixed(1)} KB payload]`
                : pretty,
            );
          } catch {
            setPreviewText(text);
          }
        } else {
          setPreviewText(
            text.length > 14000
              ? `${text.slice(0, 14000)}\n\n... [truncated preview — click "Open raw" for full file]`
              : text,
          );
        }
      })
      .catch((err) => {
        setPreviewStatus(null);
        setPreviewText(`Failed to fetch ${path}: ${String(err)}`);
      })
      .finally(() => {
        setLoading(false);
        if (scrollToPreview && typeof document !== 'undefined') {
          document.getElementById('api-inspector')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
  };

  useEffect(() => {
    const hash = typeof window !== 'undefined' ? window.location.hash : '';
    if (hash.startsWith('#bench-')) {
      const slug = hash.replace('#bench-', '');
      const match = benchmarks.find((b) => b.slug === slug);
      if (match) {
        loadEndpoint(`/api/v1/benchmarks/${match.slug}.json`, `${match.name} Audit Card JSON`);
        return;
      }
    }
    loadEndpoint('/api/v1/index.json', 'API Manifest & Metadata');
  }, []);

  const handleCopy = (id: string, text: string) => {
    copyText(text).then(() => {
      setCopiedId(id);
      window.setTimeout(() => setCopiedId(null), 2000);
    });
  };

  const fullActiveUrl =
    typeof window !== 'undefined' ? `${window.location.origin}${activePath}` : `${SITE_URL}${activePath}`;

  return (
    <div className="space-y-10">
      {/* Quick Status Bar */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <a href="/observatory/" className="bento-card block rounded-2xl p-4 no-underline">
          <div className="text-xs font-medium text-[#475569] dark:text-slate-400">Active JSON cards</div>
          <div className="tnum mt-1.5 text-2xl font-extrabold text-[#0F172A] dark:text-white">
            {benchmarks.length}
          </div>
          <div className="mt-0.5 text-[11px] text-[#0F766E] dark:text-teal-300">
            View in Observatory Matrix →
          </div>
        </a>
        <div className="glass-card rounded-2xl p-4">
          <div className="text-xs font-medium text-[#475569] dark:text-slate-400">Static API version</div>
          <div className="tnum mt-1.5 text-2xl font-extrabold text-[#0D9488] dark:text-teal-400">
            v1.0
          </div>
          <div className="mt-0.5 text-[11px] text-[#64748B] dark:text-slate-400">
            Zero-auth · CC-BY-4.0 data
          </div>
        </div>
        <a href="/methodology/" className="bento-card block rounded-2xl p-4 no-underline">
          <div className="text-xs font-medium text-[#475569] dark:text-slate-400">Data status</div>
          <div className="mt-1.5 text-2xl font-extrabold uppercase text-[#D97706] dark:text-amber-400">
            {dataStatus}
          </div>
          <div className="tnum mt-0.5 text-[11px] text-[#64748B] dark:text-slate-400">
            As of {dataAsOf} · {backlogCount} queued
          </div>
        </a>
        <a href="/picker/" className="bento-card block rounded-2xl p-4 no-underline">
          <div className="text-xs font-medium text-[#475569] dark:text-slate-400">True Index grid</div>
          <div className="tnum mt-1.5 text-2xl font-extrabold text-[#0F172A] dark:text-white">
            {scenariosCount}
          </div>
          <div className="mt-0.5 text-[11px] text-[#0F766E] dark:text-teal-300">
            Build custom suite in Picker →
          </div>
        </a>
      </div>

      {/* Live Interactive Payload Inspector */}
      <section id="api-inspector" className="glass-card overflow-hidden rounded-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC]/80 px-5 py-3.5 dark:border-slate-800 dark:bg-slate-900/70">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] font-bold text-[#059669] dark:text-emerald-300">
              GET {previewStatus ?? '200'}
            </span>
            <code className="font-mono text-xs font-semibold text-[#0F172A] dark:text-white">
              {activePath}
            </code>
            <span className="text-xs text-[#64748B] dark:text-slate-400">· {activeTitle}</span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => handleCopy('active-curl', `curl -s ${fullActiveUrl}`)}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] sm:min-h-[36px] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-teal-400"
            >
              {copiedId === 'active-curl' ? (
                <Check className="h-3.5 w-3.5 text-emerald-500" />
              ) : (
                <Terminal className="h-3.5 w-3.5 text-[#64748B] dark:text-slate-400" />
              )}
              {copiedId === 'active-curl' ? 'Copied curl' : 'Copy curl'}
            </button>

            <button
              type="button"
              onClick={() => handleCopy('active-url', fullActiveUrl)}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] sm:min-h-[36px] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-teal-400"
            >
              {copiedId === 'active-url' ? (
                <Check className="h-3.5 w-3.5 text-emerald-500" />
              ) : (
                <Copy className="h-3.5 w-3.5 text-[#64748B] dark:text-slate-400" />
              )}
              {copiedId === 'active-url' ? 'Copied URL' : 'Copy URL'}
            </button>

            <a
              href={activePath}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg bg-[#0D9488] px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#0F766E] sm:min-h-[36px]"
            >
              Open raw
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
        </div>

        <pre
          data-testid="api-live-preview"
          className="max-h-[380px] overflow-auto bg-[#0B0F19] p-5 font-mono text-xs leading-relaxed text-slate-200"
        >
          {loading ? `Fetching ${activePath}...` : previewText}
        </pre>
      </section>

      {/* Core JSON Endpoints */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-[#0D9488] dark:text-teal-400" />
          <h2 className="text-lg font-bold text-[#0F172A] dark:text-white">
            Core JSON Endpoints (
            <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
              /api/v1/
            </code>
            {' · '}
            <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
              /api/v2/
            </code>
            {' · '}
            <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
              /api/v3/
            </code>
            )
          </h2>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {coreEndpoints.map((ep) => {
            const isSelected = activePath === ep.path;
            return (
              <div
                key={ep.id}
                className={`bento-card flex flex-col justify-between rounded-2xl p-4 ${
                  isSelected ? 'ring-2 ring-[#0D9488] dark:ring-teal-400' : ''
                }`}
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0F172A] dark:text-white">
                      <FileJson className="h-4 w-4 text-[#0D9488] dark:text-teal-400" />
                      {ep.title}
                    </span>
                    <span className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-xs font-semibold text-[#475569] dark:bg-slate-800 dark:text-slate-300">
                      {ep.badge}
                    </span>
                  </div>
                  <code className="block font-mono text-[11px] text-[#0F766E] dark:text-teal-300">
                    {ep.path}
                  </code>
                  <p className="text-xs leading-relaxed text-[#475569] dark:text-slate-400">
                    {ep.description}
                  </p>
                </div>

                <div className="mt-4 flex items-center gap-2 border-t border-[#E2E8F0]/70 pt-3 dark:border-slate-800">
                  <button
                    type="button"
                    data-testid={`api-preview-${ep.id}`}
                    onClick={() => loadEndpoint(ep.path, ep.title, true)}
                    className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-lg bg-[#F0FDFA] px-3 py-1.5 text-xs font-semibold text-[#0F766E] transition-colors hover:bg-[#CCFBF1] sm:min-h-[34px] dark:bg-teal-950/60 dark:text-teal-300 dark:hover:bg-teal-900/60"
                  >
                    <Code2 className="h-3.5 w-3.5" />
                    Preview
                  </button>
                  <a
                    href={ep.path}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex min-h-[44px] items-center gap-1 rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs font-medium text-[#475569] transition-colors hover:border-[#0D9488] hover:text-[#0F172A] sm:min-h-[34px] dark:border-slate-700 dark:text-slate-300 dark:hover:border-teal-400 dark:hover:text-white"
                  >
                    Raw ↗
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Bulk CSV & BibTeX Exports */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <Download className="h-4 w-4 text-[#0D9488] dark:text-teal-400" />
          <h2 className="text-lg font-bold text-[#0F172A] dark:text-white">
            Bulk CSV &amp; BibTeX Exports (
            <code className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-slate-800/80">
              /exports/
            </code>
            )
          </h2>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {exportEndpoints.map((ep) => (
            <div key={ep.id} className="bento-card flex flex-col justify-between rounded-2xl p-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0F172A] dark:text-white">
                    {ep.format === 'csv' ? (
                      <FileSpreadsheet className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                    ) : (
                      <FileText className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                    )}
                    {ep.title}
                  </span>
                  <span className="rounded-md bg-[#F1F5F9] px-2 py-0.5 text-xs font-semibold text-[#475569] dark:bg-slate-800 dark:text-slate-300">
                    {ep.badge}
                  </span>
                </div>
                <code className="block font-mono text-[11px] text-[#0F766E] dark:text-teal-300">
                  {ep.path}
                </code>
                <p className="text-xs leading-relaxed text-[#475569] dark:text-slate-400">
                  {ep.description}
                </p>
              </div>

              <div className="mt-4 flex items-center gap-2 border-t border-[#E2E8F0]/70 pt-3 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => loadEndpoint(ep.path, ep.title, true)}
                  className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-xs font-semibold text-[#0F172A] transition-colors hover:border-[#0D9488] sm:min-h-[34px] dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-teal-400"
                >
                  Preview
                </button>
                <a
                  href={ep.path}
                  download
                  className="inline-flex items-center gap-1 rounded-lg bg-[#0D9488] px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#0F766E]"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download
                </a>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Per-Benchmark Audit Cards & Live SVG Badges */}
      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-bold text-[#0F172A] dark:text-white">
            Per-Benchmark Audit Cards &amp; Embeddable SVG Badges ({benchmarks.length} Golden Core)
          </h2>
          <p className="text-xs text-[#475569] dark:text-slate-400">
            Inspect any benchmark&rsquo;s standalone JSON card, open its interactive dossier, or copy its deterministic SVG badge Markdown.
          </p>
        </div>

        <div className="glass-card overflow-x-auto rounded-2xl">
          <table className="w-full min-w-[780px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC]/80 text-xs font-semibold text-[#475569] dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-300">
                <th className="px-4 py-3">Benchmark</th>
                <th className="px-4 py-3">Grade</th>
                <th className="px-4 py-3">Live SVG badge</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]/80 dark:divide-slate-800/80">
              {benchmarks.map((b) => {
                const st = TIER_STYLES[b.tier];
                const jsonPath = `/api/v1/benchmarks/${b.slug}.json`;
                const badgeMd = `[![MedBench Audit ${b.name}](${SITE_URL}/badges/${b.slug}.svg)](${SITE_URL}/benchmarks/${b.slug}/)`;
                return (
                  <tr
                    key={b.slug}
                    id={`bench-${b.slug}`}
                    className="transition-colors hover:bg-[#F8FAFC]/90 dark:hover:bg-slate-800/45"
                  >
                    <td className="px-4 py-3">
                      <a
                        href={`/benchmarks/${b.slug}/`}
                        className="font-bold text-[#0F172A] hover:text-[#0D9488] dark:text-white dark:hover:text-teal-300"
                      >
                        {b.name}
                      </a>
                      <div className="text-[11px] text-[#64748B] dark:text-slate-400">
                        {b.steward} · {b.access} · {b.modality}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <a
                        href={`/benchmarks/${b.slug}/`}
                        className={`tnum inline-flex whitespace-nowrap rounded-lg border px-2 py-0.5 font-bold no-underline ${st.bg} ${st.fg} ${st.border}`}
                      >
                        {b.effective_score.toFixed(1)} · Tier {b.tier}
                      </a>
                    </td>
                    <td className="px-4 py-3">
                      <a href={`/badges/${b.slug}.svg`} target="_blank" rel="noreferrer">
                        <img
                          src={`/badges/${b.slug}.svg`}
                          alt={`MedBench Audit badge for ${b.name}`}
                          className="h-5"
                          loading="lazy"
                        />
                      </a>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => loadEndpoint(jsonPath, `${b.name} Audit Card JSON`, true)}
                          className="inline-flex min-h-[40px] items-center rounded-lg bg-[#F0FDFA] px-3 py-1.5 font-semibold text-[#0F766E] transition-colors hover:bg-[#CCFBF1] sm:min-h-[36px] dark:bg-teal-950/60 dark:text-teal-300 dark:hover:bg-teal-900/60"
                        >
                          Preview JSON
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCopy(`badge-${b.slug}`, badgeMd)}
                          className="inline-flex min-h-[40px] items-center rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-medium text-[#475569] transition-colors hover:border-[#0D9488] hover:text-[#0F172A] sm:min-h-[36px] dark:border-slate-700 dark:text-slate-300 dark:hover:border-teal-400 dark:hover:text-white"
                        >
                          {copiedId === `badge-${b.slug}` ? 'Copied MD' : 'Badge MD'}
                        </button>
                        <a
                          href={`/benchmarks/${b.slug}/`}
                          className="inline-flex min-h-[40px] items-center rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-medium text-[#0F766E] transition-colors hover:border-[#0D9488] sm:min-h-[36px] dark:border-slate-700 dark:text-teal-300 dark:hover:border-teal-400"
                        >
                          Dossier ↗
                        </a>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
