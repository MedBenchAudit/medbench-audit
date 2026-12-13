import { useEffect, useMemo, useState } from 'react';
import { BookOpen, Check, Copy, Download, FileCode2, FileText, X } from 'lucide-react';
import type {
  BibtexCatalogV3,
  PublicationDqSummary,
  PublicationModelRow,
} from '../lib/types';

interface PublicationExportModalProps {
  open: boolean;
  onClose: () => void;
  publicationModels: PublicationModelRow[];
  activeBenchmarkSlugs: string[];
  filterSummary?: string;
  dataAsOf: string;
  treeSha256: string;
  dqSummary: PublicationDqSummary;
}

type ModalTab = 'latex' | 'bibtex' | 'methods';

let cachedCatalog: BibtexCatalogV3 | null = null;

function escapeLatex(raw: string): string {
  return raw
    .replace(/\\/g, '\\textbackslash{}')
    .replace(/&/g, '\\&')
    .replace(/%/g, '\\%')
    .replace(/\$/g, '\\$')
    .replace(/#/g, '\\#')
    .replace(/_/g, '\\_')
    .replace(/\{/g, '\\{')
    .replace(/\}/g, '\\}')
    .replace(/~/g, '\\textasciitilde{}')
    .replace(/\^/g, '\\textasciicircum{}');
}

function formatCostOrLicense(row: PublicationModelRow): string {
  if (row.input_cost_per_1m_usd !== null && row.output_cost_per_1m_usd !== null) {
    return `$${row.input_cost_per_1m_usd.toFixed(2)} / $${row.output_cost_per_1m_usd.toFixed(2)}`;
  }
  if (row.open_weight) {
    return row.license_spdx ? `Open (${row.license_spdx})` : 'Open Weights';
  }
  return row.license_spdx ?? 'Undisclosed';
}

function downloadTextFile(filename: string, text: string, mimeType: string) {
  const blob = new Blob([text], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export default function PublicationExportModal({
  open,
  onClose,
  publicationModels,
  activeBenchmarkSlugs,
  filterSummary,
  dataAsOf,
  treeSha256,
  dqSummary,
}: PublicationExportModalProps) {
  const [tab, setTab] = useState<ModalTab>('latex');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [bibScope, setBibScope] = useState<'active' | 'all'>('active');
  const [catalog, setCatalog] = useState<BibtexCatalogV3 | null>(cachedCatalog);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open || cachedCatalog) return;
    let active = true;
    setCatalogLoading(true);
    setCatalogError(null);
    fetch('/api/v3/bibtex_catalog.json')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<BibtexCatalogV3>;
      })
      .then((payload) => {
        cachedCatalog = payload;
        if (active) {
          setCatalog(payload);
          setCatalogLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setCatalogError(err instanceof Error ? err.message : 'Failed to load BibTeX catalog');
          setCatalogLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [open]);

  const shortSha = treeSha256.slice(0, 12);

  const latexPayload = useMemo(() => {
    const captionNote = filterSummary ? ` (${escapeLatex(filterSummary)})` : '';
    const lines = [
      '% Requires \\usepackage{booktabs}',
      '\\begin{table}[t]',
      '  \\centering',
      `  \\caption{MedBench Audit Clinical True Index v2${captionNote}. Snapshot ${escapeLatex(dataAsOf)}, Registry Tree SHA-256 \\texttt{${escapeLatex(shortSha)}}, Zenodo Concept DOI: \\texttt{10.5281/zenodo.25037360}.}`,
      '  \\label{tab:medbench-audit-clinical-true-index}',
      '  \\begin{tabular}{lrccr}',
      '    \\toprule',
      '    Model & CTI v2 ($\\text{BT}$) & 95\\% CI & $k_{\\text{clean}}$ & Cost (\\$/1M in/out) or License \\\\',
      '    \\midrule',
    ];
    for (const row of publicationModels) {
      const mName = escapeLatex(row.name);
      const bt = row.bt_index.toFixed(1);
      const ci = `[${row.ci_low.toFixed(1)}, ${row.ci_high.toFixed(1)}]`;
      const costLic = escapeLatex(formatCostOrLicense(row));
      lines.push(`    ${mName} & ${bt} & ${ci} & ${row.k_clean} & ${costLic} \\\\`);
    }
    lines.push('    \\bottomrule');
    lines.push('  \\end{tabular}');
    lines.push('\\end{table}');
    return lines.join('\n') + '\n';
  }, [publicationModels, filterSummary, dataAsOf, shortSha]);

  const allBenchSlugs = useMemo(
    () => (catalog ? Object.keys(catalog.benchmarks).sort() : []),
    [catalog],
  );

  const selectedBibSlugs = useMemo(() => {
    if (!catalog) return [];
    if (bibScope === 'all' || activeBenchmarkSlugs.length === 0) {
      return allBenchSlugs;
    }
    const valid = new Set(allBenchSlugs);
    return activeBenchmarkSlugs.filter((s) => valid.has(s));
  }, [catalog, bibScope, activeBenchmarkSlugs, allBenchSlugs]);

  const bibtexBundle = useMemo(() => {
    if (!catalog) return '';
    const parts = [catalog.medbench_audit.bibtex];
    for (const slug of selectedBibSlugs) {
      const entry = catalog.benchmarks[slug];
      if (entry?.bibtex) {
        parts.push(entry.bibtex);
      }
    }
    return parts.join('\n\n') + '\n';
  }, [catalog, selectedBibSlugs]);

  const methodsParagraph = useMemo(() => {
    return (
      `Model capabilities and benchmark integrity were evaluated using MedBench Audit ` +
      `(live build v${dqSummary.liveBuildVersion ?? dqSummary.engineVersion}; ` +
      `latest frozen Zenodo archive v${dqSummary.latestZenodoArchive?.version ?? '2.1.0'}, ` +
      `DOI: ${dqSummary.latestZenodoArchive?.version_doi ?? '10.5281/zenodo.25146446'}, ` +
      `Concept DOI: 10.5281/zenodo.25037360; snapshot ${dataAsOf}; ` +
      `registry tree SHA-256: ${shortSha}), encompassing ${dqSummary.nBenchmarks} audited clinical ` +
      `benchmarks (${dqSummary.nScoredBenchmarks ?? dqSummary.nBenchmarks} scored suites), ` +
      `${dqSummary.nModels} language and multimodal models, and ${dqSummary.nScores} ` +
      `primary-source score records (${dqSummary.tierAbCount}/${dqSummary.nScores} [${dqSummary.tierAbPct.toFixed(1)}%] ` +
      `Third-Party / Non-Vendor Sourced Tier A+B; aggregated from peer-reviewed papers, preprints, ` +
      `and third-party leaderboards rather than vendor launch blogs; MedBench Audit does not run ` +
      `model inference in-house). Scale-invariant Clean Pool rankings were estimated using a ` +
      `regularized pairwise Bradley-Terry Minorization-Maximization model (prior epsilon = 0.5) ` +
      `with 1,000 stratified bootstrap draws (fixed RNG seed = 42) to construct 95% confidence ` +
      `intervals. All underlying score records and covariate metadata are publicly archived in ` +
      `Apache Parquet format at https://medbenchaudit.org/api/v3/warehouse/fact_scores.parquet.`
    );
  }, [dqSummary, dataAsOf, shortSha]);

  if (!open) return null;

  const copyText = async (key: string, value: string) => {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
        setCopiedKey(key);
        window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 2000);
      }
    } catch {
      // Clipboard unavailable in restricted browser context
    }
  };

  return (
    <div
      data-testid="publication-export-modal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="publication-export-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#08131A]/70 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-3xl border border-[#DCE5E6] bg-white shadow-2xl dark:border-white/15 dark:bg-[#0B121B]">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-[#DCE5E6] px-5 py-4 dark:border-white/10">
          <div>
            <h2
              id="publication-export-title"
              className="font-display text-lg font-extrabold text-[#08131A] dark:text-white"
            >
              Publication &amp; Reproducibility Kit
            </h2>
            <p className="tnum text-xs text-[#5A6F7B] dark:text-slate-400">
              Live v{dqSummary.liveBuildVersion ?? dqSummary.engineVersion} (unarchived soak) · Latest Zenodo Archive: v{dqSummary.latestZenodoArchive?.version ?? '2.1.0'} ({dqSummary.latestZenodoArchive?.version_doi ?? '10.5281/zenodo.25146446'}) · Concept DOI: 10.5281/zenodo.25037360 · Tree SHA-256 <code className="font-mono">{shortSha}</code> · {publicationModels.length} filtered model rows
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Publication Export Modal"
            className="rounded-xl border border-[#DCE5E6] p-1.5 text-[#5A6F7B] hover:border-[#0A8A7E] hover:text-[#08131A] dark:border-white/15 dark:text-slate-400 dark:hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 border-b border-[#DCE5E6] bg-[#F5F8F8] px-5 py-2.5 text-xs dark:border-white/10 dark:bg-[#070F16]">
          <button
            type="button"
            data-testid="pub-tab-latex"
            onClick={() => setTab('latex')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-semibold ${
              tab === 'latex'
                ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#041214]'
                : 'text-[#3D515C] hover:bg-white dark:text-slate-300 dark:hover:bg-[#0C1620]'
            }`}
          >
            <FileCode2 className="h-3.5 w-3.5" />
            LaTeX booktabs Table
          </button>
          <button
            type="button"
            data-testid="pub-tab-bibtex"
            onClick={() => setTab('bibtex')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-semibold ${
              tab === 'bibtex'
                ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#041214]'
                : 'text-[#3D515C] hover:bg-white dark:text-slate-300 dark:hover:bg-[#0C1620]'
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            Multi-Paper BibTeX Bundle
          </button>
          <button
            type="button"
            data-testid="pub-tab-methods"
            onClick={() => setTab('methods')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-semibold ${
              tab === 'methods'
                ? 'bg-[#0A8A7E] text-white dark:bg-[#2EE6C5] dark:text-[#041214]'
                : 'text-[#3D515C] hover:bg-white dark:text-slate-300 dark:hover:bg-[#0C1620]'
            }`}
          >
            <FileText className="h-3.5 w-3.5" />
            Methods Paragraph
          </button>
        </div>

        {/* Body */}
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          {tab === 'latex' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-[#3D515C] dark:text-slate-300">
                  Compilable <code className="font-mono">\usepackage&#123;booktabs&#125;</code> table matching active view filters ({publicationModels.length} models).
                </span>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    data-testid="copy-latex-btn"
                    onClick={() => void copyText('latex', latexPayload)}
                    className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white px-3 py-1.5 font-semibold text-[#08131A] hover:border-[#0A8A7E] dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
                  >
                    {copiedKey === 'latex' ? (
                      <Check className="h-3.5 w-3.5 text-emerald-500" />
                    ) : (
                      <Copy className="h-3.5 w-3.5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                    )}
                    {copiedKey === 'latex' ? 'Copied LaTeX' : 'Copy LaTeX'}
                  </button>
                  <button
                    type="button"
                    data-testid="download-latex-btn"
                    onClick={() =>
                      downloadTextFile(
                        'medbench-audit-table.tex',
                        latexPayload,
                        'application/x-tex;charset=utf-8;',
                      )
                    }
                    className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0A8A7E] px-3 py-1.5 font-semibold text-white hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#041214]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download .tex
                  </button>
                </div>
              </div>
              <pre className="max-h-[48vh] overflow-auto rounded-2xl border border-[#DCE5E6] bg-[#0B0F19] p-4 font-mono text-[11px] leading-relaxed text-slate-200 dark:border-white/15">
                <code>{latexPayload}</code>
              </pre>
            </div>
          )}

          {tab === 'bibtex' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="surface-inset inline-flex items-center rounded-xl p-1">
                  <button
                    type="button"
                    onClick={() => setBibScope('active')}
                    className={`rounded-lg px-2.5 py-1 font-semibold ${
                      bibScope === 'active'
                        ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                        : 'text-[#3D515C] dark:text-slate-400'
                    }`}
                  >
                    Active Filtered Benchmarks ({activeBenchmarkSlugs.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setBibScope('all')}
                    className={`rounded-lg px-2.5 py-1 font-semibold ${
                      bibScope === 'all'
                        ? 'bg-white text-[#076E64] shadow-xs dark:bg-[#132230] dark:text-[#2EE6C5]'
                        : 'text-[#3D515C] dark:text-slate-400'
                    }`}
                  >
                    All {allBenchSlugs.length || dqSummary.nBenchmarks} Active Benchmarks
                  </button>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    data-testid="copy-bibtex-bundle-btn"
                    disabled={!bibtexBundle}
                    onClick={() => void copyText('bibtex', bibtexBundle)}
                    className="tactile inline-flex items-center gap-1.5 rounded-xl border border-[#DCE5E6] bg-white px-3 py-1.5 font-semibold text-[#08131A] hover:border-[#0A8A7E] disabled:opacity-45 dark:border-white/15 dark:bg-[#0C1620] dark:text-slate-200"
                  >
                    {copiedKey === 'bibtex' ? (
                      <Check className="h-3.5 w-3.5 text-emerald-500" />
                    ) : (
                      <Copy className="h-3.5 w-3.5 text-[#0A8A7E] dark:text-[#2EE6C5]" />
                    )}
                    {copiedKey === 'bibtex' ? 'Copied BibTeX' : 'Copy BibTeX'}
                  </button>
                  <button
                    type="button"
                    data-testid="download-bibtex-bundle-btn"
                    disabled={!bibtexBundle}
                    onClick={() =>
                      downloadTextFile(
                        'medbench-audit-refs.bib',
                        bibtexBundle,
                        'application/x-bibtex;charset=utf-8;',
                      )
                    }
                    className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0A8A7E] px-3 py-1.5 font-semibold text-white hover:bg-[#076E64] disabled:opacity-45 dark:bg-[#2EE6C5] dark:text-[#041214]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download medbench-audit-refs.bib
                  </button>
                </div>
              </div>

              {catalogLoading && (
                <div className="rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8] p-4 text-xs text-[#5A6F7B] dark:border-white/10 dark:bg-[#0C1620] dark:text-slate-400">
                  Loading <code className="font-mono">/api/v3/bibtex_catalog.json</code>...
                </div>
              )}
              {catalogError && (
                <div className="rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#DC2626] dark:border-rose-500/35 dark:bg-rose-950/30 dark:text-rose-300">
                  Unable to load BibTeX catalog: {catalogError}
                </div>
              )}
              {bibtexBundle && (
                <pre className="max-h-[48vh] overflow-auto rounded-2xl border border-[#DCE5E6] bg-[#0B0F19] p-4 font-mono text-[11px] leading-relaxed text-slate-200 dark:border-white/15">
                  <code>{bibtexBundle}</code>
                </pre>
              )}
            </div>
          )}

          {tab === 'methods' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-[#3D515C] dark:text-slate-300">
                  Ready-to-cite manuscript Methods snippet pinned to the exact build SHA-256 and Zenodo DOI.
                </span>
                <button
                  type="button"
                  data-testid="copy-methods-btn"
                  onClick={() => void copyText('methods', methodsParagraph)}
                  className="tactile inline-flex items-center gap-1.5 rounded-xl bg-[#0A8A7E] px-3 py-1.5 font-semibold text-white hover:bg-[#076E64] dark:bg-[#2EE6C5] dark:text-[#041214]"
                >
                  {copiedKey === 'methods' ? (
                    <Check className="h-3.5 w-3.5" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedKey === 'methods' ? 'Copied Methods Text' : 'Copy Methods Text'}
                </button>
              </div>
              <div className="rounded-2xl border border-[#DCE5E6] bg-[#F5F8F8] p-4 text-sm leading-relaxed text-[#08131A] dark:border-white/10 dark:bg-[#070F16] dark:text-slate-200">
                {methodsParagraph}
              </div>
              <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
                <span className="font-semibold text-[#5E7077] dark:text-slate-400">
                  Reproducibility Kits:
                </span>
                <a
                  href="/api/v3/reproducibility/medbench_audit_v3_reproduce.ipynb"
                  download
                  className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 font-mono text-[11px] font-semibold text-[#0F766E] no-underline hover:border-[#0F766E] dark:border-white/15 dark:bg-[#0C1721] dark:text-[#2DD4BF]"
                >
                  .ipynb Notebook
                </a>
                <a
                  href="/api/v3/reproducibility/medbench_audit_v3_reproduce.R"
                  download
                  className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 font-mono text-[11px] font-semibold text-[#0F766E] no-underline hover:border-[#0F766E] dark:border-white/15 dark:bg-[#0C1721] dark:text-[#2DD4BF]"
                >
                  .R Script
                </a>
                <a
                  href="/workbench/"
                  className="rounded-lg border border-[#DCE5E6] bg-white px-2.5 py-1 font-mono text-[11px] font-semibold text-[#08131A] no-underline hover:border-[#0F766E] dark:border-white/15 dark:bg-[#0C1721] dark:text-slate-200"
                >
                  Open /workbench/ SQL Lab →
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
